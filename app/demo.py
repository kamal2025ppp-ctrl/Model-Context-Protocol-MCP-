"""Explicit isolated demo launcher: real SQLite and MCP gateway, synthetic records only."""

import argparse
import asyncio
import json
import os
import secrets
import shutil
import sys
from pathlib import Path
from uuid import uuid4

import uvicorn
from fastapi.testclient import TestClient

from app.approvals import store as approvals
from app.authentication.bootstrap import bootstrap_admin
from app.authentication.passwords import hash_password
from app.authentication.tokens import timestamp
from app.config.codespaces import codespace_origin
from app.config.protected_demo import check_profiles, restart_private_lab
from app.config.server_profiles import load_profiles
from app.database.initializer import initialize
from app.database.manager import Database
from app.demo_independent import setup_independent
from app.discovery import store as discovery
from app.discovery.catalog import read_catalog
from app.discovery.definitions import canonical_json, fingerprint
from app.main import create_app
from app.maintenance.vault import BackupVault
from app.mcp_adapter.stdio_pool import StdioPool
from app.policy_engine import store as policies
from app.policy_engine.opa import OpaEngine, trusted_source, verify_engine
from app.schemas.discovery import Approve, Review
from app.services import agents, servers, users

ROOT = Path(__file__).resolve().parents[1]
ACCOUNTS = (
    ("demo-security", "Security Operations", "SECURITY_ADMIN"),
    ("demo-approver", "Approval Reviewer", "APPROVER"),
    ("demo-auditor", "Compliance Auditor", "AUDITOR"),
    ("demo-operator", "Lab Operator", "OPERATOR"),
)


async def prepare(directory: Path, password: str, *, clean: bool = False, passwords=None):
    # A new directory is mandatory; never seed a database selected by environment variables.
    verify_engine(OpaEngine(), trusted_source())
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    database = Database(directory / "sentinel-demo.sqlite3")
    initialize(database.path)
    profile_path = directory / "profiles.json"
    profile_path.write_text(
        json.dumps(
            {
                key: {
                    "executable": sys.executable,
                    "script": str(ROOT / "mcp_servers" / "demo_server.py"),
                }
                for key in ("demo_lab", "demo_archive")
            }
        ),
        encoding="utf-8",
    )
    profiles = load_profiles(profile_path)
    admin = bootstrap_admin(database, "demo-admin", "System Administrator", password)
    with database.session(write=True) as db:
        ids = {
            username: users.create_user(
                db,
                admin,
                username,
                display,
                hash_password(passwords[username] if passwords else password),
                role,
            )["id"]
            for username, display, role in ACCOUNTS
        }
        security = ids["demo-security"]
        reviewer = ids["demo-approver"]
        clients = [
            agents.create_agent(db, admin, name, admin)["id"]
            for name in ("Research Assistant", "Inventory Agent", "Support Agent", "Archive Agent")
        ]
        credential = agents.issue(db, admin, clients[0])["credential"]
        agents.issue(db, admin, clients[1])
        agents.issue(db, admin, clients[2])
        agents.set_status(db, admin, clients[3], False)
        live = servers.create_server(db, admin, "Sentinel Test Laboratory", "demo_lab", profiles)
        archive = servers.create_server(db, admin, "Offline Archive", "demo_archive", profiles)
        servers.update_server(db, admin, archive["id"], {"is_enabled": False})
    pool = StdioPool(profiles)
    try:
        await pool.connect(live["id"], "demo_lab")
        catalog = await read_catalog(pool.connections[live["id"]].ready.result())
    finally:
        await pool.close()
    with database.session(write=True) as db:
        discovery.synchronize(db, security, live["id"], catalog)
        indexed = {}
        for item in discovery.list_tools(db, 0, 100)["items"]:
            version = discovery.definitions(db, item["id"], 0, 1)["items"][0]
            name = item["name"]
            if name == "legacy_lookup":
                discovery.review(
                    db,
                    security,
                    version["id"],
                    Review(expected_hash=version["definition_hash"], note="Demo rejected tool"),
                    False,
                )
            elif name != "diagnostic_note":
                action = "write" if name == "update_record" else "read"
                arg = "record_id" if name in ("read_record", "update_record") else "resource"
                discovery.review(
                    db,
                    security,
                    version["id"],
                    Approve(
                        expected_hash=version["definition_hash"],
                        note="Reviewed synthetic laboratory tool",
                        binding={"action": action, "resource_argument": arg},
                        acknowledge_indicators=bool(version["indicators"]),
                    ),
                    True,
                )
            indexed[name] = (item, version)
        rules = []
        for client in clients[:3]:
            for name, resource, effect in (
                ("read_record", "F001", "ALLOW"),
                ("read_record", "F002", "ALLOW"),
                ("read_record", "F003", "DENY"),
                ("update_record", "F002", "REQUIRE_APPROVAL"),
                ("get_status", "LAB", "ALLOW"),
            ):
                tool, definition = indexed[name]
                rules.append(
                    {
                        "agent_id": client,
                        "tool_name": tool["public_name"],
                        "definition_hash": definition["definition_hash"],
                        "action": "write" if name == "update_record" else "read",
                        "resource": resource,
                        "effect": effect,
                    }
                )
        old = policies.create(db, security, [])
        policies.activate(db, security, old["id"], old["policy_hash"], "DRAFT")
        policy = policies.create(db, security, rules)
        policies.activate(db, security, policy["id"], policy["policy_hash"], "DRAFT")
        policies.create(db, security, rules[:5])
        if not clean:
            seed_history(db, clients[:3], indexed, policy["id"], reviewer)
    BackupVault(database.path).create()
    names = {key: item[0]["public_name"] for key, item in indexed.items()}
    return database.path, profile_path, credential, names


