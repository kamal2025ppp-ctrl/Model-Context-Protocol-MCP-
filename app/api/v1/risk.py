"""Role-scoped risk read models and versioned configuration."""

import json
from typing import Annotated

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from app.approvals.store import _current
from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.authorization.permissions import authorized_session, require_permission
from app.discovery.definitions import canonical_json, fingerprint
from app.gateway.risk import profile

router = APIRouter(prefix="/risk")
READ = {
    "SYSTEM_ADMIN": "calls.read",
    "SECURITY_ADMIN": "calls.read",
    "AUDITOR": "calls.read",
    "APPROVER": "approvals.review",
    "OPERATOR": "servers.operate",
}
Number = Annotated[int, Field(ge=0, le=100)]
Identifier = Annotated[int, Field(gt=0, le=2**63 - 1)]
Resource = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{1,128}$")]


class Settings(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    version: Identifier
    weights: list[Number] = Field(min_length=8, max_length=8)
    limits: list[Number] = Field(min_length=3, max_length=3)
    tools: list[Identifier] = Field(max_length=100)
    add: list[Resource] = Field(max_length=100)
    remove: list[Resource] = Field(max_length=100)


def security(actor):
    if actor["role"] != "SECURITY_ADMIN":
        raise AuthError(403, "PERMISSION_DENIED")


@router.get("/settings")
def settings(request: Request):
    with authorized_session(request, "policy.activate") as (db, actor):
        security(actor)
        config = profile(db)
        config["resource_count"] = len(config.pop("resources"))
        return config


@router.put("/settings")
def update(request: Request, body: Settings):
    with authorized_session(request, "policy.activate", write=True) as (db, actor):
        security(actor)
        old = profile(db)
        if old["version"] != body.version:
            raise AuthError(409, "RISK_VERSION_CHANGED")
        a, b, c = body.limits
        if sum(body.weights) != 100 or not a < b < c < 100:
            raise AuthError(422, "INVALID_RISK_SETTINGS")
        tools = sorted(set(body.tools))
        for tool in tools:
            if not db.execute("SELECT 1 FROM tools WHERE id=?", (tool,)).fetchone():
                raise AuthError(422, "INVALID_RISK_SETTINGS")
        resources = set(old["resources"])
        resources.difference_update(map(fingerprint, body.remove))
        resources.update(map(fingerprint, body.add))
        if len(resources) > 100:
            raise AuthError(422, "INVALID_RISK_SETTINGS")
        config = {
            "weights": body.weights,
            "limits": body.limits,
            "tools": tools,
            "resources": sorted(resources),
        }
        version = body.version + 1
        now = timestamp()
        db.execute(
            "INSERT INTO risk_profiles VALUES (?,?,?,?)",
            (version, canonical_json(config), actor["user_id"], now),
        )
        db.execute(
            """INSERT INTO audit_logs(user_id,event_code,outcome,details_json,created_at)
            VALUES (?,'RISK_PROFILE_UPDATED','SUCCESS',?,?)""",
            (actor["user_id"], canonical_json({"risk_version": version}), now),
        )
        return {"version": version}


@router.get("")
def scores(
    request: Request,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
    offset: Annotated[int, Query(ge=0, le=1000000)] = 0,
    band: Annotated[int, Query(ge=0, le=3)] | None = None,
    agent: Identifier | None = None,
    server: Identifier | None = None,
    tool: Annotated[str, Query(max_length=160)] = "",
):
    with authorized_session(request, tuple(READ.values())) as (db, actor):
        role = actor["role"]
        require_permission(db, actor, READ[role])
        user = actor["user_id"]
        sql = """ FROM risk_scores r JOIN tool_calls c ON c.id=r.call_id
            JOIN agents g ON g.id=c.agent_id
            JOIN risk_profiles v ON v.version=r.version
            LEFT JOIN approval_requests p ON p.call_id=c.id
            WHERE c.created_at>=?"""
        args = [timestamp(-86400 * days)]
        if role == "OPERATOR":
            sql += " AND r.owner=? AND g.owner_id=?"
            args.extend([user, user])
        if role == "APPROVER":
            sql += """ AND p.status='PENDING' AND p.expires_at>? AND r.owner<>?
                AND g.owner_id<>? AND c.decision='REQUIRE_APPROVAL'
                AND c.execution_status='NOT_SENT'"""
            args.extend([timestamp(), user, user])
            pending = db.execute("SELECT c.*,p.id AS id_for_review" + sql, args)
            valid = [
                row["id_for_review"]
                for row in pending
                if _current(db, {**dict(row), "id": row["id_for_review"]})
            ]
            sql += " AND p.id IN (SELECT value FROM json_each(?))"
            args.append(json.dumps(valid))
        if agent is not None:
            sql += " AND c.agent_id=?"
            args.append(agent)
        if server is not None:
            sql += " AND r.server=?"
            args.append(server)
        if tool:
            sql += " AND r.server IS NOT NULL AND c.tool_name=?"
            args.append(tool)
        counts = [0] * 4
        for level, count in db.execute("SELECT r.band,count(*)" + sql + " GROUP BY r.band", args):
            counts[level] = count
        if band is not None:
            sql += " AND r.band=?"
            args.append(band)
        fields = """SELECT r.call_id,r.server,r.version,r.points,r.score,r.band,
            c.agent_id,c.created_at,c.decision,p.id AS approval_id,
            json_extract(v.settings,'$.weights') AS weights,
            json_extract(v.settings,'$.limits') AS limits,
            CASE WHEN r.server IS NOT NULL THEN c.tool_name END AS tool"""
        rows = db.execute(
            fields + sql + " ORDER BY c.created_at DESC,c.id DESC LIMIT 20 OFFSET ?",
            [*args, offset],
        )
        items = []
        for row in rows:
            item = dict(row)
            item["points"] = json.loads(item["points"])
            if role not in {"SECURITY_ADMIN", "APPROVER"}:
                item.pop("approval_id")
            for key in ("weights", "limits"):
                if role in {"AUDITOR", "SECURITY_ADMIN"}:
                    item[key] = json.loads(item[key])
                else:
                    item.pop(key)
            items.append(item)
        return {"items": items, "counts": counts}
