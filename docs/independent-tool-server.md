# Independent MCP Tool Server — bundled local integration

The reviewed source revision 52411597d0a28f28f578d72ca545174bd769138c from
MCP-Tool-Server is included under mcp_servers/independent. The trusted entry
point supports Sentinel's Python -I subprocess mode. Both components run
in one Codespace using the existing virtual environment, with separate SQLite
databases. No extra private clone or personal access token is needed.

## Existing Codespace

```bash
git switch ui/graphite-phase-1-refinement
git pull --ff-only origin ui/graphite-phase-1-refinement
bash .devcontainer/restart.sh
```

On first startup of the explicit Codespaces demo (including an existing demo
resumed after this update), the launcher adds the local profile, registers the
server and discovers the actual seven tools. It does not approve definitions,
grant permissions, activate policies, reset existing records, or enable a
disabled server. The normal demo startup connects enabled registered servers.
A conflicting existing profile requires manual review rather than overwrite.
Existing demo credentials and the gateway database are retained.

## Verify

Log in as demo-admin, open MCP Servers and look for Independent Tool Server.
Log in as demo-security and filter tools by that server. The initial seven
definitions are PENDING; inspect and approve them before granting access.

Read binding: record_id for read_record, workspace_id for search_records,
get_statistics and generate_report. Write binding: record_id for create_record,
update_record and delete_record. Workspace search requires workspace-wide
read authorization. Use a dedicated agent and retain existing policy rules
when creating a new policy revision. Deny destructive operations by default.

Backend CI runs real OPA plus actual stdio integration using temporary databases
and the bundled source. It checks discovery, read/report, denial, human approval,
single-use retry and audit records. Local verification:

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
export MCP_SENTINEL_OPA_EXECUTABLE="$PWD/.tools/opa"
MCP_SENTINEL_REQUIRE_OPA=1 .venv/bin/python -m pytest -q tests/authentication/test_independent_server.py tests/authentication/test_bundled_demo.py
```

The independent repository remains available for future development; updates
must be synchronized deliberately. Local data under mcp_servers/independent/data/
is ignored by Git. The server is a trusted local process, not an OS sandbox.
