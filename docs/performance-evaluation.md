# Independent MCP system performance evaluation

## Design

The expanded independent-server integration test compares the identical
read_record(F001) operation via official SDK direct stdio versus official SDK
Streamable HTTP through Sentinel, OPA, validation, audit and downstream stdio.
All measurements use temporary databases and a copied trusted tool server.
There is no live policy or data modification.

For each path, run one unmeasured warm-up and 20 successful read calls at
concurrency 1 and 5 (four batches of five). Record median, nearest-rank p95,
maximum, completed calls per second (including measurement overhead), sampled
RSS sum, host CPU percentage, platform, Python version and logical CPU count.
The gateway is running during both phases. The direct client runs its own
subprocess against the same disposable SQLite dataset. These paths differ in
transport, process arrangement, and security checks, so their difference is
combined end-to-end overhead, not the isolated cost of OPA.

RSS sums the test/gateway process and currently observable children at batch
boundaries; it can double-count shared memory and miss transient OPA processes.
CPU is whole-host utilization and includes unrelated work. These metrics cannot
be interpreted as exclusive production gateway resource consumption. Startup,
human review time, long-running load, cold-cache and network WAN performance
are excluded. Twenty samples are a smoke benchmark, not a capacity guarantee.

## Reproduce on Codespaces

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
export MCP_SENTINEL_OPA_EXECUTABLE="$PWD/.tools/opa"
export MCP_SENTINEL_REQUIRE_OPA=1
export MCP_SENTINEL_BENCHMARK_OUTPUT=data/independent-benchmark.json
.venv/bin/python -m pytest -q -s tests/authentication/test_independent_server.py --junitxml=data/test-results.xml
```

On Windows PowerShell set the equivalent environment variables using $env:
and run .venv/Scripts/python.exe. Install and verify the pinned OPA binary
according to existing setup documentation. Use the actual target workstation
for the final report; capture OS, hardware, power mode, and tested revision.
Repeat runs under comparable conditions. Avoid interpreting variable CI
latencies as a hardware-independent SLA.

The Backend CI workflow produces platform-specific evaluation artifacts with
the generated JSON and JUnit XML. Measurements must come from a successful
run, not the expected values in this document. No latency assertion is imposed
on shared CI hardware; correctness assertions remain mandatory.

## Earlier measured reference (different synthetic fixture)

Revision 9220e19d34e38b9def35ab5dc0c2e5ee39d3c2e3, Backend CI push
run 50165558688, Ubuntu job 154699692240, Windows job 154699691565.
Linux ASGI fixture: direct/protected p95 3.540/39.308 ms at concurrency one,
20.193/211.070 ms at concurrency five. Deltas 35.768/190.877 ms.
Separate SDK HTTP fixture, concurrency five, 20 samples: Linux p95
239.904 ms and Windows p95 332.121 ms.
Linux Locust smoke: 296 requests, zero failures, p95 180 ms, approximately
19.936 requests/sec, sampled test/gateway tree peak 190.79 MiB.
These are actual earlier fixture measurements, not measurements of the new
independent read_record benchmark.

## Recorded independent-server results

See [evaluation-results.md](evaluation-results.md) for the verified run at revision
973743f0ee7c873f3f59ca8e8d77b9d1a0fea21d and the actual platform-specific measurements.
