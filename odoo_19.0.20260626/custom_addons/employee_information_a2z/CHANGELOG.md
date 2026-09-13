## 19.0.1.3.0 (2026-09-13) — live agent sync from the A2Z software

New agents registered in the A2Z mother software now reach Employees without a
CSV export, through `https://a2zbusinesssolution.org/api/getAgents.php`.

### Added — three ways in, one import engine
- **Every 12 hours**: scheduled action *A2Z: Fetch New Agents*.
- **Employees > A2Z Agents > Fetch from A2Z Server**: the existing import wizard
  with a new *Source* choice (CSV File / A2Z Server). It previews first; the
  fetched list is cached at Preview so *Import* creates exactly what was shown,
  even if another agent is registered in between.
- **Investment and Installment forms**: *Fetch new agents from A2Z*, beside
  *Referred By* / *Sales Representative*, while the record is a draft.

All three run the existing `action_import` with **add new employees only**
forced on, so the rules from 19.0.1.2.0 hold unchanged: company `bizid` 100
only (the endpoint returns six companies that reuse agent codes), `xrefid`
translated from serial to agent code parents-first, and no `write()` to any
existing employee — a correction made in Odoo survives every sync.

### Why the form control is a widget, not a button
Every form button saves the record before it runs. On a new investment that
save fails, because *Referred By* is required — the very field that cannot be
filled until the new agent exists. The widget calls the server directly and
leaves the unsaved record alone; the employee picker searches the server on
each keystroke, so the new agents are selectable immediately.

### Safety
- **Empty agent list = failure**, never "nothing new". So are HTTP errors,
  non-JSON, `success: false`, a missing `xagsl`/`xagent` column, network errors
  and timeouts. Each is logged; nothing is created; the cron does not crash.
- An advisory lock stops the cron and a click from running together (the second
  run is logged as *Skipped* instead of racing to create the same agent).
- The endpoint returns every agent's password hash (`zpassword`). It is
  stripped before anything is stored.
- Form access: whoever can set the employee on a draft — HR users, plus the
  investment/installment *create*, *edit*, manager and admin groups. Two
  production users create investments with no HR group at all. The sync itself
  runs with elevated rights behind that check; a plain Investment/User who can
  only view does not get the control.

### Added — A2Z Agent Sync Log
Every run (cron, wizard, form) records who/when, agents checked, created,
already existing, invalid, duration, the error if any, and exactly which
employees were created. No-op successful runs older than 30 days are cleaned
up automatically; runs that created employees or failed are kept.

### Settings
`employee_information_a2z.agent_api_url` and `employee_information_a2z.agent_api_bizid`
(System Parameters, noupdate). Disable the schedule from Scheduled Actions.

### Tests
`tests/shell/test_a2z_agent_api_sync.py` — 17 scenarios against the real
`getAgents.php` payload (stubbed transport, expected counts derived from the
database, everything rolled back). On the odoo192 test copy: 17/17, database
identical before and after. Covers exact new-agent count, bizid isolation,
upline translation incl. new-under-new, designations, an Odoo correction
surviving, idempotent re-run, seven A2Z failure modes, lock contention, access
for creator/editor vs view-only users, widget placement, and preview==import.

Also verified live on the test server: the real cron created 35 agents in 3.2 s
(all with a designation and an upline), and a headless-browser click on a NEW,
unsaved investment and installment plan was served with no record write and no
console error.

### Known, not changed here
- On `maryland_live`, `hr_employee.designation_id` and `hierarchy_level_id`
  (stored related fields on `job_id`) are NULL for all 701 agents, because the
  job lives on `hr.version` in Odoo 19. Commissions are unaffected — the engine
  reads `employee.job_id` — but screens reading those two fields (e.g. the
  dashboard's designation column) show blank. Agents created by this sync have
  the same property.
- AG-000158's upline differs between Odoo (AG-000075) and A2Z (AG-000173). By
  design the sync leaves it as Odoo has it.

## 19.0.1.2.0 (2026-08-20) — incremental ("top-up") agent import

The July import is already live, and the 20.08.2026 export is a SUPERSET of it,
so re-running the wizard as-was would have caused two real problems.

### Added — "Add new employees only" (default ON)
Existing employees (matched by agent code) are now left completely untouched: no
`write()` at all. Previously every re-import rewrote all 636 existing employees
from the legacy file, silently reverting any correction made in Odoo since. The
result summary reports created / updated / untouched separately.

### Added — "Company (bizid)" filter (default 100)
The 20.08.2026 export contains SIX companies (bizid 100–105) and they reuse the
same agent codes — AG-000001, AG-000002 and AG-000003 each appear six times for
different people. Importing the file whole would have collided those codes and
corrupted the MLM tree. The wizard now reads one company's rows only.

### Fixed — new agents were silently left with no upline
`xrefid` points at the legacy SERIAL (`xagsl`), which is **not** the number
inside the agent code — serial 662 is AG-000637, not AG-000662. Two bugs came
from this:
- Upline resolution only looked at rows processed in the current run, so a new
  agent whose referrer was imported back in July got `parent_id = False`. It now
  falls back to employees already in Odoo, translating the serial through the
  file's own serial→code map.
- The preview's "upline" column printed `AG-<serial>`, i.e. an agent code that
  usually belongs to somebody else entirely. It now shows the same upline the
  import will actually set.

### Tests
`tests/shell/test_a2z_incremental_import.py` — 16 scenarios against the real
July and 20.08 files: baseline import, a manual correction proven to survive,
the bizid collision, preview/import agreement, exactly-64-created, no existing
upline changed, every new agent correctly linked (including to July-imported
uplines), designations with real hierarchy levels, field carry-over, and a
re-run creating nothing.
