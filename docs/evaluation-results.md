# Verified integration and evaluation results

## Evidence and scope

Tested source revision: 973743f0ee7c873f3f59ca8e8d77b9d1a0fea21d.
Backend CI push run [50167019989](https://github.com/kamal2025ppp-ctrl/Model-Context-Protocol-MCP-/actions/runs/50167019989), December 17, 2026 UTC (December 18 in Yemen).
Ubuntu job 154704814700; Windows job 154704814794.
The two frontend workflows (push 50167019914 and PR 50167027553) and backend
PR 50167027454 also completed successfully. The OPA CLI and dependency audit
jobs passed. Evidence below is transcribed from the completed push job logs,
not a prediction or a target-device test. The run also publishes the generated
evaluation artifacts. These records apply to the tested revision.

| Platform | pytest result | Duration |
|---|---|---|
| Ubuntu | 204 passed, 1 warning | 106.48 s |
| Windows | 203 passed, 1 skipped, 1 warning | 92.56 s |

The integration test includes all assertions in the full-system acceptance
matrix. Counts refer to the complete backend pytest suite, not the number of
independent threats or the effectiveness of a security detector.

## Independent read_record benchmark

Twenty measured calls per path per concurrency, after warm-up; all successful
calls checked against the expected structured record. Direct SDK stdio versus
SDK HTTP through Sentinel and downstream stdio. Two logical CPUs on each
runner; Ubuntu Python 3.12.16, 7931.7 MiB host RAM; Windows Server 2025 Python
3.12.10, 8186.7 MiB host RAM.

| Platform | Concurrent | Path | Median ms | P95 ms | Max ms | Calls/s | Sampled tree RSS MiB | Host CPU % |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| Ubuntu | 1 | Direct | 3.930 | 4.259 | 6.035 | 136.087 | 216.277 | 53.3 |
| Ubuntu | 1 | Protected | 102.697 | 105.759 | 165.442 | 9.087 | 158.430 | 33.6 |
| Ubuntu | 5 | Direct | 15.132 | 17.982 | 18.179 | 232.612 | 216.297 | 64.7 |
| Ubuntu | 5 | Protected | 196.946 | 343.336 | 350.394 | 14.724 | 157.820 | 48.7 |
| Windows | 1 | Direct | 2.620 | 3.821 | 4.110 | 216.152 | 229.617 | 75.0 |
| Windows | 1 | Protected | 66.496 | 71.273 | 75.325 | 14.645 | 167.219 | 46.0 |
| Windows | 5 | Direct | 9.037 | 10.333 | 10.369 | 413.491 | 229.629 | 50.0 |
| Windows | 5 | Protected | 218.908 | 356.862 | 369.853 | 13.871 | 167.238 | 48.9 |

P95 differences: Ubuntu 101.500 ms (one), 325.354 ms (five);
Windows 67.452 ms (one), 346.529 ms (five).
The previous separate Linux ASGI fixture in the same run measured P95
differences of 35.887 and 192.169 ms. Do not combine those figures with
the independent HTTP benchmark or imply the older 250 ms smoke reference
was met by every protected path. If 250 ms is used as a provisional
end-to-end overhead target, both independent concurrency-five cases exceed it.
The official project acceptance threshold requires confirmation from the
approved report/supervisor.

The short Linux Locust smoke run recorded 296 calls, zero failures,
180 ms P95, 19.9139 calls/s and 187.92 MiB sampled tree RSS. This uses a
different fixture, not the independent benchmark. Host CPU and sampled
tree RSS do not isolate gateway-only resource usage. Direct phases include
an additional tool subprocess. No claim of reduced memory due to mediation
is justified. Twenty samples and shared CI machines do not establish a
production SLA or statistically robust population percentiles.

## Implementation traceability (repository scope)

This is a repository-level mapping to docs/scope.md, not a sign-off against
the complete university report or a substitute for its approved requirements.

| Requirement | Implementation/evidence | Status |
|---|---|---|
| MCP client and version/session negotiation | mcp_client, app/gateway, real HTTP integration | Verified in CI |
| Identity and least privilege | agents, RBAC, OPA rules, denied unprivileged calls | Verified in CI |
| Server registration/discovery and definition integrity | registry/discovery tests, independent server setup | Verified in CI |
| Schema validation | app/validators, gateway preflight and invalid input tests | Verified in CI |
| Allow/deny/require approval | app/policy_engine, integration matrix | Verified in CI |
| Human approval bound to original request | app/approvals, modified/rejected/reused approval regressions | Verified in CI |
| Response inspection | app/inspection, synthetic sensitive/suspicious marker tests | Verified for defined markers |
| Audit and security monitoring | audit records, observability and reporting tests | Verified in CI |
| SQLite persistence and administrative UI | database tests and frontend browser CI | Verified in CI |
| Independent tool server | mcp_servers/independent, actual stdio calls | Verified in CI; user confirmed server appears in Codespaces |
| Performance evaluation | direct and protected paths on two CI platforms | Measured in CI |
| Target Windows workstation, sustained load | Reproduce benchmark and record hardware | Open |
| Manual integrated client demonstration | Follow demonstration.md | Open |
| Complete approved-report requirement comparison | Obtain exact approved report and supervisor thresholds | Open |

The prototype is a trusted-local-executable laboratory, not an OS sandbox
or a production security service. Response markers and metadata indicators
are not a general solution to prompt injection. The restricted MCP profile
does not claim full specification conformance. A denied response does not
undo a write already executed. Keep the forwarded port private.

