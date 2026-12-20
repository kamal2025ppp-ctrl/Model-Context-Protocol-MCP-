# Human-in-the-loop approvals (stage 11)

A valid tool call with OPA decision REQUIRE_APPROVAL creates an approval linked to its original tool_calls row in the same database transaction. The response includes sentinelApprovalId in result._meta. It remains NOT_SENT. The maximum TTL is 300 seconds from creation, not from approval. Up to 16 pending/approved unexpired requests per agent. No raw argument payload or credentials are persisted; the review view includes the validated resource identifier, argument count, argument digest, tool/definition/policy IDs and agent identity. Identifiers must not contain secrets. This deliberately reveals the resource identifier to authorized reviewers only.

The APPROVER role lists and reviews requests. SECURITY_ADMIN has read-only access to approval status. All review writes require session, CSRF and exact origin. Review requires a nonblank note; only PENDING can be approved or rejected, only APPROVED can be revoked. Expired records are displayed as EXPIRED immediately, and persisted expiry is updated during subsequent creation; maintenance is a later stage. All decisions are audited. No automatic approval, no ability to change arguments or override policy. Policy activation/deactivation, definition supersession, agent credential rotation/revocation or disable, ownership changes, owner disable and server disable invalidate outstanding approvals.

Routes: GET /api/v1/approvals (status, agent_id, offset, limit); GET /stats and /{id} under that prefix; POST /{id}/approve, /reject, /revoke with {"note":"review reason"}. A retry sends the same tool and identical canonical arguments plus params._meta.sentinelApprovalId. All current preflight checks and OPA evaluation run again. Only a current REQUIRE_APPROVAL result can use the approval. The original agent, tool, definition ID, policy ID, arguments hash, resource hash and action must match. The approval changes from APPROVED to CONSUMED atomically with the new ALLOW call record, so concurrent retries cannot both consume it. A denied policy remains denied even with an approval ID. An invalid, rejected, expired, consumed or mismatched approval denies the retry. New approval requests can be created by a fresh call without an ID, subject to limits.

Stage 12 consumes the approval in the same durable transaction as dispatch admission. No automatic retry of ambiguous writes; see execution.md. No auto-dispatch from the administrator API. No database schema change. The UI is deferred.

## Reviewer workspace
APPROVER has a dedicated overview, existing approval queue, personal decision history, pending-request notifications, and account page. GET /api/v1/approvals/my-decisions requires approvals.review and derives the actor from the authenticated session; only that actor's successful approval/rejection/revocation audit events are returned with bounded pagination and minimal fields. No general audit permission or new role grants. Notifications are the live pending queue, refreshed every 15 seconds while visible, not durable read/unread or push notifications. Overview counts describe all requests accessible to the approver, while personal history is scoped to the signed-in reviewer.

## Dashboard review and resumption

Keep the requester's dashboard tab open. In a fresh tab, sign in as a different
approver and review the matching request ID. Resume in the original chat after
approval. The gateway evaluates policy again and consumes the grant once.
The reviewer cannot approve requests owned by their own account.

Migration 010 invalidates outstanding grants and pending requests created before
the credential source was recorded. Submit new requests after upgrading. Existing
history remains. Dashboard requests require the original live owner session and
agents.manage. They do not require an independent agent API token. Bearer requests
still require an active agent credential. Switching between these two paths,
using a different login, revocation, or expiry prevents resumption.
