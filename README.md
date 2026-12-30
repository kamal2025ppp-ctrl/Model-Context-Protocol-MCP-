# MCP Sentinel — Integrated research prototype

[دليل التشغيل المحلي على Windows](docs/windows-ar.md)

[Protected launch and threat response](docs/threat-response.md) · [Local Ollama](docs/local-ollama.md)

For a private Windows x64 lab, extract the **sentinel-live-demo** artifact and run the following from its root with Python 3.12 and local Ollama installed.

```powershell
.\scripts\start-demo.ps1 -Protected -Ollama -CheckModel
```

Keep the five generated credentials private. Use `-Protected -Resume -Ollama` on subsequent launches. The first launch uses a new isolated directory. Use only synthetic data.

Local graduation-project prototype: zero-trust gateway for MCP tools.

**Milestone: database, administrative authentication, fixed RBAC, MCP registry, tool discovery, gateway preflight, OPA policy decisions, human approvals, inspected tool execution, security observability, analytics APIs, maintenance and backend validation.** The real Vue dashboard, independent official SDK client and bundled independent stdio tool server are implemented and covered by loopback integration tests. Do not use this prototype as a production security product.

- Python 3.12, FastAPI, Uvicorn, SQLite (stdlib), MCP SDK v1, OPA/Rego v1, JSON Schema Draft 2020-12.
- Target protocol revision: 2025-11-25.
- pytest, Ruff, Locust; GitHub Actions on Windows and Linux.
- Local development: [docs/development.md](docs/development.md).
- Database: [docs/database.md](docs/database.md).
- Authentication: [docs/authentication.md](docs/authentication.md).
- User management and RBAC: [docs/users.md](docs/users.md).
- MCP registry: [docs/registry.md](docs/registry.md).
- Tool discovery: [docs/discovery.md](docs/discovery.md).
- Gateway ingress: [docs/gateway.md](docs/gateway.md).
- Policies: [docs/policies.md](docs/policies.md).
- Approvals: [docs/approvals.md](docs/approvals.md).
- Execution: [docs/execution.md](docs/execution.md).
- Security observability: [docs/observability.md](docs/observability.md).
- Dashboard and reports: [docs/analytics.md](docs/analytics.md).
- Settings and maintenance: [docs/maintenance.md](docs/maintenance.md).
- Backend validation: [docs/backend-validation.md](docs/backend-validation.md).
- Scope: [docs/scope.md](docs/scope.md).
- Security: [SECURITY.md](SECURITY.md).

No default credentials or live database files are committed. The server is loopback-only and single-worker during this milestone.

Release candidate readiness and remaining boundaries: [docs/release-readiness.md](docs/release-readiness.md).

## Live Vue dashboard and isolated demo

See [docs/frontend.md](docs/frontend.md) for the real API-connected dashboard, isolated test database, demo accounts and local startup instructions.

## Run in the browser (GitHub Codespaces)

[Open MCP Sentinel in Codespaces](https://codespaces.new/kamal2025ppp-ctrl/Model-Context-Protocol-MCP-)

See [the private Codespaces demo instructions](docs/codespaces.md). The real FastAPI server, Vue dashboard, OPA, local MCP tools and isolated SQLite database start automatically. Keep the forwarded port private.

## Evaluation and demonstration

- [Full-system security evaluation](docs/full-system-evaluation.md)
- [Measured CI results and implementation traceability](docs/evaluation-results.md)
- [Performance methodology](docs/performance-evaluation.md)
- [MCP Client](docs/mcp-client.md)
- [Independent tool server](docs/independent-tool-server.md)
- [Demonstration and handover checklist](docs/demonstration.md)

## AI agent (local laboratory)

See [docs/ai-agent.md](docs/ai-agent.md) for the provider-independent CLI, approval workflow and offline/real API test boundaries.
