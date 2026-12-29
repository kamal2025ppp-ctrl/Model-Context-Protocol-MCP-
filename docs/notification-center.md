# Notification center

The signed-in header bell refreshes every 15 seconds in visible tabs, on return
to the tab, when opened and on manual refresh. It queries existing records from
the last 30 days. No browser push registration, AI provider or mail service is
required. This is an in-app view, not an independent uptime monitor.

- System administrators see recorded failed server operations, integrity failures
  and security control failures.
- Security administrators see security events including high and critical risk.
- Auditors see audit integrity failures recorded by the existing verifier.
- Approvers see pending, unexpired, reviewable requests excluding their own.
  An item disappears when the request is no longer eligible.
- Operators see their own server operation results and status updates for
  non-dashboard approvals of agents they owned at admission and still own.
  Requests without a recorded ownership snapshot are excluded. Approval status
  is displayed inline without access to reviewer controls or private notes.

Opening a detail marks the notification read. This never acknowledges a security
event, approves a request or runs an operation. Read state is keyed by account,
role and notification. Older receipts are pruned on subsequent receipt writes.
The server rechecks grants and record visibility for each read-state change.
Migration 013 runs on normal startup. Rebuild the frontend before restarting.
