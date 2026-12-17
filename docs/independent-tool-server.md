# Independent MCP Tool Server: local integration

Reviewed source revision: 52411597d0a28f28f578d72ca545174bd769138c
in the private MCP-Tool-Server repository, branch feature/tool-server-foundation.
Use a reviewed checkout of this commit on the SAME machine as Sentinel.
Both private repositories require authorized access. Do not embed personal access tokens
in scripts, logs or repository files. No automatic cross-repository checkout in CI.

## Existing Codespace (run from the Sentinel repository)

```bash
git pull --ff-only origin ui/graphite-phase-1-refinement
git clone --branch feature/tool-server-foundation https://github.com/kamal2025ppp-ctrl/MCP-Tool-Server.git ../MCP-Tool-Server
git -C ../MCP-Tool-Server checkout --detach 52411597d0a28f28f578d72ca545174bd769138c
python3 -m venv ../MCP-Tool-Server/.venv
../MCP-Tool-Server/.venv/bin/python -m pip install -r ../MCP-Tool-Server/requirements-dev.txt
(cd ../MCP-Tool-Server && .venv/bin/python -m pytest -q)
export MCP_SENTINEL_OPA_EXECUTABLE="$PWD/.tools/opa"
MCP_SENTINEL_TOOL_SERVER_ROOT="$PWD/../MCP-Tool-Server" .venv/bin/python -m pytest -q tests/authentication/test_independent_server.py
.venv/bin/python -m app.config.independent_profile --directory data/demo-codespaces --tool-root ../MCP-Tool-Server --python ../MCP-Tool-Server/.venv/bin/python
bash .devcontainer/restart.sh
```

If the sibling already exists, inspect it first instead of cloning over it.
Use an initialized isolated demo; the setup command preserves existing profile entries
and refuses to overwrite a conflicting independent_tools entry. It writes no database,
policy or account records. It does not start or authorize the tool server.
Only an operator with local access should run the command. Do not execute unreviewed code.

## In the dashboard

1. Sign in as demo-admin, MCP servers, New server. Name: Independent Tool Server.
   Profile key: independent_tools. Register once, then Connect and Test connection.
2. Sign in as demo-security. Open Discovery and discover the connected independent server.
   Verify the seven new definitions. They must remain pending until individually reviewed.
3. Review the actual hashes and input/output schemas. Bind record_id to read_record
   (read), create_record, update_record and delete_record (write). Bind workspace_id
   to search_records, get_statistics and generate_report (read).
4. Use a dedicated test agent and narrowly scoped policy rules. Preserve existing
   rules when creating a new policy version; do not activate an empty replacement.
   Do not grant workspace search to agents limited to individual records.
   No live policy activation or approval is performed by the setup helper.

The opt-in cross-repository test copies source into a temporary directory, creates
fresh databases, uses the real gateway, OPA and stdio, approves definitions only
in the test environment, and checks read/report results, denied deletion and auditing.
Normal CI skips this test without a local checkout; green normal CI is not proof
of cross-repository integration. The next milestone will test human approval and
additional end-to-end threat scenarios.
