"""Local interactive operator console; no unattended approval or saved credentials."""

import argparse
import asyncio
import json
import os
from dataclasses import asdict
from getpass import getpass
from unicodedata import category

from ai_agent.engine import Agent
from ai_agent.providers import HttpProvider
from mcp_client.client import DEFAULT_ENDPOINT, connect, validate_endpoint


async def confirm_tool(name, args):
    print(json.dumps({"tool": name, "arguments": args}, ensure_ascii=True, indent=2))
    answer = await asyncio.to_thread(input, "Submit this exact request to Sentinel? Type yes: ")
    return answer.strip() == "yes"


async def console(args, token, key):
    provider = HttpProvider(args.provider, args.model, key, protected=(token,))
    async with connect(args.endpoint, token) as gateway:
        agent = Agent(gateway, provider, protected=(token, key), confirm=confirm_tool)
        print("Connected to MCP Sentinel. /resume after dashboard approval; /cancel; /exit.")
        while True:
            prompt = (await asyncio.to_thread(input, "You: ")).strip()
            if prompt == "/exit":
                return
            if prompt == "/resume":
                confirm = await asyncio.to_thread(input, "Approved in dashboard? Type yes: ")
                if confirm.strip() != "yes":
                    continue
                result = await agent.resume()
            elif prompt == "/cancel":
                result = await agent.cancel()
            elif prompt:
                result = await agent.run(prompt)
            else:
                continue
            # Preserve Arabic text while escaping terminal and bidi control characters.
            encoded = json.dumps(asdict(result), ensure_ascii=False, indent=2)
            print(
                "".join(
                    char
                    if char == "\n" or category(char) not in {"Cc", "Cf"}
                    else f"\\u{ord(char):04x}"
                    for char in encoded
                )
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", required=True, choices=["openai", "anthropic"])
    parser.add_argument(
        "--model", required=True, help="Tool-capable model ID from your API account"
    )
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    args = parser.parse_args()
    try:
        args.endpoint = validate_endpoint(args.endpoint)
        print("Synthetic laboratory only. The selected external API receives your task,")
        print("authorized tool descriptions/schemas and status receipts. API charges may apply.")
        print("Do not enter confidential or real personal data. Each task has separate context.")
        if input("Continue with this data transfer? Type yes: ").strip() != "yes":
            return 0
        token = getpass("Sentinel agent credential (hidden): ").strip()
        env_name = "OPENAI_API_KEY" if args.provider == "openai" else "ANTHROPIC_API_KEY"
        key = os.environ.get(env_name) or getpass("Provider API key (hidden): ").strip()
        if not token or not key:
            print("Both credentials are required.")
            return 1
        asyncio.run(console(args, token, key))
    except (KeyboardInterrupt, EOFError):
        print("Closed. Any dispatched tool may require audit review.")
    except Exception:
        print("Unable to start or continue. Check provider, model, credentials and local gateway.")
        print("If a tool was sent, inspect the audit log before retrying.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
