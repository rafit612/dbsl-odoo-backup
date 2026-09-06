# AGENTS.md — dotbd_hr_zkteco_hikvision

Working agreement for anyone (human or AI agent) picking up work on this
module. This file is the short version; [CLAUDE.md](CLAUDE.md) has the full
non-negotiable rules and [PLAN.md](PLAN.md) has the architecture reasoning.

## Before you start any task here

1. Read PLAN.md's "The one fact that decides everything" section. If you
   don't understand why this module can't just `depends` on the two source
   modules, don't start writing code yet — that misunderstanding will
   produce the exact model-collision bug this whole project exists to fix.
2. Check TODO.md for what phase is in progress. **All ten phases have
   landed** (2026-08-21); the module installs clean, passes 179 tests, and
   is priced and documented. Two items remain open and are named at the
   bottom of TODO.md: a positioning decision about the two standalone
   modules (user's call, not an engineering one), and running the migration
   script against a real standalone-module database, which nothing in this
   workspace can stand in for. If you are adding something new, the phase
   order still tells you what depends on what.
3. If a task touches a model that's in the 36-model collision list
   (PLAN.md), the work is "de-duplicate and repoint," not "copy from
   whichever source module looks more current."

## Rules specific to agent-driven work on this module

- **Cite what you checked.** If you claim a field, method, or route exists
  in one of the source modules, grep it and show the result — don't recall
  it from this document, which may drift out of date as the source modules
  change.
- **No cross-vendor transfer logic, under any framing.** If a task seems to
  need ZK and Hikvision devices to exchange data with each other (not just
  live side by side), stop and confirm with the user before writing it —
  this was an explicit, repeated requirement in the opposite direction.
- **Fresh `-i` install after every phase**, per CLAUDE.md rule 7. Don't
  report a phase done on the strength of a `-u` upgrade test alone.
- **Update TODO.md checkboxes and PLAN.md's "Challenges" list** if you
  discover a new one mid-work — this project runs on the same honesty
  standard as the transfer features it's merging: don't let documentation
  drift from what's actually true.
- **Ask before touching the two standalone modules.** This module is built
  *from* them but should not require edits *to* them. If a task seems to
  need a change in `dotbd_hr_zk_attendance_suite` or
  `dotbd_hr_hikvision_attendance_suite` to make this module work, that's a
  sign the merge boundary is wrong — raise it rather than patching around it
  silently.

## Definition of done

Work here is not done until:
1. The code/view/controller change is in place.
2. A fresh `-i` scratch-DB install passes with no tracebacks.
3. **The test suite passes** — `-u dotbd_hr_zkteco_hikvision --test-enable
   --test-tags /dotbd_hr_zkteco_hikvision`, currently 179 tests, 0 failures.
   A clean install proves much less than it looks like it does: the
   silently-discard-every-pushed-punch bug found in Phase 8 installed
   perfectly and only the tests caught it.
4. **The three merge audits in `tools/merge_audit/` report nothing new**
   beyond the deliberate leftovers their README lists.
5. TODO.md checkboxes are updated.
6. Any new challenge or design decision discovered along the way is added to
   PLAN.md, not left undocumented in a commit message only.

If the change touches vendor-specific behaviour, add a test to
`tests/test_vendor_dispatch.py` asserting **both** branches — that file
exists because a dispatcher exercised on one vendor is a dispatcher that
works for whichever vendor you tested last.
