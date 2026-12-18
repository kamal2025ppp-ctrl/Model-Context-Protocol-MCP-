"""Opt-in real local model smoke test, using synthetic metadata only."""

import asyncio
import json

from ai_agent.contracts import AgentError, Tool
from ai_agent.ollama import MODEL, OllamaPlanner


async def main():
    planner = OllamaPlanner()
    tool = Tool(
        "read_record",
        "demo.read_record",
        "Read a synthetic record by its record identifier.",
        {
            "type": "object",
            "properties": {"record_id": {"type": "string"}},
            "required": ["record_id"],
            "additionalProperties": False,
        },
    )
    answer = await planner.propose("Reply with a short greeting in Arabic.", ())
    if not answer.text or answer.call is not None:
        raise AgentError("GREETING_FAILED")
    print(f"{MODEL}: text generation PASS")
    proposal = await planner.propose("Use read_record to read record F001.", (tool,))
    if (
        proposal.call is None
        or proposal.call.alias != tool.alias
        or json.loads(proposal.call.arguments) != {"record_id": "F001"}
    ):
        raise AgentError("TOOL_PROPOSAL_FAILED")
    print(f"{MODEL}: structured tool proposal PASS (no tool was executed)")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except AgentError as error:
        print(f"Local model smoke test failed: {error}")
        raise SystemExit(1) from None
