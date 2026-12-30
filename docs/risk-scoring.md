# Risk scoring

With [threat response](threat-response.md) enabled, reaching the configured score adds independent human review to otherwise permitted calls. Without that control the score is advisory.

Open Risk assessment in the signed-in sidebar. The four counters cover the selected
time window, agent, server and exact public tool name. Select a level to filter
the rows and select it again to clear it. Expand a call for its points and version.
An ALLOW decision is authorization, not evidence of successful execution.

Only new authenticated tool admissions recorded by preflight have scores.
Chat messages, proposals, discovery and authentication failures are outside this
scope. No model receives risk data. The scorer runs in the admission transaction
and cannot authorize, dispatch, approve or override policy. A failed database write
rolls back admission. Retention deletes scores with their calls. No backfill runs.

| Factor | Default maximum | Signal |
| --- | ---: | --- |
| Tool | 20 | Full for unknown or classified tool, half for other writes |
| Action | 15 | Write or unavailable action |
| Resource | 15 | Classified or unresolved resource |
| History | 15 | Prior agent denials from 24 hours to 5 minutes ago, full at five |
| Recent denials | 10 | Prior agent denials within five minutes, full at four |
| Integrity | 10 | Unresolved action or definition, schema or binding failure |
| Frequency | 10 | Prior calls within one minute beyond four, full at fourteen |
| Identity | 5 | Agent credential or delegated session expires within five minutes |

Each contribution rounds to the nearest integer, halves up. Defaults are low
0–25, medium 26–50, high 51–75 and critical 76–100. Both upper bands create HIGH
security alerts using distinct RISK_HIGH and RISK_CRITICAL codes. These operational
heuristics are not calibrated probabilities. Classification lists start empty.

System administrators see calls read-only. Auditors and security administrators
also see the original weights and thresholds. Operators see only agents they
owned at admission and still own. Approvers see only eligible pending requests,
excluding their own. Bearer credentials grant no dashboard access.

Only security administrators with policy.activate can change settings. Use
registered numeric tool IDs and exact resource IDs (global across tools, case
sensitive). Resources are stored as fingerprints, which do not protect easily
guessed values against enumeration. Do not enter credentials or private text.
Each save creates a new version. The existing session, origin and CSRF checks
apply. Reopen the panel after a concurrent edit. Historical scores stay unchanged.
RISK_SCORED and RISK_PROFILE_UPDATED record the version in the audit trail.

Apply migration 012 using normal database initialization before serving requests.
Keep the existing database and a backup. No new service or environment flag is needed.
