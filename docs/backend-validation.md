# Backend release validation (stage 16)

The gateway remains a local single-worker research prototype. CI covers Python 3.12 on Linux and Windows, with real OPA evaluation on Linux and a deterministic policy test double on Windows; seven independent Rego tests use the real OPA CLI. No deployment or production security certification is implied.

Stage 16 hardening:
- Bound authenticated in-flight MCP POST requests to 16 globally and 5 per agent, rejecting overflow with 429; release reservations even on error/cancellation. Bound request body reception to 10 seconds. Reauthenticate after receiving the body.
- Recheck the complete approved definition/binding/server context before admission and before releasing an inspected result, plus current policy and identity. Enforce tightened response limits before release. Existing durable dispatch and no-retry rules remain.
- Reject additional potentially expensive schema keywords at admission and hide tools with unsupported output schemas. Fail closed on malformed OPA output.
- Regression tests exercise admission limits, expiry/revocation during body reception, schema rejection, and policy/definition context checks.

## Reproducible performance smoke measurement

The existing synthetic stdio echo integration test compares direct SDK calls against calls to the protected /mcp ASGI endpoint using real OPA on Linux CI. Both use the same initialized local tool process and a read-only synthetic resource. It checks successful results, warms both paths, and measures 10 sequential samples and 15 samples at concurrency five for each path. The JSON line SENTINEL_BENCHMARK reports sample count, median, nearest-rank p95, maximum, throughput and protected minus direct p95. The measurement includes TestClient transport/portal overhead; it is not a real network benchmark or an isolated measure of security processing. Linux gateway-process peak RSS is reported separately, excluding child processes. The 250 ms p95 overhead goal is an informational comparison, not a CI pass/fail threshold.

To reproduce on a local Linux environment with OPA 1.23.0 installed and the development dependencies:
```sh
MCP_SENTINEL_REQUIRE_OPA=1 python -m pytest -q --capture=tee-sys tests/authentication/test_policy_engine.py
```

Do not publish fabricated measurements. Record CI observations separately from results on the actual target Windows i7/8 GB machine. Full HTTP load tests, process-tree memory, real target-device performance, independent MCP client/server interoperability, security lab scenarios, and end-to-end UI verification remain project integration tasks. The fixed global stdio lock intentionally serializes dispatch and live inspection; this is a latency/throughput limitation, not hidden by the benchmark.

## Known boundaries

No full MCP conformance claim, no OS sandbox, no production OAuth, no continuous tool-change notifications, the release candidate adds a pre-decode bound on upstream stdio frames (see release-readiness.md), no complete prompt-injection or DLP detection. The gateway assumes trusted local executable profiles, uses an explicit schema subset, retains conservative transaction boundaries, and never retries unknown execution automatically. Fresh independent calls are not deduplicated. Backups are local unencrypted files and maintenance is explicit. Full system UI/client/server development is separate from this backend milestone.
