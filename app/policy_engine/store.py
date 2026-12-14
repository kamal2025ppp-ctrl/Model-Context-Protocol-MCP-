"""Versioned policies persisted in the existing security_policies table."""

import json

from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.discovery.definitions import canonical_json, fingerprint
from app.policy_engine.opa import trusted_source
from app.schemas.policies import PolicyDraft


def digest(source, rules):
    return fingerprint({"rego": source, "rules": rules})


def _view(row):
    result = dict(row)
    result["rules"] = json.loads(result.pop("policy_data_json"))["rules"]
    return result


def get_policy(db, policy_id):
    row = db.execute("SELECT * FROM security_policies WHERE id=?", (policy_id,)).fetchone()
    if row is None:
        raise AuthError(404, "POLICY_NOT_FOUND")
    return _view(row)


def active_policy(db):
    row = db.execute("SELECT * FROM security_policies WHERE status='ACTIVE'").fetchone()
    if row is None:
        return None
    try:
        item = _view(row)
        verify(item)
        return item
    except (AuthError, ValueError, TypeError, KeyError):
        return None


def verify(item):
    try:
        rules = PolicyDraft.model_validate({"rules": item["rules"]}).model_dump()["rules"]
        computed = digest(item["rego_source"], rules)
        if item["rego_source"] != trusted_source() or computed != item["policy_hash"]:
            raise ValueError("Policy integrity mismatch")
    except (ValueError, TypeError, KeyError, OSError) as error:
        raise AuthError(409, "POLICY_INTEGRITY_INVALID") from error


def audit(db, actor, policy_id, event):
    db.execute(
        """INSERT INTO audit_logs
        (user_id,event_code,object_ref,outcome,details_json,created_at)
        VALUES (?,?,?,'SUCCESS','{}',?)""",
        (actor, event, f"policy:{policy_id}", timestamp()),
    )


def list_policies(db, offset, limit):
    total = db.execute("SELECT count(*) FROM security_policies").fetchone()[0]
    rows = db.execute(
        """SELECT id,version_no,policy_hash,status,author_id,created_at,activated_at
        FROM security_policies ORDER BY version_no DESC LIMIT ? OFFSET ?""",
        (limit, offset),
    )
    return {"items": [dict(row) for row in rows], "total": total, "offset": offset, "limit": limit}


def create(db, actor, rules):
    source = trusted_source()
    version = db.execute("SELECT coalesce(max(version_no),0)+1 FROM security_policies").fetchone()[
        0
    ]
    policy_id = db.execute(
        """INSERT INTO security_policies
        (version_no,rego_source,policy_data_json,policy_hash,status,author_id,created_at)
        VALUES (?,?,?,?,'DRAFT',?,?)""",
        (
            version,
            source,
            canonical_json({"rules": rules}),
            digest(source, rules),
            actor,
            timestamp(),
        ),
    ).lastrowid
    audit(db, actor, policy_id, "POLICY_CREATED")
    return get_policy(db, policy_id)


def checked(db, policy_id, expected_hash, status=None):
    item = get_policy(db, policy_id)
    verify(item)
    if item["policy_hash"] != expected_hash or (status and item["status"] != status):
        raise AuthError(409, "POLICY_VERSION_CHANGED")
    return item


def edit(db, actor, policy_id, body):
    item = checked(db, policy_id, body.expected_hash, "DRAFT")
    rules = body.model_dump()["rules"]
    db.execute(
        "UPDATE security_policies SET policy_data_json=?,policy_hash=? WHERE id=?",
        (canonical_json({"rules": rules}), digest(item["rego_source"], rules), policy_id),
    )
    audit(db, actor, policy_id, "POLICY_UPDATED")
    return get_policy(db, policy_id)


def verify_targets(db, item):
    for rule in item["rules"]:
        agent = db.execute(
            """SELECT 1 FROM agents a JOIN users u ON u.id=a.owner_id
            WHERE a.id=? AND a.is_active=1 AND u.is_active=1""",
            (rule["agent_id"],),
        ).fetchone()
        tool = db.execute(
            """SELECT d.resource_binding_json FROM tools t
            JOIN tool_definitions d ON t.id=d.tool_id
            JOIN mcp_servers s ON s.id=t.server_id
            WHERE t.public_name=? AND t.status='ACTIVE' AND s.is_enabled=1
            AND d.review_status='APPROVED' AND d.definition_hash=?""",
            (rule["tool_name"], rule["definition_hash"]),
        ).fetchone()
        binding = json.loads(tool[0] or "{}") if tool else {}
        if not agent or binding.get("action") != rule["action"]:
            raise AuthError(422, "POLICY_TARGET_INVALID")


def activate(db, actor, policy_id, expected_hash, status):
    item = checked(db, policy_id, expected_hash, status)
    verify_targets(db, item)
    db.execute("UPDATE security_policies SET status='RETIRED' WHERE status='ACTIVE'")
    db.execute(
        "UPDATE security_policies SET status='ACTIVE',activated_at=? WHERE id=?",
        (timestamp(), policy_id),
    )
    db.execute(
        "UPDATE approval_requests SET status='INVALIDATED' WHERE status IN ('PENDING','APPROVED')"
    )
    audit(db, actor, policy_id, "POLICY_ACTIVATED" if status == "DRAFT" else "POLICY_ROLLBACK")
    return get_policy(db, policy_id)


def deactivate(db, actor, policy_id, expected_hash):
    checked(db, policy_id, expected_hash, "ACTIVE")
    db.execute("UPDATE security_policies SET status='RETIRED' WHERE id=?", (policy_id,))
    db.execute(
        "UPDATE approval_requests SET status='INVALIDATED' WHERE status IN ('PENDING','APPROVED')"
    )
    audit(db, actor, policy_id, "POLICY_DEACTIVATED")
    return get_policy(db, policy_id)
