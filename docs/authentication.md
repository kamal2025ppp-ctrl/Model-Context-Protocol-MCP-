# Authentication milestone

This describes authentication in the local single-worker MCP Sentinel development service, not a production deployment.

## Run locally (Windows)
From the repository root, after installing dependencies:

```powershell
.\.venv\Scripts\python.exe -m app.authentication.bootstrap data/sentinel.sqlite3 --username admin --display-name "System Administrator"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers
```

The bootstrap prompts twice, never accepts a password on the command line, and refuses to create an account once the users table is nonempty. No default account or password. Set the database path with the environment variable MCP_SENTINEL_DB_PATH when needed. The bootstrap argument must point to that same database.

Open http://127.0.0.1:8000/docs or use an HTTP client. JSON login fields are username and password. Browser POST/DELETE requests require the exact Origin http://127.0.0.1:8000 (or explicitly configured MCP_SENTINEL_ORIGIN). Retain both cookies, send the sentinel_csrf value in the X-CSRF-Token header for authenticated writes. Swagger may require an external client or browser developer tools for the CSRF header; the dashboard will automate this. No cross-origin CORS is enabled.

Routes under /api/v1/auth: POST login, POST logout, GET me, POST change-password, GET sessions (own sessions, offset/limit), DELETE sessions/{id}. System administrators with sessions.revoke can revoke another user's session by known ID; full account/session administration listing belongs to the next milestone.

Passwords: scrypt N=32768, r=8, p=3, random 16-byte salt and 32-byte digest; minimum 12 characters. Tokens: independent random 32-byte session/CSRF tokens with SHA-256 digests only in SQLite. SameSite=Strict, HttpOnly session cookie, readable CSRF cookie bound to the server-side session. Cookies are Secure under a configured HTTPS origin; deliberately not Secure for loopback HTTP development. Never expose this HTTP configuration to another device. Use a trusted TLS deployment before any remote access. Expiration is absolute (at most 30 minutes), not sliding. Password changes revoke all sessions. Disabled accounts are checked on every request. Login audit records include no raw credentials or request body. Login rate limit: 10 attempts per IP, 10 per normalized account name, and 60 globally per 60 seconds, in memory, resets on restart; do not use forwarded client IP headers. Throttled requests are rejected before password work and not individually written to the database to avoid log amplification. This is not distributed brute-force protection.

The service checks session and CSRF again inside write transactions. The fixed role grants are seeded from the previous database milestone. User and role management, credential revocation for agents, generalized permission dependencies, security-event review, persistent/distributed throttling, TLS deployment, audit retention and OS permissions remain later work. Existing SQLite domain schema is unchanged.

## Independent dashboard tabs (phase 1)

The dashboard uses a random 32-character hexadecimal context selector in
sessionStorage and sends it as X-Sentinel-Context on every dashboard request,
including embedded agent chat. This is a cookie selector, not an authentication
token. Each selector has its own HttpOnly session cookie and readable CSRF cookie,
with the original SameSite, HTTPS Secure flag, 30-minute maximum expiry and
server-side token hashing. The API rejects malformed or duplicate selectors;
explicit contexts never fall back to the legacy unscoped cookie. Existing HTTP
clients without this header keep the legacy API. Login replaces only the previous
session in that context. Logout revokes only that session; password changes and
administrative identity/role changes retain existing all-session revocation.

Open a fresh tab and sign in independently as admin or reviewer. A browser with
Web Locks (modern Chromium/Edge/Firefox) also prevents a live duplicated tab
from reusing a copied selector. Without Web Locks, the UI uses a fresh selector
on each page load, requiring another sign-in. Use independent browser profiles
for isolation from other people or untrusted same-origin scripts: tab contexts
are not a security boundary against XSS or a person with access to the browser.
The approval state machine and provider integration are unchanged by this phase.

## Human approval status synchronization (phase 2)

Embedded dashboard chat polls pending or approved requests every three seconds
while visible and idle. The status-only POST chat/{agent_id}/approval-status
accepts at most 16 approval UUIDs. It requires the original live dashboard
session, owned active agent, initialized MCP session, exact origin and CSRF.
Unrelated or unknown IDs are omitted. It returns only effective status, never
review notes, user information, arguments, results or credentials. It does not
invoke the model or execute tools, refresh expiry, consume or grant approvals.

The reviewer queue updates every five seconds while visible. Returning to a
review tab also refreshes its queue or approval detail. The requester sees the
decision without refreshing or signing out. Resume is offered only after an
approved status and remains an explicit user action. The existing gateway
revalidates the policy, identity, original request and single-use approval at
dispatch; a displayed status is not an execution authorization. On a status
lookup failure the embedded chat hides Resume until it can verify again.
A consumed approval is not proof of successful tool execution.

This synchronization covers the embedded demo chat. The standalone bearer-
authenticated demo chat retains its explicit manual retry flow. Chat history and
retry arguments remain in page memory; approval records remain in the database.
A reload, agent switch, logout or session expiry does not transfer a request to
a new identity.
