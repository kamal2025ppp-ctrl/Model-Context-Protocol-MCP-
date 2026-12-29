# Automated threat response

The initial containment rule is opt-in. Set MCP_SENTINEL_AUTO_CONTAIN=1 before
starting Sentinel. The default is disabled.

Five authenticated POLICY_DENY or TOOL_NOT_AVAILABLE calls from the same agent
within 60 seconds trigger durable agent deactivation, credential revocation,
approval invalidation, an audit entry and a high-severity security event.
The fifth call remains denied. Other agents are not disabled by this rule.
The rule does not count unauthenticated requests or service outages.

Security and system administrators can review the resulting event in the
notification center. A system administrator must investigate before manually
enabling the agent and issuing a new credential. Old credentials and approvals
are not restored. Disabling the environment flag does not reactivate agents.

The threshold is fixed in this initial version. Automatic expiry, a settings
editor and a dedicated response dashboard are not implemented. A legitimate
agent can trigger containment by repeated mistakes; use only after reviewing
the operational impact. Existing recent denied calls can count toward the
threshold when the feature is enabled.
