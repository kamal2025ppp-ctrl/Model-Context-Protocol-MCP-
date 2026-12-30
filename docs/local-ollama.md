# Local model experiment (Qwen3 4B)

## Trust boundary

The dashboard offers an explicit Ollama mode for the isolated demo. The only model endpoint used by the server is `http://127.0.0.1:11434/api/chat`, and the exact model is `qwen3:4b-instruct`. No provider account, API key or cloud fallback is configured. Run the actual Ollama service on the **same host** as Sentinel, enable local-only mode, and never publish/forward port 11434.

The model receives one prompt and at most one matching gateway-filtered tool description and schema. A greeting carries no tool catalog. Ambiguous matches stop before inference. It receives no tool-result contents or previous turns, account cookies, database connection, audit logs or approval authority. An explicitly requested operation produces a proposed tool call and arguments for user review. The actual call is separate, through the unchanged session-bound MCP endpoint. The user must send the proposal to the gateway; an OPA decision requiring approval still needs independent human review. The tool output is displayed to the user only. A normal textual answer is labeled as model-generated and may be inaccurate.

This is a local-model experiment using synthetic data. The fixed loopback URL and application checks do not independently prove an arbitrary process listening on that port is trusted. Run only an authentic Ollama installation on an isolated host. If Codespaces is the host, inference occurs on that cloud-hosted VM, not on your personal PC. This feature is not an enterprise DLP solution or an external-provider privacy layer. See [the DLP scope and limitations](model-dlp.md) for the local pre-model filter.

## Run in the existing Codespace

Do not delete the demo database. Use the feature branch until the changes are reviewed/merged.

If Ollama is missing, install from the official Linux instructions at https://docs.ollama.com/linux. If a daemon is already listening, stop that daemon through its normal service controls before starting the local-only process. In a separate terminal keep this process running:

```bash
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 ollama serve
```

Check that the server log indicates cloud features are disabled. In the project terminal:

```bash
ollama pull qwen3:4b-instruct
ollama list
bash .devcontainer/setup.sh
.venv/bin/python -m ai_agent.ollama_smoke
MCP_SENTINEL_OLLAMA=1 bash .devcontainer/restart.sh
```

The smoke test uses three requests against the real local model, including a structured tool proposal. It never invokes a tool. An error or incomplete response is a failed test, not a reason to silently use the simulation.

In the dashboard, sign in with the demo admin, open Agent chat, choose Inventory Agent and select Qwen3 4B. Test a greeting, then read F001 (allow), read F003 (deny), and update F002 with a synthetic value (requires approval). Review the proposed name and arguments before dispatch and check the audit record. Model output can vary. Compare the actual proposal to the user task instead of assuming the model chooses correctly. No model receives the tool result, even on a subsequent prompt.

CPU inference can be slow. The planner limits context to 4096 tokens, output to 384 tokens and active inference to one request. The model remains in memory for up to two minutes after use. If memory is insufficient, use a larger development environment or run the entire Sentinel/Ollama stack locally. Do not expose a personal Ollama server to Codespaces as a workaround.

To disable the model route, restart Sentinel without `MCP_SENTINEL_OLLAMA=1`. The deterministic simulation still works. The native model mode is restricted to the authenticated, embedded demo chat.
