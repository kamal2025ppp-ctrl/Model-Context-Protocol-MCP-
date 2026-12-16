# User management and fixed RBAC

The backend has five fixed roles: SYSTEM_ADMIN, SECURITY_ADMIN, APPROVER, AUDITOR, OPERATOR. The system administrator manages user accounts and sessions and reads role/permission definitions. Role creation/deletion and permission mutation are intentionally not exposed: the approved role matrix is a fixed security boundary. Each future administrative service must use authorized_session (or an equivalent transaction-scoped check). It verifies the current session and permission stored in SQLite, limits grants to the fixed role ceiling, and requires origin and CSRF for writes.

API paths (prefix /api/v1):
- GET /users: search, role, active, sort, offset, limit (max 100).
- POST /users: username, display_name, password, role (created active).
- GET/PATCH /users/{id}: details or changes to username, display_name, role.
- PATCH /users/{id}/status: is_active boolean.
- GET /users/{id}/sessions: pagination.
- POST /users/{id}/sessions/revoke: revoke all sessions.
- GET /roles; GET /permissions; GET /roles/{id}/permissions.
- DELETE /auth/sessions/{id} remains the individual session-revocation route.

Usernames are normalized to lowercase ASCII and must match the existing bootstrap naming rule. Users are disabled, not deleted. Role changes, username changes and status changes revoke sessions in the same transaction as the account change. The final active system administrator cannot be disabled or demoted. Password changes remain self-service via /auth/change-password; administrator password recovery is not introduced here. Account changes are audited without passwords or raw tokens. Agent-owner disable/revocation enforcement will be part of agent authentication in the next milestone, not a claim about current MCP functionality.

Migration 009 extends the fixed roles CHECK constraint while preserving IDs and references. The original 15 domain tables are preserved. User write operations are serialized by SQLite BEGIN IMMEDIATE, and the permission is rechecked inside that transaction. Search is literal substring matching (SQLite lower is ASCII case folding, not full Unicode). Sort order uses a fixed allowlist.

OPERATOR has only servers.read and servers.operate. Connection lifecycle operations accept servers.manage or servers.operate; registration and changes to the registry remain exclusive to servers.manage. The operator overview uses connection counts, not the general security dashboard. Existing isolated demo resumes narrow the legacy demo-operator account through the audited user-update service; other accounts and production databases are not automatically reassigned.

## Account switching and isolated demo roles
The login route shows the active username and role if a session exists and offers explicit sign-out before switching. New login is confirmed against /auth/me before routing; the role and permission list come from the server, never from the typed username. Browser tabs synchronize by an opaque change notification and reload their own session; no credentials are stored in browser storage. In the validated isolated demo launcher, resume restores the documented roles of the four non-bootstrap fixture accounts by audited role updates, revoking sessions for any changed role. This intentionally restores those demo roles on resume, not custom users or production accounts. The bootstrap administrator is not promoted or recreated automatically.
