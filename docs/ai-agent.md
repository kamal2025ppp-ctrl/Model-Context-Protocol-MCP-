# Sentinel AI Agent — phase 2

The separate Python CLI connects to the existing official MCP SDK client and the
local Sentinel gateway. It cannot launch a tool server, access its database,
approve a request, modify a policy or select a model-provided endpoint.

    user -> AI Agent -> official MCP client -> Sentinel /mcp -> approved stdio tool
                |
                +-> OpenAI Chat Completions / Anthropic Messages (HTTPS)

The selected model is a proposer, never an authorization authority. Catalog
entries are freshly obtained from the gateway each task and mapped to provider-safe
aliases. Only that catalog is addressable. The gateway still rechecks current
identity, definitions, parameters, resource bindings, policies, approval context
and responses. A visible tool is not permission for every resource.

## Try on the private local demo

Start the existing demo, e.g. in Codespaces from a clean working tree:

```bash
git switch main
git pull --ff-only origin main
bash .devcontainer/restart.sh
```

When this phase is still a PR, use its development branch instead. Sign in as the
administrator, use a dedicated research agent and issue a credential. Review tool
definitions and narrowly scoped policy rules first. Do not replace a working
policy or rotate a credential in use unintentionally.

From a second terminal in the same environment, choose one provider:

```bash
.venv/bin/python -m ai_agent --provider openai --model YOUR_TOOL_CAPABLE_MODEL_ID
.venv/bin/python -m ai_agent --provider anthropic --model YOUR_TOOL_CAPABLE_MODEL_ID
```

Windows: use .venv/Scripts/python.exe instead. The CLI prompts for an existing
Sentinel agent credential and the provider API key without echo. Alternatively
use the corresponding OPENAI_API_KEY or ANTHROPIC_API_KEY environment variable;
never enter keys in Git, command-line arguments, prompts or chat. OpenAI requires
a model supporting Chat Completions function tools; Claude requires Messages API
client tools. Model IDs and API access depend on the user's account. This phase
does not make API calls during automated tests or buy credits.

The API receives the current natural-language task, descriptions and schemas of
authorized tools, model-proposed arguments and a status receipt. Tool-result contents stay local. The console asks for confirmation of each proposed call before submission. The CLI requires explicit
consent and is for synthetic lab data only. Provider fees and data handling
policies apply. Known local and API credentials and recognized sensitive data
are blocked from model payloads. See [the DLP scope and limitations](model-dlp.md).
This is not enterprise DLP or a guarantee against every prompt injection.
TLS verification is enabled, external destinations are fixed, and environment
HTTP proxies and redirects are disabled.

Try a task in Arabic or English requesting a permitted read. A normal response
contains the final model answer and gateway call IDs, or a fixed stop status.
If the gateway requires approval, the agent pauses and prints the exact request
and approval ID. Review that request using a separate approver account in the
dashboard, then type /resume and explicitly confirm. The original name, arguments
and approval ID are resubmitted once. The model cannot perform the approval or
retry it itself. /cancel drops local state only; server-side approval expiry and
revocation still belong to the gateway. /exit closes the CLI.

One task at a time, independent context for each task, up to four sequential
tool calls. No automatic retries for transport failures, denial, blocked output,
rejected approvals, identical repeated calls or incomplete/multiple model calls.
If a request may already have executed, review its audit record before retrying.
A blocked result cannot undo a previously executed side effect.

## Verification

```bash
python -m pytest -q tests/unit/test_ai_agent.py
python -m pytest -q tests/authentication/test_independent_server.py
```

The first suite tests the agent state machine and both providers' HTTP wire
contracts using mock responses. The second uses mocked provider HTTP, actual
loopback MCP HTTP, real OPA, a disposable tool server and SQLite. It verifies
allowed reads, denied resources, blocked results and human approval with real
gateway records. CI must remain independent of paid API credentials.

A live external model run with the user's own API account is a separate acceptance
step; record provider/model, permitted synthetic read, denied call, approval and
audit evidence without storing keys. No claim of real provider performance or
complete MCP conformance is made by offline tests.
