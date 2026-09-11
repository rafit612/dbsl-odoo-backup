# Merge audit scripts

Three checks that answer "did the merge drop anything?" mechanically, rather
than by reading 5000-line files and hoping. Every one of them found a real
bug during the Phase 8 completion pass — see PLAN.md's Phase 8 update.

Run them from the module root. They take no arguments; the source module
paths are constants at the top of each file.

| Script | Finds |
| --- | --- |
| `file_diff.sh` | Files present in either source module and absent here. Found 44 unclaimed files after seven phases. |
| `model_diff.py` | Fields and methods present on a model in either source and absent from the merged copy. Found `device_tz_readable` + 8 Hikvision methods. |
| `class_attr_diff.py` | Plain class-level attributes (constants, dicts, aliases) — invisible to the field and method diffs. Found `_MINOR_EVENT_VERIFY_METHOD`, whose absence silently discarded every pushed punch. |

Expected leftovers, which are decisions rather than omissions:

* `device_attendance_ids` — deliberately split into
  `device_zk_attendance_ids` / `device_hik_attendance_ids`, because a
  relational field's comodel cannot vary per record.
* `hr.payslip` — not imported by design in all three modules (see
  `models/hr_payslip.py`'s docstring).
* `report.<source_module>.*` — report models renamed to this module's prefix.
* `attendance_map_views.xml`, `device_map_views.xml` — empty stubs in both
  sources; the real menus live in this module's own menu files.
* `dotbd_attendance_statement_pdf.xml` — a stale duplicate in both sources;
  the live template is inside `views/dotbd_attendance_statement_views.xml`.

Anything else they print needs a deliberate decision, not a silent omission.
