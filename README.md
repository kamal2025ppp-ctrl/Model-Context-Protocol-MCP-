# MCP Sentinel — Backend

Local graduation-project prototype: zero-trust gateway for MCP tools.

**Milestone: database, administrative authentication, fixed RBAC and MCP registry.** No MCP gateway, dashboard, independent MCP client or tool server has been implemented yet. Do not use this prototype as a production security product.

- Python 3.12, FastAPI, Uvicorn, SQLite (stdlib), MCP SDK v1, OPA/Rego v1, JSON Schema Draft 2020-12.
- Target protocol revision: 2025-11-25.
- pytest, Ruff, Locust; GitHub Actions on Windows and Linux.
- Local development: [docs/development.md](docs/development.md).
- Database: [docs/database.md](docs/database.md).
- Authentication: [docs/authentication.md](docs/authentication.md).
- User management and RBAC: [docs/users.md](docs/users.md).
- MCP registry: [docs/registry.md](docs/registry.md).
- Scope: [docs/scope.md](docs/scope.md).
- Security: [SECURITY.md](SECURITY.md).

No default credentials or live database files are committed. The server is loopback-only and single-worker during this milestone.
