# Dashboard model request cooldown

Three rejected user prompts in a rolling 60-second window pause model planning
for the account for 120 seconds. These are lab defaults. The third request and
subsequent attempts return HTTP 429 with MODEL_COOLDOWN and Retry-After in
seconds. The chat shows an approximate retry time based on the browser clock.
The server enforces expiry. Retries do not extend the pause.

The authenticated owner is checked across agents and browser sessions. The
incident and the triggering denial commit together in SQLite. The indexed
audit log preserves the pause across app restarts. Closing a security alert
does not change the timer. No message text is stored in the incident. The
security dashboard shows a high-severity alert and the audit log identifies
the owner and agent that triggered it.

Model outputs, catalog checks and scanner capacity errors are excluded.
The service does not infer malicious intent. Accidental submissions can
also trigger the pause. Existing in-flight inference may finish. Approval
review, authentication, direct MCP access, standalone providers and the
simulator retain their own controls. This rule applies to dashboard /plan only.

Verify with the session and concurrency tests in tests/authentication/test_ollama_chat.py
and the live chat test in frontend/tests/chat.spec.js. Use synthetic data only.
