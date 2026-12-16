# Dashboard and reports (stage 14)

This stage implements the backend for dashboard widgets and Chart.js series, not a Vue UI. All figures come from the stored records; an empty database returns zero counts and null rates/latencies where undefined. All report windows are UTC, start-inclusive and end-exclusive. Default is the last seven days; maximum is 90 days. Charts are daily with zero-filled UTC buckets. Dashboard inventory is a current snapshot, separate from the selected historical period.

Routes under /api/v1:
- GET /dashboard/overview, /dashboard/charts, /dashboard/activity, /dashboard/system-status (dashboard.read: system/security administrators).
- GET /reports/{kind}, where kind is security, performance, decisions, tools or agents (reports.read: system/security administrators and auditor).
- GET /reports/export?kind=... (reports.export: auditor only), redacted JSON attachment. Entity results are paginated: maximum 100 items normally, 1000 per export page. All reads require authenticated session and fixed RBAC.

Security counts are event records, not confirmed attacks. Decisions are separate from execution and response outcomes; ALLOW does not imply successful execution. The denominator for denial_rate is all recorded calls, including approval requests and retries. Tool rankings include registered tools with a recorded definition link, not arbitrary unknown tool names. Agent rankings include recorded agents with activity, not zero-activity agents. Review state is current state of events in the time window.

Performance measures stored processing_ms, including live discovery, policy evaluation and upstream execution when applicable. It is not isolated gateway overhead or a benchmark; p95 uses nearest rank on recorded non-null samples. Missing samples yield null, not zero. System status reports database readability, configured OPA executable (not a live probe), active policy integrity, and in-memory connection states; no claim of end-to-end availability. No extra network calls are made to compute reports. Exports contain aggregates/registered names only, no raw arguments, credentials, hashes, policy text or tool outputs. Report reads use SQLite snapshot transactions and existing indexes, no new domain tables or fabricated data. Comprehensive load testing and frontend rendering remain later work.

## Browser PDF export
The reports UI offers a print-ready A4 document through the existing authorized JSON export route. The auditor selects **Export PDF**, then **Print / Save PDF** in the in-app report preview (no external pop-up required) and chooses the browser's Save as PDF destination. No new server endpoint, dependency, permission or external service. The report uses the displayed UTC period, includes the demo warning where applicable, retains null metrics and the existing 1,000-record export cap. This is browser-generated PDF, not a server-side PDF attachment. The existing JSON export remains available.
