"""Policy-filtered tool inventory; never disclose a tool without a matching grant."""

import asyncio
import json

from app.authentication.errors import AuthError
from app.discovery.definitions import inspect_definition, walk
from app.inspection.responses import check_output_schema
from app.policy_engine.store import active_policy
from app.schemas.discovery import ResourceBinding
from app.services.agents import require_agent
from app.validators.arguments import UNSUPPORTED


def _candidates(db, pool):
    rows = db.execute(
        """SELECT t.public_name,t.server_id,s.profile_key,d.definition_json,
        d.definition_hash,d.resource_binding_json
        FROM tools t JOIN mcp_servers s ON s.id=t.server_id
        JOIN tool_definitions d ON d.tool_id=t.id
        WHERE t.status='ACTIVE' AND s.is_enabled=1 AND d.review_status='APPROVED'
        ORDER BY t.public_name LIMIT 257"""
    ).fetchall()
    if len(rows) > 256:
        return {}
    items = {}
    for row in rows:
        if pool.state(row["server_id"]) != "CONNECTED" or row["profile_key"] not in pool.profiles:
            continue
        try:
            definition = inspect_definition(json.loads(row["definition_json"]))
            binding = ResourceBinding.model_validate_json(row["resource_binding_json"] or "null")
            if definition.digest != row["definition_hash"]:
                continue
            check_output_schema(definition.document.get("outputSchema"))
            schema = definition.document["inputSchema"]
            if any(isinstance(n, dict) and UNSUPPORTED.intersection(n) for n in walk(schema)):
                continue
        except (AuthError, ValueError, TypeError):
            continue
        name = row["public_name"]
        items[name] = {
            "target": {
                "tool_name": name,
                "definition_hash": definition.digest,
                "action": binding.action,
            },
            "document": {**definition.document, "name": name},
        }
    return items


async def visible_tools(request):
    database = request.app.state.auth.database
    pool = request.app.state.stdio_pool
    authorization = request.headers.get("authorization")
    async with pool.lock:
        with database.session() as db:
            agent = require_agent(db, authorization)
            policy = active_policy(db)
            if policy is None:
                return []
            candidates = _candidates(db, pool)
        try:
            names = await asyncio.to_thread(
                request.app.state.opa.evaluate,
                policy["rego_source"],
                {
                    "agent_id": agent["id"],
                    "rules": policy["rules"],
                    "candidates": [item["target"] for item in candidates.values()],
                },
                "visible",
            )
        except AuthError:
            return []
        with database.session() as db:
            current_agent = require_agent(db, authorization)
            request.app.state.mcp_sessions.require(
                request.headers.get("mcp-session-id"),
                current_agent["id"],
                authorization.partition(" ")[2],
            )
            latest = active_policy(db)
            if latest is None or latest != policy:
                return []
            current = _candidates(db, pool)
            return [
                current[name]["document"]
                for name in sorted(set(names))
                if name in current and current[name] == candidates.get(name)
            ]
