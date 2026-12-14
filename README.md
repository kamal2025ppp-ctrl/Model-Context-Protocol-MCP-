# MCP Sentinel — Backend

Local graduation-project prototype: zero-trust gateway for MCP tools.

**Current milestone: infrastructure only.** No business endpoints, authentication, gateway, database domain tables, dashboard, independent MCP client or tool server are implemented. Do not use this scaffold as a security product.

- Python 3.12, FastAPI, Uvicorn, SQLite (stdlib), MCP SDK v1, OPA/Rego v1, JSON Schema Draft 2020-12.
- Target protocol revision: 2025-11-25; a smoke test checks SDK support.
- pytest, Ruff, Locust; GitHub Actions on Windows and Linux.
- Local development: see [docs/development.md](docs/development.md).
- Scope and next steps: [docs/scope.md](docs/scope.md).
- Security handling: [SECURITY.md](SECURITY.md).

Dependency ranges deliberately stay within compatible major release lines. Resolve and record exact versions after the first successful CI run, before implementation proceeds. No credentials or database files are committed.
