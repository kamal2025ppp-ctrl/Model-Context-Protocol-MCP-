"""Interactive local command line: python -m mcp_client."""

import argparse
import asyncio
import json
from getpass import getpass

from mcp_client.client import DEFAULT_ENDPOINT, connect, validate_endpoint


def show(value):
    # JSON encoding keeps control characters in untrusted tool output escaped.
    print(json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False))


async def ask(prompt):
    return await asyncio.to_thread(input, prompt)


async def run(endpoint, credential):
    pending = None
    async with connect(endpoint, credential) as client:
        print("Connected to MCP Sentinel (2025-11-25).")
        while True:
            print("\n1. List authorized tools")
            print("2. Call a tool")
            print("3. Retry pending call after human approval")
            print("4. Exit")
            choice = (await ask("Choice: ")).strip()
            if choice == "4":
                return
            if choice == "1":
                tools = await client.list_tools()
                show(tools)
                if not tools:
                    print("No authorized tools. Check the agent's grants and tool review.")
                continue
            if choice not in {"2", "3"}:
                print("Choose 1, 2, 3 or 4.")
                continue
            if choice == "3":
                if pending is None:
                    print("No pending approval in this client session.")
                    continue
                name, arguments, approval_id = pending
                show({"tool": name, "arguments": arguments, "approval_id": approval_id})
                if (await ask("Approved in dashboard? Type yes to retry: ")).strip() != "yes":
                    continue
            else:
                name = (await ask("Exact public tool name: ")).strip()
                try:
                    raw = await ask("Arguments (JSON object): ")
                    arguments = json.loads(raw)
                    if not isinstance(arguments, dict):
                        raise ValueError("Expected a JSON object")
                    json.dumps(arguments, allow_nan=False)
                except (ValueError, RecursionError):
                    print("Invalid JSON object.")
                    continue
                approval_id = None
                if (await ask("Send this call? Type yes: ")).strip() != "yes":
                    continue
            # Keep the last pending request until the user explicitly retries or replaces it.
            result = await client.call(name, arguments, approval_id)
            show(result)
            metadata = result.get("_meta", {})
            if metadata.get("sentinelDecision") == "REQUIRE_APPROVAL":
                identifier = metadata.get("sentinelApprovalId")
                if identifier:
                    pending = (name, arguments, identifier)
                    print("Review this ID using an approver account in the Sentinel dashboard.")
            elif choice == "3" and not result.get("isError"):
                pending = None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT)
    args = parser.parse_args()
    try:
        endpoint = validate_endpoint(args.endpoint)
        credential = getpass("Agent credential (hidden): ").strip()
        asyncio.run(run(endpoint, credential))
    except (KeyboardInterrupt, EOFError):
        print("\nClient closed.")
    except Exception:
        # Do not echo SDK/network exceptions that might contain sensitive request details.
        print("Connection or request failed. Check the local gateway, credential and session.")
        print("If a write was sent, inspect the audit log before retrying.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
