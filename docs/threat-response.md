# Threat response and human review

## Enable the controls

The Windows `-Protected` launcher enables both controls below for a separate local lab. For a custom server set the desired flags before startup. Each defaults to off. The Threat response panel shows the running state and the current rule version. Turning off automatic containment leaves existing holds in place.

| Flag | Effect |
| --- | --- |
| `MCP_SENTINEL_AUTO_CONTAIN=1` | Adds risk review and isolates agents after repeated authenticated policy or unavailable-tool denials. |
| `MCP_SENTINEL_DIRECT_REVIEW=1` | Every otherwise allowed bearer tool operation requires independent human review. Dashboard requests still use policy and risk controls. |

The gateway authenticates the agent, rechecks tool definitions and parameters, and evaluates OPA before applying any added review requirement. A denial stays denied. A model proposal never constitutes approval. A reviewed request must still match the original agent, tool, arguments, resource, active policy, tool version and session binding. The original approval is consumed only once. A lower risk score during review does not make a supplied approval ID sufficient to authorize a different request.

## Controls and roles

Open **Threat response** in the sidebar. The security administrator can edit versioned rules. Concurrent edits fail with a conflict. Changes affect subsequent admissions and leave existing holds intact. The auditor and system administrator can inspect the settings. Operators, agents and approvers have no access to this panel.

| Setting | Default | Range |
| --- | ---: | ---: |
| Denial threshold | 5 | 2–50 |
| Sliding window in seconds | 60 | 10–3600 |
| Hold in minutes | 0 | 0–1440 |
| Risk score requiring review | 76 | 1–100 |

Only POLICY_DENY and TOOL_NOT_AVAILABLE count for the same agent. Recent history within the window can count when enabling or changing a rule. Failed logins and outages are excluded. Mistakes can cause legitimate lockouts. The triggering call remains denied. In one write transaction Sentinel records the hold, rotates the credential, invalidates pending and approved requests, and records a linked HIGH alert and audit event. In-memory MCP sessions for that agent are discarded on commit. The effective active state combines the administrative switch and the hold.

Zero minutes holds an agent until manual release. For a positive duration, a new session becomes possible at expiry if the agent and owner are still enabled. Manual release requires the security administrator to acknowledge and close the specific alert under Security alerts. A different system administrator then refreshes Threat response, checks the call identifier, and confirms release. Re-enabling an agent directly cannot clear a live hold. Release never restores prior credentials or approvals. Issue a new token only if a direct client needs one. A new incident gets its own identity. Older incidents remain in the audit and alerts under the normal retention policy.

## Scope

This is a local single-worker research demo. Use a trusted Windows account and synthetic data. Model filtering is bounded and may miss unrecognized secrets. The gateway cannot sandbox processes with filesystem access to its database, invalidate information already disclosed, or undo a completed operation. The built-in demo has no separate host-level isolation or encrypted backup vault. Keep the machine, trusted launchers, data, and audit checkpoints protected. Use an independent reviewer with a separate account and protect the initial terminal containing the generated credentials.
