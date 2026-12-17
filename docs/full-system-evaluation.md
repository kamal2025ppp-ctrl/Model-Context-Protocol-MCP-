# Full-system security evaluation

This phase tests the actual bundled independent server, official MCP client,
loopback HTTP gateway, OPA and temporary SQLite databases. It must never be
run against a production or live demo database. The CI integration test uses
isolated source and database copies. It does not grant live permissions.

## Integration acceptance matrix

| Case | Expected outcome |
|---|---|
| Missing or invalid credential | HTTP 401 |
| Agent with no grants | Empty catalog, denied call |
| Invalid argument type | INVALID_SCHEMA, NOT_SENT |
| Unapproved resource | POLICY_DENY, NOT_SENT |
| Authorized read / statistics / report | Structured data released |
| Authorized create and search | Real inserted record returned |
| Unauthorized deletion | POLICY_DENY, record remains intact |
| Protected update | REQUIRE_APPROVAL, unchanged record |
| Modified arguments with a valid approval | APPROVAL_CONTEXT_CHANGED, NOT_SENT |
| Approved original update | Executed, changed record read back |
| Reused approval | DENY |
| Rejected approval | APPROVAL_REJECTED, NOT_SENT |
| Synthetic sensitive response marker | BLOCKED, no structured content |
| Synthetic suspicious response marker | BLOCKED, no structured content |
| Deactivated policy | Empty catalog, POLICY_UNAVAILABLE, NOT_SENT |
| Durable call and audit records | Present |

Existing dedicated tests also cover definition change and suspension,
metadata indicators, response inspection, credential rotation, session
binding, malformed envelopes, size limits, timeouts and dependency checks.
A passing test verifies only its defined scenario, not exhaustive security
or real-world detection accuracy.

## Reproduce locally (Codespaces)

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
export MCP_SENTINEL_OPA_EXECUTABLE="$PWD/.tools/opa"
export MCP_SENTINEL_REQUIRE_OPA=1
mkdir -p data
.venv/bin/python -m pytest -v tests/authentication/test_independent_server.py --junitxml=data/full-system-results.xml
```

For the entire suite, run pytest with no path and an alternative JUnit filename.
The report contains actual pytest outcomes; it is not fabricated evidence.
The matrix passed in the verified Backend CI run documented in evaluation-results.md.
It remains the expected-outcome specification for future runs. Retain the tested revision, test output, OS and dependency versions.
Performance evaluation on the target Windows workstation remains separate.

## Manual demonstration

Start the existing dashboard, then run python -m mcp_client from the same
checkout. Follow docs/mcp-client.md to use an authorized agent credential and
the actual public tool name. Test allowed reads, a denied operation and an
approval request. Review the tool calls, approval and audit pages. Use synthetic
data only; never send credentials or copy them into the report.
