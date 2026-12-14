# Backend scope

Baseline: approved four-chapter MCP Sentinel report (before the rejected university-guide restructuring). Research prototype, local only. Target MCP revision 2025-11-25. Backend only.

Implementation order: database schema/migrations; identity/RBAC; clients/server registry; discovery/definition approval and integrity; MCP transport and gateway validation; OPA decisions; human approval; dispatch/response inspection; security events/audit; reporting/settings/backup; integration, security and performance evaluation.

Implemented domain table schemas: roles, permissions, role_permissions, users, agents, admin_sessions, mcp_servers, tools, tool_definitions, security_policies, tool_calls, approval_requests, security_events, audit_logs, system_settings.

Administrative APIs use /api/v1; protocol uses /mcp. Do not expose a placeholder route as a functioning security gateway. Tests are added alongside each implemented requirement. Independent MCP client, tool server and Vue dashboard are deferred. No fake metrics or test results. CI runs infrastructure, database, administrative and gateway integration regression tests. Stage 16 adds bounded admission and a synthetic direct-versus-protected performance smoke measurement. Full-system integration and target-machine performance validation remain future work.
