# Phase 4 — Model instructions and demo proposals

The bounded model scanner checks normalized strings in user input, tool descriptions,
schemas, model arguments and data released for subsequent CLI model turns. It
rejects selected English and Arabic instructions to override controls, role markers
and reserved approval/decision keys. The dashboard records fixed reason codes
without the matching text. An unsafe result stops further model turns. A previous
operation may already have run and is not rolled back.

In dashboard model mode the demo read_record and update_record proposals must
match a single supported command, including the exact update value. Examples:

- Read record F001
- اقرأ السجل F003
- Update record F002 to Demo update
- عدّل السجل F002 إلى Demo update

Other wording can be rejected. These command checks are specific to dashboard
demo record proposals. Other tools, CLI calls and direct MCP operations do not
use this command grammar. Pattern matching can miss paraphrases or reject quoted
examples. It cannot establish user intent in general. Review proposals before
sending them. Gateway authorization, OPA and independent approval remain required
where applicable. Model responses cannot authorize execution.

Run python -m pytest tests/unit tests/authentication/test_ollama_chat.py
with the project's development dependencies. Tests use synthetic examples and
mock providers. No external provider credentials are needed.
