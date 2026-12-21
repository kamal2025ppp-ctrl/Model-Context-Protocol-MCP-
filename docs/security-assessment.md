# Phase 7 — defensive security regression assessment

Scope: the isolated MCP Sentinel demo, application API, session-bound MCP transport,
model-planning entry and database audit chain. Use only synthetic identities,
credentials, tools, records and temporary databases. No public endpoint, external
account, real customer data or paid model is needed.

The assessment complements [full-system evaluation](full-system-evaluation.md), which
runs the actual gateway, OPA, independent tool server and MCP SDK. It does not replace
that integration evidence. The independent role matrix is informed by
[OWASP API Security Top 10 (2023)](https://owasp.org/API-Security/editions/2023/en/0x11-t10/);
it is not a claim of OWASP certification.

## Reproduce

```bash
python -m pytest -q tests/security/test_security_assessment.py
```

The six tests run as part of the existing Backend CI on Ubuntu and Windows. They use
the actual FastAPI routes, temporary SQLite database, auth and gateway session
registry. Model responses are simulated only at the planner boundary: no inference
server is contacted and no model tool is dispatched. The test evidence is included
in each workflow's existing JUnit artifact (`sentinel-evaluation-<os>`).

## Acceptance matrix

| Scenario | Expected result | Regression test |
| --- | --- | --- |
| Unauthorized endpoint access | 16 routes across five roles and anonymous access; reject missing grants, including a stray database grant | role endpoint matrix |
| Session/agent isolation | Reject another owner's agent, a different agent, a different browser session or CSRF token; logging out does not invalidate other contexts | browser sessions |
| Credential rotation | Old bearer rejected; fresh bearer cannot reuse old MCP session; fresh session works | bearer rotation |
| Conflicting security headers | Reject duplicated Origin, Authorization, CSRF, MCP session or protocol version; initialize, ping, delete and plan paths covered | ambiguous security headers |
| Revocation during model inference | Revalidate session before releasing response; no tool dispatched and audit chain remains valid | revocation |
| DLP, human approvals and audit | Sensitive prompts rejected before planner; cooldown shared by owner, isolated from another owner; original session alone sees its approval status; no self-approval or raw secret in audit/events | approval session and cooldown |

## Finding and correction

**Ambiguous singleton request headers.** During the pre-fix local regression run,
authenticated requests containing two conflicting security header values were accepted
when the first value was valid. The chat planning route likewise proceeded with an
ambiguous MCP session header. This is a request interpretation hardening issue, not
evidence of unauthenticated access or secret extraction. The gateway now rejects
duplicate singleton security headers before their values are used; no valid
single-header client changes are required. The regression verifies rejection on
both bearer and dashboard paths and ensures a rejected close request does not close
a valid session.

## Residual limitations and next release gate

- DLP is bounded by its implemented patterns and account checks; arbitrary unknown
  passwords, encoded variants and sensitive business context are not guaranteed to
  be recognized. Do not enter real secrets in the demo.
- The audit chain verifies internal consistency, not an externally anchored,
  independently immutable record. A fully privileged storage operator is outside
  this assurance model.
- The application uses single-process session, rate and concurrency registries.
  Distributed deployment and external reverse proxies need separate validation.
- This assessment is not a production penetration test. Live Qwen3, provider APIs,
  browser proxy behavior and real deployment resource usage require independent
  opt-in trials. Approval replay, OPA unavailability and real tool execution remain
  covered by the separate full-system integration suite.
- Require successful Backend CI, OPA tests, frontend checks and dependency audit
  before accepting the branch. Archive the workflow's actual evidence rather than
  treating this document's acceptance matrix as an executed result.
