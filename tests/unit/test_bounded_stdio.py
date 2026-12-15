"""Frame limits are enforced before JSON decoding, including a real subprocess."""

import os
import sys

import anyio
import pytest
from mcp import StdioServerParameters

from app.mcp_adapter.bounded_stdio import MAX_FRAME_BYTES, FrameBuffer, FrameError, bounded_stdio


def test_frames_split_and_exact_limit():
    buffer = FrameBuffer(5)
    assert list(buffer.feed(b"ab")) == []
    assert list(buffer.feed(b"cde\nxyz\nq")) == [b"abcde", b"xyz"]
    assert list(buffer.feed(b"r\n")) == [b"qr"]
    buffer.finish()


def test_oversized_frame_without_newline():
    buffer = FrameBuffer(5)
    assert list(buffer.feed(b"12345")) == []
    with pytest.raises(FrameError, match="UPSTREAM_FRAME_TOO_LARGE"):
        list(buffer.feed(b"6"))
    assert len(buffer.pending) == 0


def test_incomplete_frame():
    buffer = FrameBuffer(10)
    assert list(buffer.feed(b"partial")) == []
    with pytest.raises(FrameError, match="UPSTREAM_FRAME_INVALID"):
        buffer.finish()


@pytest.mark.asyncio
async def test_oversized_real_stdio_frame(tmp_path):
    script = tmp_path / "oversized.py"
    script.write_text(
        "import sys\n"
        f"sys.stdout.buffer.write(b'x' * {MAX_FRAME_BYTES + 1})\n"
        "sys.stdout.buffer.flush()\n",
        encoding="utf-8",
    )
    params = StdioServerParameters(command=sys.executable, args=["-I", str(script)])
    with open(os.devnull, "w", encoding="utf-8") as stderr, anyio.fail_after(15):
        async with bounded_stdio(params, stderr) as (reader, _):
            result = await reader.receive()
            assert isinstance(result, FrameError)
            assert str(result) == "UPSTREAM_FRAME_TOO_LARGE"
