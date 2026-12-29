# Digital investigations

This feature requires migration 014 and the rebuilt dashboard. Use **Investigations**
in the sidebar. Opening the panel from an event or call detail page fills in the ID.
A security administrator selects severity and creates a case from a call UUID or
event number. The creator is the investigator. Security administrators may attach
additional snapshots. Only the investigator may close the case with a finding and
recommendation. Record later developments by capturing again before closing.
A case accepts 50 snapshots, with up to 500 audit entries and 500 events per
snapshot. A capture that exceeds a limit rolls back instead of silently truncating.

System administrators have the case index only. Security administrators and auditors
can review evidence. Auditors with reports.export can request the JSON report or
open the browser print dialog and select Save as PDF. A report request is logged
even if the user cancels printing. Custody history covers earlier operations,
including the previous report request, and is not a record of file delivery.
Approvers and operators retain their existing decisions and scoped activity views,
without case access. Permission checks use the current session and grants.

## Interpretation

- Only authenticated admissions after migration 014 have an explicit channel.
  Dashboard identity is recorded from the authorized session. A bearer agent ID
  does not identify the person or machine using it. Unknown facts stay unknown.
- Association between an approval and a later dispatch requires the stored
  approval ID. No links are guessed from timing, account or similar arguments.
  Agent ownership, decision, version IDs, execution and response release are
  separate facts. An unknown outcome cannot establish success or failure.
- Snapshots contain selected metadata only. No prompts, credentials, argument
  bodies, result bodies, policy source, review notes or free-form findings.
  The feature does not contact a model, replay a call or change a policy.
- While open, captured original calls and standalone events are excluded from
  normal retention. Closing restores normal eligibility. Immutable snapshots and
  case custody logs remain indefinitely. Plan storage and retention governance
  before production use. Uncaptured activity is subject to normal retention.

## Verification

The report shows the local audit check, snapshot digest comparison and case
metadata comparison separately. Treat any mismatch or unavailable verification
as a limitation. A local check cannot detect every database rollback. Use the
[external checkpoint procedure](audit-integrity.md) on a trusted machine.

The JSON field sha256 covers the report object, not the downloadable file bytes
or the printed document. For independent comparison use SHA-256 over UTF-8
Python json.dumps(report, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
allow_nan=False). Compare against a separately secured copy of the digest.
A matching digest alone does not authenticate the source of the file.
