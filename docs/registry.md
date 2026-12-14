# MCP client and server registry

The administrative routes require a valid browser session, fixed RBAC grants, and exact origin/CSRF for writes. The local MCP endpoint is documented in gateway.md.

## Agents
GET/POST /api/v1/agents; GET/PATCH /api/v1/agents/{id}; PATCH /api/v1/agents/{id}/status; POST /api/v1/agents/{id}/credentials; POST /api/v1/agents/{id}/credentials/revoke; GET /api/v1/agents/{id}/activity.

Create an agent linked to an active owner; creation issues no usable credential. Issue a 32-byte opaque credential (returned once), with at most 24-hour expiry. Only SHA-256 is persisted. Issuance rotates the previous credential. Revocation, agent disable, ownership change and owner disable invalidate the previous token; reactivation does not restore it. The MCP gateway authenticates each operation with require_agent using Authorization: Bearer, and enforce policies separately. A valid token is not permission to invoke a tool. Activity lists existing redacted call metadata only; no fake records.

## Servers
GET/POST /api/v1/servers; GET/PATCH /api/v1/servers/{id}; GET /api/v1/servers/{id}/status; POST /api/v1/servers/{id}/connect, /disconnect, /test.

Server registration selects an offline operator-approved profile. System administrators manage the registry and connections; security administrators have read-only access. See configs/README.md. No arbitrary commands, arguments or remote addresses are accepted. The official MCP SDK starts a private stdio child, negotiates the required 2025-11-25 revision and checks advertised tool capability. The discovery module now lists tools for security review; no tools are invoked. Ping verifies connectivity, updates last_seen_at, and disconnects on failure. Status reports the in-memory connection lifecycle, not a continuous proof of liveness. Connection and ping timeouts are 10 seconds, with a maximum of four concurrent connected children. Operations are serialized by an asyncio lock. The backend closes children on shutdown; no automatic restart. Only approved trusted local scripts are supported. This is not process isolation or a production sandbox.

Start the backend with the same commands as docs/authentication.md; use a single worker. On Windows a Proactor event loop is required for subprocesses (default for standalone Python). Tests start a synthetic private MCP fixture, not a product tool server. Tool discovery and version review are documented in discovery.md. The local MCP ingress is now enabled, but no actual tool dispatch or OPA policies are enabled.
