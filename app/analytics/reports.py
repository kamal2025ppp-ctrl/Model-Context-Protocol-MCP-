"""Read-only aggregates over real recorded gateway activity."""

from datetime import datetime, timedelta
from math import ceil

from app.audit import observability as logs
from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.models.states import Decision, EventSeverity, EventStatus, ExecutionStatus, ResponseStatus
from app.policy_engine.store import active_policy

MAX_DAYS = 90


def period(start, end):
    end = logs.utc(end) or timestamp()
    end_dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
    try:
        if start is None:
            default_start = end_dt - timedelta(days=7)
            start = default_start.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        else:
            start = logs.utc(start)
        start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
    except (ValueError, OverflowError) as error:
        raise AuthError(422, "TIME_RANGE_INVALID") from error
    if not timedelta(0) < end_dt - start_dt <= timedelta(days=MAX_DAYS):
        raise AuthError(422, "TIME_RANGE_INVALID")
    return {"start": start, "end": end, "timezone": "UTC"}


def _counts(db, table, field, enum, window):
    return logs.grouped(
        db,
        " FROM " + table,
        field,
        [state.value for state in enum],
        window["start"],
        window["end"],
    )


def decision_report(db, window):
    counts = _counts(db, "tool_calls", "decision", Decision, window)
    total = sum(counts.values())
    return {
        "period": window,
        "total_calls": total,
        "decisions": counts,
        "denial_rate": counts["DENY"] / total if total else None,
        "execution": _counts(db, "tool_calls", "execution_status", ExecutionStatus, window),
        "responses": _counts(db, "tool_calls", "response_status", ResponseStatus, window),
    }


def security_report(db, window):
    severity = _counts(db, "security_events", "severity", EventSeverity, window)
    return {
        "period": window,
        "total_events": sum(severity.values()),
        "severity": severity,
        "review_status": _counts(db, "security_events", "review_status", EventStatus, window),
        "decisions": _counts(db, "tool_calls", "decision", Decision, window),
    }


def performance_report(db, window):
    where, args = logs.filters({}, window["start"], window["end"])
    where += " AND processing_ms IS NOT NULL"
    count, average, minimum, maximum = db.execute(
        "SELECT count(*),avg(processing_ms),min(processing_ms),max(processing_ms)"
        " FROM tool_calls" + where,
        args,
    ).fetchone()
    p95 = None
    if count:
        p95 = db.execute(
            "SELECT processing_ms FROM tool_calls"
            + where
            + " ORDER BY processing_ms LIMIT 1 OFFSET ?",
            (*args, ceil(count * 0.95) - 1),
        ).fetchone()[0]
    return {
        "period": window,
        "metric": "recorded_processing_ms",
        "includes_upstream_execution": True,
        "sample_count": count,
        "mean_ms": average,
        "min_ms": minimum,
        "max_ms": maximum,
        "p95_ms": p95,
    }


