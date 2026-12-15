# Live dashboard

Vue 3, Vue Router, Chart.js, Vite and Lucide. The built dashboard is served by FastAPI at /ui/ using hash routes, same-origin HttpOnly administrative sessions, CSRF cookie/header and backend permissions. No local mock data; reads and writes use /api/v1. Preferences (theme/language) alone persist in browser storage. The UI renders tool content as escaped text, not HTML. Data tables use backend pagination and supported filters. Some technical codes remain English for fidelity to the API.

## Local test environment

Prerequisites: Python 3.12 and OPA 1.23.0 on PATH (or MCP_SENTINEL_OPA_EXECUTABLE). Node.js 22 is needed only if the frontend has not been built or you use -Rebuild. The sentinel-live-demo CI artifact contains source and prebuilt frontend but no database, secrets, Node dependencies or external binaries. From the repository root on Windows:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start-demo.ps1
```

Or build with npm --prefix frontend install and npm --prefix frontend run build; install requirements.txt, then run python -m app.demo --directory data/demo-new --port 8000. The directory must not exist. The launcher generates a password (or accepts MCP_SENTINEL_DEMO_PASSWORD), prints it locally, creates the isolated database and profiles, and serves http://127.0.0.1:8000/ui/. Accounts: demo-admin, demo-security, demo-approver, demo-auditor, demo-operator. The shared demo password is not intended for production. No accounts are seeded in ordinary production initialization. Do not publish the demo over a network.

The database contains five demo accounts, four agents, two server registrations, five actually discovered tools with different review states, three policy versions, 240 explicitly synthetic historical calls with related alerts, approvals and audit records, plus real gateway calls (ALLOW, DENY, REQUIRE_APPROVAL) through OPA and the local MCP SDK tool server. A real SQLite backup is created. Historical fixtures are not actual performance measurements; the dashboard prominently identifies demo mode. Current pending approvals expire after five minutes by design. All UI operations modify the isolated SQLite database via real API endpoints. No simulated success or role switch bypass: sign in separately with each account.

For ordinary usage build frontend/dist and start app.main:app as documented, then open /ui/. There is no public hosting configured. The server deliberately only accepts exact local origins. The demo launcher creates a new database by default. Reopen a previously created demo without resetting records using powershell -ExecutionPolicy Bypass -File .\\scripts\\start-demo.ps1 -Resume -Directory data/demo-<your-folder>. Use the original password. The launcher accepts --resume directly as well. The test tool server has temporary in-memory data, not production records.

Limitations: this implementation covers the core API-backed routes and operations, not a pixel-perfect recreation of every mockup state. Technical fields and error codes remain visible. Review UI and browser tests before final acceptance; no external deployment is included.

## Run without downloading

See [GitHub Codespaces instructions](codespaces.md) for the explicit private demo-only mode. Ordinary application startup remains restricted to loopback origins.
