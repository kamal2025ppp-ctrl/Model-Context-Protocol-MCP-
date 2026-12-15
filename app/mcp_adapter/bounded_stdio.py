"""Bound raw MCP stdio frames before SDK JSON decoding.

The pinned MCP SDK supplies process creation, safe environment inheritance,
platform-specific process tree cleanup, JSON-RPC types and ClientSession.
"""

from contextlib import asynccontextmanager, suppress

import anyio
from mcp.client.stdio import (
    _create_platform_compatible_process,
    _get_executable_command,
    _terminate_process_tree,
    get_default_environment,
)
from mcp.shared.message import SessionMessage
from mcp.types import JSONRPCMessage

# A catalog page may contain 2 MiB of normalized tool definitions; allow
# bounded framing overhead. The smaller result/catalog semantic caps still apply.
MAX_FRAME_BYTES = 2 * 1024 * 1024 + 65536


class FrameError(ValueError):
    pass


class FrameBuffer:
    def __init__(self, maximum=MAX_FRAME_BYTES):
        self.maximum = maximum
        self.pending = bytearray()

    def feed(self, chunk):
        start = 0
        while start < len(chunk):
            end = chunk.find(b"\n", start)
            stop = len(chunk) if end < 0 else end
            if len(self.pending) + stop - start > self.maximum:
                self.pending.clear()
                raise FrameError("UPSTREAM_FRAME_TOO_LARGE")
            self.pending.extend(chunk[start:stop])
            if end < 0:
                return
            frame = bytes(self.pending)
            self.pending.clear()
            yield frame
            start = end + 1

    def finish(self):
        if self.pending:
            self.pending.clear()
            raise FrameError("UPSTREAM_FRAME_INVALID")


async def _read_frames(stdout, outgoing):
    buffer = FrameBuffer()
    async with outgoing:
        try:
            async for chunk in stdout:
                for frame in buffer.feed(chunk):
                    try:
                        message = JSONRPCMessage.model_validate_json(frame)
                    except Exception:
                        # Never pass Pydantic input/error text containing raw server output.
                        await outgoing.send(FrameError("UPSTREAM_FRAME_INVALID"))
                        return
                    await outgoing.send(SessionMessage(message))
            buffer.finish()
        except FrameError as error:
            await outgoing.send(FrameError(str(error)))
        except (anyio.ClosedResourceError, anyio.BrokenResourceError):
            return


async def _write_frames(stdin, incoming):
    async with incoming:
        try:
            async for item in incoming:
                body = item.message.model_dump_json(by_alias=True, exclude_none=True)
                await stdin.send((body + "\n").encode("utf-8"))
        except (anyio.ClosedResourceError, anyio.BrokenResourceError):
            return


@asynccontextmanager
async def bounded_stdio(params, errlog):
    # These helpers are version-coupled to the pinned SDK; test on both platforms.
    process = await _create_platform_compatible_process(
        command=_get_executable_command(params.command),
        args=params.args,
        env={**get_default_environment(), **(params.env or {})},
        errlog=errlog,
        cwd=params.cwd,
    )
    read_writer, reader = anyio.create_memory_object_stream(0)
    writer, write_reader = anyio.create_memory_object_stream(0)
    async with process, anyio.create_task_group() as tasks:
        if process.stdout is None or process.stdin is None:
            raise RuntimeError("UPSTREAM_PIPE_UNAVAILABLE")
        tasks.start_soon(_read_frames, process.stdout, read_writer)
        tasks.start_soon(_write_frames, process.stdin, write_reader)
        try:
            yield reader, writer
        finally:
            tasks.cancel_scope.cancel()
            with anyio.CancelScope(shield=True):
                with suppress(anyio.ClosedResourceError, anyio.BrokenResourceError, OSError):
                    await process.stdin.aclose()
                try:
                    with anyio.move_on_after(2) as deadline:
                        await process.wait()
                    if deadline.cancel_called:
                        await _terminate_process_tree(process)
                except ProcessLookupError:
                    pass
                await reader.aclose()
                await writer.aclose()
                await read_writer.aclose()
                await write_reader.aclose()
