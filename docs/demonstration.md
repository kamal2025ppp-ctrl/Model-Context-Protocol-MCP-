# Demonstration and handover

Use the existing private Codespaces demo and synthetic data only.

## Start or update

From the Sentinel repository terminal:
```bash
git switch ui/graphite-phase-1-refinement
git pull --ff-only origin ui/graphite-phase-1-refinement
bash .devcontainer/restart.sh
```

If dependencies or frontend assets are missing, run bash .devcontainer/setup.sh
first. The existing demo password is retained; inspect its initial log privately
using the command shown by the launcher. Never include credentials in screenshots,
slides or the graduation report. Do not recreate a working database to reset data.

## Demonstration sequence

1. Sign in as demo-admin, show system overview and both the existing laboratory
   server and Independent Tool Server. Explain that the bundled server is a
   separate stdio process and has a separate SQLite database.
2. Sign in as demo-security. Show discovered definitions, hashes, input/output
   schemas, resource bindings and review state. New independent tools are pending
   until explicitly reviewed. For the simplest live call demo, use the existing
   authorized Research Assistant and original synthetic laboratory tools.
3. As demo-admin issue the Research Assistant credential (rotates its previous
   credential and invalidates pending approvals for it). Run the local client:
   .venv/bin/python -m mcp_client. Paste the credential into its hidden prompt.
4. List allowed public tool names, choose the original lab read_record name,
   call with {"record_id":"F001"}, and confirm. Show the actual ALLOW decision.
   Call the same name with {"record_id":"F003"} to show a policy denial.
5. Use the original lab update_record public name with
   {"record_id":"F002","value":"Graduation demo update"}. Confirm the request,
   then show REQUIRE_APPROVAL. Keep that client open. As demo-approver, review
   the matching approval ID and approve with a note. Return to the client,
   select 3 and confirm the retry. A rejected/expired approval cannot execute.
6. Show the matching call IDs, approval decision and audit trail. Do not present
   seeded historical dashboard records as live measurements. The dashboard
   contains both synthetic history and actual calls.
7. Present verified CI evidence from evaluation-results.md and explain the
   performance methodology and limitations. Use a separate test run on the
   target workstation for final device-specific results.

If the original demo policy has been changed, inspect its current grants
before the demo; do not replace it blindly or grant broad access. For live
independent tools, follow independent-tool-server.md and use narrowly scoped
grants, retaining existing rules. The full-system CI test already exercises
the independent tools with temporary approved policies.

## Final sign-off checklist

- Verified CI and tested commit recorded.
- Local client run and actual call/audit evidence captured.
- Target device performance measured and hardware documented.
- Approved report and acceptance thresholds checked explicitly.
- Limitations, future work, and source attribution included in final report.
- No credential or private customer data in deliverables.
- Pull request reviewed before any merge; no automatic merge.
