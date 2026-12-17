# MCP Client — independent local laboratory client

Run from the Sentinel checkout, with the existing gateway running:

```bash
.venv/bin/python -m mcp_client
```

On Windows use .venv/Scripts/python.exe -m mcp_client. The default target is
http://127.0.0.1:8000/mcp. For another local port use --endpoint.
The client uses the official MCP SDK's Streamable HTTP transport, not a direct
tool-server connection. There are no additional dependencies, external models,
public ports, stored credentials, or automatic tool execution.

## First interactive test

1. In the dashboard, sign in as demo-admin. Open MCP Clients / Agents, select
   Research Assistant (or a dedicated new agent with explicitly granted tools).
   Issue a credential and paste it into the hidden terminal prompt.
   Issuing a new credential rotates that agent's prior credential and invalidates
   its outstanding approvals; prefer a dedicated agent for ongoing work.
2. Select 1 to list the tools visible to that agent. Copy the exact public name
   from the result, not the original upstream tool name. For the original demo
   read_record grant, use {"record_id":"F001"}.
3. Select 2, enter the exact public name, arguments and confirm with yes.
   Read the gateway's decision and execution/response status in _meta.
4. For the original demo update_record on F002, provide a synthetic value, e.g.
   {"record_id":"F002","value":"Reviewed client test"}. The gateway may return
   REQUIRE_APPROVAL and sentinelApprovalId. Keep the client open. Review the
   corresponding request using demo-approver in the dashboard.
5. Select 3 after approval and explicitly confirm retry. The client retains the
   identical name, arguments and approval ID in memory. A rejected, expired or
   consumed approval is not a permission to execute.

For Independent Tool Server, the initial tools are pending review. Use the
security administrator to review their definitions and create narrowly scoped
grants for a dedicated agent. Preserve existing policy rules when activating a
new revision. See independent-tool-server.md for resource bindings. The client
does not approve definitions, issue credentials, change policy, or act as an
approver. An empty catalog can be the correct security outcome.

The terminal is a minimal interactive client, not an autonomous language model
or graphical frontend. Uncertain execution outcomes are never automatically
retried; check the gateway audit before sending any new write. Client-side
display is not an authorization decision. Local test credentials are synthetic.

## Automated validation

Backend CI includes an actual loopback HTTP test using this client, the bundled
independent tool server, and the real OPA process. It covers catalog discovery,
read/report execution, denial, human approval retry, replay denial and auditing,
all against temporary databases. Endpoint validation has separate unit tests.