def seed_history(db, clients, indexed, policy_id, reviewer):
    """Deliberately synthetic historical fixtures, never production measurements."""
    states = (
        ("ALLOW", "SUCCEEDED", "RELEASED", "POLICY_ALLOW"),
        ("ALLOW", "SUCCEEDED", "RELEASED", "POLICY_ALLOW"),
        ("ALLOW", "SUCCEEDED", "BLOCKED", "POLICY_ALLOW"),
        ("DENY", "NOT_SENT", "ERROR", "POLICY_DENY"),
        ("DENY", "NOT_SENT", "ERROR", "INVALID_SCHEMA"),
        ("REQUIRE_APPROVAL", "NOT_SENT", "ERROR", "APPROVAL_REQUIRED"),
        ("ALLOW", "FAILED", "ERROR", "POLICY_ALLOW"),
        ("ALLOW", "UNKNOWN", "ERROR", "POLICY_ALLOW"),
    )
    for i in range(240):
        decision, execution, response, reason = states[(i * 7 + i // 9) % len(states)]
        name = "update_record" if decision == "REQUIRE_APPROVAL" else "read_record"
        tool, version = indexed[name]
        resource = "F002" if name == "update_record" else "F001"
        args = {"record_id": resource}
        if name == "update_record":
            args["value"] = "Reviewed fixture"
        call_id = str(uuid4())
        created = timestamp(-3600 - (i * 1733) % (6 * 86400))
        agent_id = clients[i % len(clients)]
        db.execute(
            """INSERT INTO tool_calls
            (id,agent_id,rpc_id,tool_name,definition_id,policy_id,arguments_hash,
            arguments_safe_json,resource_key,action,decision,reason_code,execution_status,
            response_status,created_at,dispatched_at,finished_at,processing_ms)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                call_id,
                agent_id,
                canonical_json(i),
                tool["public_name"],
                version["id"],
                policy_id,
                fingerprint(args),
                approvals.safe_summary(args, resource) if decision == "REQUIRE_APPROVAL" else None,
                fingerprint(resource),
                "write" if name == "update_record" else "read",
                decision,
                reason,
                execution,
                response,
                created,
                created if execution != "NOT_SENT" else None,
                created,
                20.0 + (i * 37) % 190,
            ),
        )
        db.execute(
            """INSERT INTO audit_logs
            (agent_id,call_id,event_code,object_ref,outcome,details_json,created_at)
            VALUES (?,?,'DEMO_FIXTURE',?,?,?,?)""",
            (
                agent_id,
                call_id,
                "call:" + call_id,
                decision,
                canonical_json({"reason": reason}),
                created,
            ),
        )
        if response == "BLOCKED" or decision == "DENY" or execution == "UNKNOWN":
            event = (
                "RESPONSE_BLOCKED"
                if response == "BLOCKED"
                else "EXECUTION_UNKNOWN"
                if execution == "UNKNOWN"
                else "UNAUTHORIZED_TOOL_CALL"
            )
            state = ("OPEN", "ACKNOWLEDGED", "CLOSED")[i % 3]
            db.execute(
                """INSERT INTO security_events
                (call_id,definition_id,event_type,severity,details_json,review_status,
                reviewer_id,reviewed_at,created_at) VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    call_id,
                    version["id"],
                    event,
                    "HIGH" if decision != "DENY" else "MEDIUM",
                    canonical_json({"reason": reason}),
                    state,
                    reviewer if state != "OPEN" else None,
                    created if state != "OPEN" else None,
                    created,
                ),
            )
        if decision == "REQUIRE_APPROVAL":
            state = ("EXPIRED", "REJECTED", "CONSUMED", "INVALIDATED")[i % 4]
            db.execute(
                """INSERT INTO approval_requests
                (id,call_id,status,reviewer_id,review_note,created_at,expires_at,
                reviewed_at,consumed_at) VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    str(uuid4()),
                    call_id,
                    state,
                    reviewer if state != "EXPIRED" else None,
                    "Synthetic historical fixture",
                    created,
                    timestamp(-1800),
                    created if state != "EXPIRED" else None,
                    created if state == "CONSUMED" else None,
                ),
            )


def exercise_gateway(app, origin, credential, names):
    # Real gateway admission/OPA/stdio execution, with an isolated ASGI test transport.
    with TestClient(app, base_url=origin) as client:
        headers = {
            "Authorization": "Bearer " + credential,
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-11-25",
        }
        response = client.post(
            "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "sentinel-demo", "version": "1"},
                },
            },
        )
        response.raise_for_status()
        headers["Mcp-Session-Id"] = response.headers["Mcp-Session-Id"]
        client.post(
            "/mcp", headers=headers, json={"jsonrpc": "2.0", "method": "notifications/initialized"}
        ).raise_for_status()
        for name, arguments, expected in (
            ("read_record", {"record_id": "F001"}, "ALLOW"),
            ("read_record", {"record_id": "F003"}, "DENY"),
            ("update_record", {"record_id": "F002", "value": "Demo update"}, "REQUIRE_APPROVAL"),
            ("update_record", {"record_id": "F002", "value": "Second demo"}, "REQUIRE_APPROVAL"),
        ):
            response = client.post(
                "/mcp",
                headers=headers,
                json={
                    "jsonrpc": "2.0",
                    "id": uuid4().hex,
                    "method": "tools/call",
                    "params": {"name": names[name], "arguments": arguments},
                },
            )
            response.raise_for_status()
            result = response.json()["result"]
            assert result["_meta"]["sentinelDecision"] == expected, result
            if expected == "ALLOW":
                assert not result["isError"], result
        client.delete("/mcp", headers=headers).raise_for_status()


def repair_demo_roles(path: Path):
    """Restore the documented fixture roles on a validated isolated demo resume."""
    initialize(path)
    with Database(path).session(write=True) as db:
        admin = db.execute(
            """SELECT u.id FROM users u JOIN roles r ON r.id=u.role_id
            WHERE u.username='demo-admin' AND u.is_active=1 AND r.code='SYSTEM_ADMIN'"""
        ).fetchone()
        if admin is None:
            print("Demo admin is not active; fixture roles were not changed.", flush=True)
            return
        for username, _, expected in ACCOUNTS:
            row = db.execute(
                """SELECT u.id,r.code FROM users u JOIN roles r ON r.id=u.role_id
                WHERE u.username=?""",
                (username,),
            ).fetchone()
            if row is not None and row["code"] != expected:
                users.update_user(db, admin[0], row["id"], {"role": expected})
                print(f"Restored demo role: {username} -> {expected}", flush=True)


def private_credentials():
    return {
        name: "sntl_" + secrets.token_urlsafe(24)
        for name in ["demo-admin", *(entry[0] for entry in ACCOUNTS)]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True, help="New, unused demo directory")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--codespaces", action="store_true", help="Private Codespaces demo")
    parser.add_argument("--resume", action="store_true", help="Reopen an existing isolated demo")
    parser.add_argument("--clean", action="store_true", help="Start without synthetic call history")
    parser.add_argument("--protected", action="store_true", help="Private local review mode")
    args = parser.parse_args()
    if args.protected:
        if args.codespaces or (not args.resume and not sys.stdout.isatty()):
            parser.error("Protected setup requires a private local terminal.")
        args.clean = not args.resume
        os.environ["MCP_SENTINEL_AUTO_CONTAIN"] = "1"
        os.environ["MCP_SENTINEL_DIRECT_REVIEW"] = "1"
    marker_format = "sentinel-protected-v1" if args.protected else "sentinel-demo-v1"
    if args.clean and args.resume:
        parser.error("Clean mode requires a new directory; resume preserves existing history")
    if not 1024 <= args.port <= 65535:
        parser.error("Use an unprivileged TCP port")
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        parser.error("Build frontend first: npm --prefix frontend install, then run build")
    origin = codespace_origin(args.port) if args.codespaces else f"http://127.0.0.1:{args.port}"
    if args.resume:
        directory = args.directory.resolve(strict=True)
        marker = directory / ".sentinel-demo.json"
        if not marker.is_file() or json.loads(marker.read_text(encoding="utf-8")) != {
            "format": marker_format
        }:
            parser.error("Resume requires a previously initialized isolated demo directory")
        path = (directory / "sentinel-demo.sqlite3").resolve(strict=True)
        profiles = (directory / "profiles.json").resolve(strict=True)
        if path.parent != directory or profiles.parent != directory:
            parser.error("Invalid demo path")
        verify_engine(OpaEngine(), trusted_source())
        if args.protected:
            check_profiles(profiles, ROOT)
            initialize(path)
            restart_private_lab(path)
        else:
            repair_demo_roles(path)
        print("Resuming existing demo; use the password from its initial setup.", flush=True)
    else:
        passwords = private_credentials() if args.protected else None
        if passwords:
            password = passwords["demo-admin"]
        else:
            password = os.environ.get("MCP_SENTINEL_DEMO_PASSWORD") or secrets.token_urlsafe(18)
        if not 12 <= len(password) <= 128:
            parser.error("Demo password must contain 12 to 128 characters")
        path, profiles, credential, names = asyncio.run(
            prepare(args.directory, password, clean=args.clean, passwords=passwords)
        )
        app = create_app(path, origin, profiles, demo_mode=True, codespace_demo=args.codespaces)
        if not args.clean:
            exercise_gateway(app, origin, credential, names)
        if passwords:
            print("Private demo credentials (shown once). Store separately and clear the terminal.")
            for name, secret in passwords.items():
                print(name, secret, flush=True)
        else:
            print("Demo password:", password, flush=True)
        # Mark initialization complete; standard mode also runs gateway smoke calls.
        (path.parent / ".sentinel-demo.json").write_text(
            json.dumps({"format": marker_format}), encoding="utf-8"
        )
    if args.clean:
        tool_root = path.parent / "independent"
        shutil.copytree(
            ROOT / "mcp_servers" / "independent",
            tool_root,
            ignore=shutil.ignore_patterns("data", "__pycache__", "*.pyc"),
        )
        asyncio.run(setup_independent(path, profiles, tool_root))
    elif args.codespaces:
        asyncio.run(setup_independent(path, profiles, ROOT / "mcp_servers" / "independent"))
    print("Isolated demo: check the database for actual and fixture history.", flush=True)
    if args.clean:
        print("Clean mode: no seeded call history or startup tool calls.", flush=True)
    if args.protected:
        print("Protected mode: containment ON, direct MCP human review ON.", flush=True)
    print("URL:", origin + "/ui/", flush=True)
    print("Database:", path, flush=True)
    print("Users:", "demo-admin, " + ", ".join(row[0] for row in ACCOUNTS), flush=True)
    # Use a fresh app/pool for the actual Uvicorn event loop.
    live_app = create_app(path, origin, profiles, demo_mode=True, codespace_demo=args.codespaces)
    uvicorn.run(live_app, host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
