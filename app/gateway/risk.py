"""Compute one risk snapshot before dispatch and persist it with the final decision."""

import json

from app.authentication.tokens import timestamp
from app.discovery.definitions import canonical_json, fingerprint


def profile(db):
    row = db.execute("SELECT * FROM risk_profiles ORDER BY version DESC LIMIT 1").fetchone()
    return {"version": row["version"], **json.loads(row["settings"])}


def calculate(db, reason, agent, row, action, resource, dashboard_session):
    config = profile(db)
    recent, denied, older = db.execute(
        """SELECT count(*) FILTER(WHERE created_at>=?),
        count(*) FILTER(WHERE decision='DENY' AND created_at>=?),
        count(*) FILTER(WHERE decision='DENY' AND created_at<?)
        FROM tool_calls WHERE agent_id=? AND created_at>=?""",
        (timestamp(-60), timestamp(-300), timestamp(-300), agent["id"], timestamp(-86400)),
    ).fetchone()
    sensitive = row is None or row["tool_id"] in config["tools"]
    integrity = action is None or reason in {
        "DEFINITION_CHANGED",
        "DEFINITION_INVALID",
        "RESOURCE_INVALID",
        "INVALID_SCHEMA",
        "RESOURCE_BINDING_INVALID",
    }
    if dashboard_session is None:
        expires = agent["expires_at"]
    else:
        expires = db.execute(
            "SELECT expires_at FROM admin_sessions WHERE id=?", (dashboard_session,)
        ).fetchone()[0]
    signals = (
        100 if sensitive else 50 if action == "write" else 0,
        0 if action == "read" else 100,
        100 if resource is None or fingerprint(resource) in config["resources"] else 0,
        min(100, older * 20),
        min(100, denied * 25),
        100 if integrity else 0,
        min(100, max(0, recent - 4) * 10),
        100 if expires <= timestamp(300) else 0,
    )
    points = [(w * s + 50) // 100 for w, s in zip(config["weights"], signals, strict=True)]
    score = sum(points)
    band = sum(score > limit for limit in config["limits"])
    version = config["version"]
    return score, band, version, points


def assess(db, result, agent, row, snapshot):
    call = result["call_id"]
    score, band, version, points = snapshot
    server = row["server_id"] if row else None
    db.execute(
        "INSERT INTO risk_scores VALUES (?,?,?,?,?,?,?)",
        (call, agent["owner_id"], server, version, canonical_json(points), score, band),
    )
    details = canonical_json({"risk_score": score, "risk_version": version})
    db.execute(
        """INSERT INTO audit_logs
        (agent_id,call_id,event_code,object_ref,outcome,details_json,created_at)
        VALUES (?,?,'RISK_SCORED',?,'SUCCESS',?,?)""",
        (agent["id"], call, f"call:{call}", details, timestamp()),
    )
    if band >= 2:
        event = "RISK_CRITICAL" if band == 3 else "RISK_HIGH"
        db.execute(
            """INSERT INTO security_events
            (call_id,event_type,severity,details_json,review_status,created_at)
            VALUES (?,?,'HIGH',?,'OPEN',?)""",
            (call, event, details, timestamp()),
        )
