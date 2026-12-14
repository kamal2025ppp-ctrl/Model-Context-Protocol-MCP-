# Tool discovery, metadata inspection and review

This milestone adds the administrative inventory, not the public MCP gateway. A system administrator registers and connects an approved local server. A security administrator requests discovery or reviews a definition. The official SDK obtains the entire paginated tools/list catalog. System administrators may read metadata but may not approve or disable tools. The later local gateway accepts tool requests but denies execution until policy integration.

Limits: 16 pages, 256 tools, 32 KiB per normalized definition, 2 MiB of normalized catalog data, JSON depth 16, 10-second discovery deadline. The limits apply after SDK transport decoding; they are not an operating-system or transport framing limit. Duplicate names, repeated cursors, invalid definitions or partial catalogs fail the discovery as a whole. The server connection is closed and previously approved or pending definitions are superseded and non-disabled tools suspended on a discovery failure. Stored metadata is untrusted; future UI must render it as text, never as HTML or model instructions.

Input and optional output schemas must be object schemas using Draft 2020-12 or no explicit dialect. Only resolvable local JSON pointer references are accepted; external references and resource identifiers are rejected. Schema validation checks the schema structure, not future call arguments. Heuristics flag instruction override language, privileged-context references and invisible formatting characters. They are not proof of maliciousness and do not detect every poisoning attempt.

Fingerprint: SHA-256 of SDK-normalized JSON, sorted keys, compact separators, ASCII escaping, no NaN. It is a change-detection checksum, not a signature or a hash of raw wire bytes. The entire normalized tool object, including optional metadata retained by the SDK, is covered. Public tool names are server-scoped; exceptionally long names use a deterministic hash. Definition versions are append-only as snapshots; review state may change. A changed or reappearing definition receives a new pending version, previous approvals are superseded, and dependent unconsumed human approvals are invalidated. An absent tool is suspended. No automatic approval occurs.

Approval requires a matching expected_hash, nonblank note, explicit resource binding (action read/write and a required top-level string/integer input argument) and acknowledgement of any heuristic indicators. A fresh complete live discovery precedes approval; a changed version cannot be approved. The binding is reviewer metadata for later policy evaluation, not permission to execute. Rejecting keeps a tool suspended. PATCH status accepts DISABLED or SUSPENDED; both invalidate earlier approval and require new discovery/review. A disabled tool cannot be approved without explicit reopening. An unchanged rejected version is not automatically retried; explicitly suspend/reopen after a new review is needed.

Routes under /api/v1:
- POST /servers/{id}/discover
- GET /tools (server_id/status/search/offset/limit), /tools/{id}
- GET /tools/{id}/definitions (offset/limit), /tools/{id}/integrity
- POST /tools/{id}/inspect (live rediscovery)
- PATCH /tools/{id}/status
- GET /definitions/{id}, /definitions/{id}/compare?other_id=...
- POST /definitions/{id}/approve, /definitions/{id}/reject
- GET /discovery/history

Example approval JSON: {"expected_hash":"<64 lowercase hexadecimal characters>","note":"Reviewed schema and resource binding","binding":{"action":"read","resource_argument":"value"},"acknowledge_indicators":false}. Use the actual discovered hash and declared input argument. All writes require session, role, origin and CSRF. Audit and alert entries contain safe IDs, counts and fixed indicator codes rather than raw definitions. The stored integrity endpoint checks only the stored fingerprint. Live rediscovery is a separate operation. Call-time live integrity and argument checks are implemented in the gateway preflight; continuous notifications and OPA decisions remain subsequent milestones. No code here authorizes tool execution. No change to the existing 15 domain tables.
