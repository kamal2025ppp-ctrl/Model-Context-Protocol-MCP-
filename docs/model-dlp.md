# Phase 3: pre-model sensitive-data filtering

## Scope and trust boundary

This lab uses deterministic, local, fail-closed checks rather than a second AI
service. A matching request is rejected in full; it is not masked and silently
sent to the provider. The shared scanner in `ai_agent/dlp.py` is called on the
actual outbound JSON in the Ollama, OpenAI and Claude adapters. The CLI agent
also checks its initial task, reviewed catalog, model proposals and
released results locally. Model history receives a fixed status receipt only.
Provider authentication credentials are still sent in their intended HTTP
authentication headers for cloud APIs, never as model message content.

The authenticated dashboard's server checks the prompt before discovery or
inference, then rechecks the prompt and actual reviewed catalog against the
current registry. Account usernames (including inactive accounts) are matched
locally, case-insensitively, with bounded limits. The registry is never included
in model payloads. While inference is enabled, the server additionally checks
whether an eligible entire prompt is the signed-in user's exact password using
the existing scrypt hash, once per request under the single inference lock. No
other account's password is tested; hashes and candidate passwords are not
persisted by DLP or given to models. It checks the returned text/proposal before
releasing it to the dashboard as well.

The shared standalone CLI/provider adapters have no account database access.
They block recognized username/password fields and the credentials supplied
locally to the agent/provider, plus the shared patterns. Exact matching against
all registered usernames and the signed-in user's bare password, and centralized
DLP audit records, apply to the session-bound dashboard route, not the standalone
CLI. A future cloud provider dashboard mode must pass the same server boundary
before being enabled. Neither the deterministic simulation nor unrelated direct
MCP clients send prompts to a model; this phase does not alter their tool
authorization or act as a comprehensive tool-argument/data-plane filter.

## Checked categories

- Explicit English/Arabic credential and identity labels with assigned values.
- Registered usernames in dashboard requests; known protected credentials.
- Recognizable provider keys, bearer/JWT-like credentials, private key markers,
  session-token-like strings, database connection credentials and sensitive
  structured JSON fields.
- Email addresses, telephone/account/card-like numeric sequences, IBAN-like
  strings and labeled national IDs, passport, phone and bank account values.
- Normalized case, Unicode compatibility forms, Arabic digits, common invisible
  format characters, and bounded percent/HTML decoding for inspection only.
  The original accepted payload is unchanged.

The dashboard returns a generic 422 DLP_BLOCKED or DLP_RESPONSE_BLOCKED.
A blocked message is not shown or retained in the conversation/history UI.
A sanitized security event and audit entry identify only the fixed category,
timestamp and authorized operational actor/agent IDs, not the input, matched
value, password hash, request hash, or model response. Oversized account
registries or scan structures fail closed. Existing OPA, independent human
approval, and tool-response inspection remain in effect.

## Limitations

Rules are intentionally conservative and may reject benign numeric identifiers,
account names used as ordinary terms, or schemas containing sensitive fields.
This is not a complete PII detector. Unlabeled unknown passwords, another
account's arbitrary plaintext password, unknown names/addresses, proprietary
data, arbitrary encoded/fragmented text and novel secret formats may evade
these checks. No claim of comprehensive prevention or enterprise DLP is made.
The scanner protects the application's supported model paths, not a person
calling the model endpoint directly outside Sentinel. Keep the lab synthetic;
do not enter real credentials or personal data, even for testing. Client,
reverse-proxy and provider logs outside this application are separate concerns.

## Verification

Run these offline tests with a prepared environment:

```bash
python -m pytest -q tests/unit/test_dlp.py tests/unit/test_ai_agent.py tests/unit/test_ollama.py
python -m pytest -q tests/authentication/test_ollama_chat.py
```

The tests use fabricated examples and mock model transports to prove that
recognized data does not reach a model HTTP connection. The dashboard API tests
use real session/CSRF checks, SQLite, the existing password hash and redacted
security/audit evidence. Browser coverage uses the real blocked API and verifies
the rejected content is not shown in the chat. No external API accounts or
payment are required. Live model accuracy and a full adversarial DLP assessment
are separate acceptance steps.
