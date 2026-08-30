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