def entity_report(db, window, kind, offset, limit):
    if kind == "tools":
        source = logs.CALL_FROM
        identifier = "t.id"
        fields = "t.id AS id,t.public_name AS name"
    else:
        source = " FROM tool_calls c JOIN agents a ON a.id=c.agent_id"
        identifier = "a.id"
        fields = "a.id AS id,a.name AS name"
    where, args = logs.filters({}, window["start"], window["end"], "c.created_at")
    # Never group on arbitrary, unregistered names supplied in denied requests.
    where += " AND " + identifier + " IS NOT NULL"
    count_sql = "SELECT count(DISTINCT " + identifier + ")" + source + where
    total = db.execute(count_sql, args).fetchone()[0]
    rows = db.execute(
        "SELECT " + fields + ",count(*) AS calls,"
        "sum(c.decision='ALLOW') AS allowed,sum(c.decision='DENY') AS denied,"
        "sum(c.decision='REQUIRE_APPROVAL') AS requires_approval,"
        "sum(c.execution_status='SUCCEEDED') AS succeeded,"
        "sum(c.response_status='BLOCKED') AS blocked"
        + source
        + where
        + " GROUP BY "
        + identifier
        + " ORDER BY calls DESC,id ASC LIMIT ? OFFSET ?",
        (*args, limit, offset),
    )
    return {
        "period": window,
        "items": [dict(row) for row in rows],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


def charts(db, window):
    start = datetime.fromisoformat(window["start"].replace("Z", "+00:00")).date()
    end = datetime.fromisoformat(window["end"].replace("Z", "+00:00"))
    buckets = {}
    last = (end - timedelta(microseconds=1)).date()
    for index in range((last - start).days + 1):
        day = start + timedelta(days=index)
        buckets[day.isoformat()] = {
            "date": day.isoformat(),
            "calls": 0,
            "allowed": 0,
            "denied": 0,
            "requires_approval": 0,
            "events": 0,
            "blocked_responses": 0,
        }
    args = (window["start"], window["end"])
    for row in db.execute(
        """SELECT substr(created_at,1,10) AS day,count(*) AS calls,
        sum(decision='ALLOW') AS allowed,sum(decision='DENY') AS denied,
        sum(decision='REQUIRE_APPROVAL') AS requires_approval,
        sum(response_status='BLOCKED') AS blocked_responses
        FROM tool_calls WHERE created_at>=? AND created_at<? GROUP BY day""",
        args,
    ):
        if row["day"] in buckets:
            buckets[row["day"]].update({k: row[k] for k in row.keys() if k != "day"})
    for row in db.execute(
        """SELECT substr(created_at,1,10) AS day,count(*) AS events
        FROM security_events WHERE created_at>=? AND created_at<? GROUP BY day""",
        args,
    ):
        if row["day"] in buckets:
            buckets[row["day"]]["events"] = row["events"]
    return {"period": window, "interval": "day", "items": list(buckets.values())}


def overview(db, window):
    now = timestamp()
    inventory = {
        "users": db.execute("SELECT count(*) FROM users").fetchone()[0],
        "agents": db.execute("SELECT count(*) FROM agents").fetchone()[0],
        "valid_agent_credentials": db.execute(
            """SELECT count(*) FROM agents a JOIN users u ON a.owner_id=u.id
            WHERE a.is_active=1 AND u.is_active=1 AND a.expires_at>?""",
            (now,),
        ).fetchone()[0],
        "servers": db.execute("SELECT count(*) FROM mcp_servers").fetchone()[0],
        "tools": db.execute("SELECT count(*) FROM tools").fetchone()[0],
        "active_tools": db.execute("SELECT count(*) FROM tools WHERE status='ACTIVE'").fetchone()[
            0
        ],
        "pending_approvals": db.execute(
            "SELECT count(*) FROM approval_requests WHERE status='PENDING' AND expires_at>?",
            (now,),
        ).fetchone()[0],
        "open_events": db.execute(
            "SELECT count(*) FROM security_events WHERE review_status='OPEN'"
        ).fetchone()[0],
    }
    return {
        "period": window,
        "inventory_as_of": now,
        "inventory": inventory,
        "calls": decision_report(db, window),
        "security": security_report(db, window),
        "performance": performance_report(db, window),
    }


def components(db, pool, engine):
    policy = active_policy(db)
    servers = db.execute("SELECT id,is_enabled FROM mcp_servers ORDER BY id")
    counts = dict.fromkeys(("CONNECTED", "CONNECTING", "DISCONNECTED", "DISABLED"), 0)
    for server in servers:
        state = pool.state(server["id"]) if server["is_enabled"] else "DISABLED"
        counts[state] += 1
    return {
        "database": "READABLE",
        "gateway": "ONLINE",
        "policy": {
            "status": "VALID" if policy else "NO_VALID_ACTIVE_POLICY",
            "version": policy["version_no"] if policy else None,
        },
        "opa": "CONFIGURED" if getattr(engine, "executable", None) else "NOT_CONFIGURED",
        "opa_live_probe": False,
        "servers": counts,
        "as_of": timestamp(),
    }
