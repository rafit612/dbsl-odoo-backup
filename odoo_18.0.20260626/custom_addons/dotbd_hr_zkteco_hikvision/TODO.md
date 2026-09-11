# TODO.md — dotbd_hr_zkteco_hikvision

Live task list. Update this in the same change that does the work — a stale
TODO is worse than none. See [PLAN.md](PLAN.md) for why these are ordered
this way and [CLAUDE.md](CLAUDE.md) for the rules each task must follow.

Status key: `[ ]` not started · `[~]` in progress · `[x]` done · `[!]` blocked

## Phase 0 — scaffold (done)

- [x] `__manifest__.py`: name, version `19.0.0.1.0`, depends
      (`base_setup`, `hr_attendance`, `hr_holidays`), price left unset until
      Phase 9
- [x] `__init__.py`, `models/__init__.py`, `wizard/__init__.py`,
      `controllers/__init__.py`
- [x] `security/ir.model.access.csv` skeleton
- [x] `hooks.py` — **no self-conflict guard**, but DOES refuse to install
      alongside either standalone module (see decision below)
- [x] Decision made: this module blocks co-install with BOTH standalone
      modules. Phase 1 copies model files with their `_name` unchanged
      (that's the whole de-duplication strategy — same names, one owner),
      so this module collides with both standalone modules for the exact
      same reason they collide with each other. `hooks.py`
      `_check_no_conflicting_module` enforces this now.
- [x] Verified: fresh `-i` install of the empty scaffold (security groups +
      empty models) passes clean on a scratch DB.

## Phase 1 — de-duplicate the 36 shared models

Do payroll first (proven identical), then roster/anomaly, then the
device-log/daily-attendance base last since other models depend on them.

**Payroll batch — done, fresh-install verified (2026-07-31):**

- [x] `dotbd_employee_salary.py` — copied as-is (confirmed byte-identical)
- [x] `dotbd_festive_bonus.py` — copied as-is (confirmed byte-identical)
- [x] `dotbd_salary_template.py` — copied as-is (confirmed byte-identical)
- [x] `dotbd_payslip.py` — copied + repointed 21 `get_param()`/`env.ref()`
      module-qualified strings
- [x] `dotbd_salary_certificate.py` — copied + repointed 1 XML-ID string
      (and 2 more found in `views/dotbd_salary_certificate_views.xml`'s
      `report_name`/`report_file` fields — the grep of `.py` files alone
      would have missed these, see below)
- [x] `dotbd_monthly_statement.py` — copied + repointed 2 config-key strings
      (and 2 more in `views/dotbd_monthly_statement_views.xml` +
      `views/templates/dotbd_monthly_statement_pdf_template.xml`'s
      `report_name`/`report_file`/`t-call`, same lesson as above)
- [x] **Discovered mid-work, not in the original inventory**:
      `models/hr_employee.py` (an `hr.employee` extension) mixes
      payroll-relevant fields (`dotbd_payslip_count`, `dotbd_salary_*`,
      `device_id_num`, the weekend-day helpers used by payslip/monthly
      statement) with vendor-specific biometric enrollment actions (ZK:
      ADMS fingerprint enroll; Hikvision: ISAPI face/card/fingerprint —
      genuinely different code, not just a renamed field). Brought in a
      **trimmed payroll-only slice** now
      (`models/hr_employee.py` in this module); the enrollment actions
      defer to Phase 2/3 with the same vendor-dispatch pattern already
      planned for `biometric.device.details` — **this confirms that
      dispatch pattern needs to apply to `hr.employee` action methods too,
      not just the device model.** `device_id_num` got a vendor-neutral
      label ("Device User ID") instead of either source module's
      vendor-branded one, since this module serves both.
  - [ ] Phase 2/3 follow-up: bring in `late_check_in_count` /
        `dotbd_roster_count` / `dotbd_shift_template_id` fields and the ZK
        vs Hikvision enrollment action methods once their target models
        (`late.check.in`, `dotbd.roster.*`, `biometric.fp.template`,
        `adms.device.command` / `hikvision.*.wizard`) exist in this module.
- [x] Payroll wizard/report/view/data files brought in: `dotbd_payroll_data.xml`,
      `dotbd_bd_salary_templates.xml`, `dotbd_intl_salary_templates.xml`,
      `dotbd_salary_template_views.xml`, `dotbd_employee_salary_views.xml`,
      `dotbd_payslip_views.xml`, `dotbd_payslip_pdf_template.xml`,
      `dotbd_payslip_email_template.xml`, `dotbd_festive_bonus_data.xml`,
      `dotbd_festive_bonus_views.xml`, `dotbd_salary_certificate_sequence.xml`,
      `dotbd_salary_certificate_views.xml`,
      `dotbd_salary_certificate_pdf_template.xml`,
      `dotbd_monthly_statement_views.xml`,
      `dotbd_monthly_statement_pdf_template.xml`
- [x] `security/attendance_security.xml` brought in (groups + module
      category only, no `ir.rule` yet — those wait for their target models,
      see the file's own header comment) and 48 `ir.model.access.csv` rows
      for the payroll models
- [ ] **Deliberately NOT brought in yet**: `views/dotbd_payroll_menus.xml`
      — it references `action_dotbd_contract_wizard`,
      `action_dotbd_payslip_generator_wizard` and
      `action_dotbd_payroll_dashboard`, none of which exist in this module
      yet. Payroll models are installed and usable via Settings > Technical
      for now; menus land once those three dependencies do.
- [x] Fresh `-i` install verified clean on scratch DB `zkhik_p1` — 51
      modules loaded, no tracebacks, `ir_module_module` state `installed`.

**Second batch — done, fresh-install verified (2026-08-01):**

- [x] `dotbd_roster.py` (shift template/assignment/line, roster line, roster
      grid report) + `dotbd_roster_generate.py` (a separate wizard file the
      original inventory also missed — same blind spot as `hr_employee.py`:
      new files that don't show up when you only grep existing model lists).
      Repointed module strings, renamed report model to
      `report.dotbd_hr_zkteco_hikvision.report_roster_grid`, merged the
      `'zk_id'`/`'ZK ID'` Excel export column to generic `'device_id'`/
      `'Device ID'`.
- [x] `dotbd_attendance_statement.py` — repointed. View file
      (`dotbd_attendance_statement_views.xml`) NOT brought in yet — its
      `parent="...menu_dotbd_payroll_payslips"` lives in the deferred
      payroll menus file. Model is installed, not menu-reachable yet.
- [x] `dotbd_contract_wizard.py` — copied as-is (byte-identical)
- [x] `dotbd_review_report.py` — repointed, renamed report model to
      `report.dotbd_hr_zkteco_hikvision.report_review_history`. Recomputed
      the `template_id` budget: this module's name (25 chars) is actually
      *shorter* than both source modules', so the 20-char worry didn't
      apply here — good news, but recompute per-name, don't assume.
- [x] `attendance_summary_analysis.py` — repointed. Confirmed its SQL view
      only queries core `hr_attendance`, not any vendor table — safe.
- [x] `late_check_in.py` — repointed.
- [x] Shared constants extracted to new `models/dotbd_attendance_constants.py`
      (`ATTENDANCE_TYPE_SELECTION`, `PUNCH_TYPE_SELECTION` — confirmed
      byte-identical between both vendor machine-attendance files before
      extracting). Written specifically to unblock `daily_attendance.py`'s
      Python import once Phase 2/3 lands it.
- [x] Fresh `-i` install verified clean on scratch DB `zkhik_p1b`.

**Two new classes of install-time blocker discovered this pass — read before
continuing any phase:**

1. **Hard `Many2one`/`Many2many` fields to `biometric.device.details`.**
   Not a runtime risk like the `_build_device_map`/`_get_device_allowed_keys`
   methods (which only error if *called*) — Odoo validates `comodel_name`
   for every field at registry setup, so a field pointing at a model that
   doesn't exist yet crashes the *entire install*, immediately. Found in:
   `attendance_report_wizard.py`, `employee_attendance_sheet_wizard.py`
   (`device_ids`), `biometric_device_log.py` (`device_id`),
   `biometric_log_cleanup_wizard.py` (`device_id`),
   `attendance_download_wizard.py` (`device_id`). **All five are written,
   parse-checked, and sitting on disk in this module — but deliberately
   commented out of `models/__init__.py` / `wizard/__init__.py`** (see the
   NOTE blocks in both files). Bring all five back in the same change that
   lands Phase 2's `biometric.device.details`, and re-run a fresh install
   immediately after, since a working Python-syntax file is not the same as
   a working install.
2. **`_auto = False` SQL-view models that query raw table names.** Even
   worse than #1 — these run their `CREATE VIEW ... FROM <table>` inside
   `init()`, which executes automatically as part of module installation,
   so a wrong table name is a hard crash even though it *looks* like a
   normal read-only reporting model with no field-level red flags. Grepping
   `.py` files for `'biometric.device.details'` (the dotted ORM model
   string) is not enough — you must also grep for `biometric_device_details`
   (underscored, the literal SQL table name) to catch these. Found in:
   `daily_attendance.py` (already known, queries `zk_machine_attendance` /
   needs a UNION once Phase 3 lands both vendor tables) and
   `attendance_anomaly_analysis.py` (newly found — queries
   `biometric_device_details` directly, needs Phase 2). Both are commented
   out of `models/__init__.py`, both on disk, both need the same
   "bring back + fresh-install immediately" treatment.

**Practical fallout: Phase 2 (`biometric.device.details`) is a much harder
blocking dependency than originally scoped.** It isn't just "the device
form's own features wait for it" — SIX other files across Phase 1 are
sitting half-finished specifically because of it. Prioritize Phase 2 next;
do not start Phase 3 (vendor device layer) before it, since `daily_attendance.py`
needs *both* Phase 2 and Phase 3 to fully resolve.

**Still to do in Phase 1 (not started, no known blockers found yet — but
re-verify before assuming, given the two lessons above):**

- [ ] `views/dotbd_payroll_menus.xml` — once `dotbd_contract_wizard.py`'s
      action, the payslip generator wizard, and the payroll dashboard land
      (contract wizard model IS in this module now, just needs the other two
      before the shared menu file is safe to bring in)
- [ ] Re-check `data/hr_leave_type_default_codes.xml` and
      `data/ir_cron_biometric.xml` — skipped so far as out of scope for this
      batch, revisit when their target areas are built out

## Phase 2 — `biometric.device.details` unified model (done, fresh-install verified 2026-08-01)

**Scope note before reading this section:** the original Phase 2 plan
(below, kept for the record) assumed this would be a modest field-merge.
Actually reading both source files found 5324 (ZK) + 4168 (Hikvision) lines,
~250 combined methods, ~4000 diff lines — the real pyzk/ADMS and ISAPI/Push
transport code lives directly in this model, not in separate files. A full
line-by-line merge of that scale in one pass was judged too risky to do
correctly and test properly, so Phase 2 was rescoped to what actually
unblocks the rest of the codebase — see PLAN.md's "Update, found during
Phase 1 implementation" section for the reasoning.

**What landed:**
- [x] `vendor` Selection field (`zk` / `hikvision`), required, default `zk`
- [x] Full field schema: 57 fields byte-identical between both source
      models (shared as-is), 9 fields that shared a name but differed in
      wording/default/groups (merged with vendor-neutral wording,
      `groups=` repointed to `dotbd_hr_zkteco_hikvision.group_attendance_manager`),
      37 ZK-only fields (ADMS, LCD/audio, live capture, pyzk status),
      53 Hikvision-only fields (ISAPI, Push, door control, capability
      detection, timezone drift detection) — all confirmed to have zero
      Phase-3 model dependencies via AST-based extraction before copying.
- [x] `connection_mode` merged as a 4-way superset:
      `direct` / `adms` (ZK) / `push` (Hikvision) / `hybrid` — matches what
      `attendance_download_wizard.py` already assumed.
- [x] `device_attendance_ids` (One2many to the vendor-specific attendance
      model) dropped — a relational field's `comodel_name` can't be
      conditionally set at runtime, so this genuinely has to wait for
      Phase 3. `device_attendance_count` (Integer) covers the same need
      with a defensive `'model_name' in self.env` guard instead.
      `log_raw_count` dropped for the same reason.
- [x] Compute methods: merged `_compute_device_status` and
      `_compute_connectivity_warning` into single vendor-dispatched
      implementations (the two source versions were structurally
      identical, just reading `adms_status`/`pyzk_status` vs
      `push_status`/`isapi_status`); merged `_get_device_timezone`
      (wording-only diff); brought in `_detect_reachable_base_url` /
      `_detect_lan_ip` (Hikvision's more capable versions, standardized for
      both vendors' server-URL computes via a new shared
      `_split_server_url` helper); all other computes kept vendor-specific
      but ported as-is where safe, or given a defensive `in self.env` guard
      where they touch a still-missing Phase-3 model
      (`_compute_device_attendance_count`, `_compute_adms_command_count`,
      `_compute_live_events_today`).
- [x] Security: `security/ir.model.access.csv` rows for
      `biometric.device.details` added.
- [x] **Unblocked the six Phase-1 stragglers** (see Phase 1's blocker
      note above) — `employee_attendance_sheet_wizard.py`,
      `attendance_report_wizard.py`, `biometric_device_log.py`,
      `biometric_log_cleanup_wizard.py`, `attendance_download_wizard.py`,
      `attendance_anomaly_analysis.py` are all imported and installed now.
      Their view files are back in the manifest too, except the three that
      have their OWN separate menu-parent blocker (see Phase 1 section).
- [x] Fresh `-i` install verified clean on scratch DB `zkhik_p2` — only
      harmless warnings (ADMS/Push field pairs sharing generic labels like
      "Pending Activation"; cosmetic, not a bug — worth relabeling in
      Phase 5 when the device form makes each vendor's fields visible on
      separate tabs, not before).

**What did NOT land in Phase 2 — this became the Phase 3 scope below,
generated by diffing method names between both source files and this new
merged file (not hand-written, so treat it as accurate):**

*69 methods with the same name in both vendors — need a dispatcher +
`_zk_<name>`/`_hik_<name>` pair each, same pattern as
`_compute_device_status` above:*

`_auto_close_stale_per_day`, `_auto_close_stale_shift`, `_auto_sync_time`,
`_calendar_night_window`, `_close_open_before`,
`_close_open_record_at_shift_end`, `_compute_expected_device_time`,
`_create_orphan_checkout_record`, `_definite_night_window`,
`_employee_has_own_schedule`, `_find_last_real_punch`, `_flag_attendance`,
`_get_auto_close_offset`, `_get_day_boundaries_utc`,
`_get_definite_shift_window`, `_get_device_password`,
`_get_employee_resource_calendar`, `_get_employee_shift_window`,
`_get_overtime_grace_hours`, `_get_roster_window`,
`_guess_check_in_for_orphan_checkout`, `_is_auto_close_enabled`,
`_is_download_running`, `_is_duplicate_punch`, `_is_hr_review_enabled`,
`_is_night_per_day_enabled`, `_is_no_schedule_flag_enabled`,
`_is_off_schedule_flag_enabled`, `_is_roster_enabled`,
`_is_suspect_direction_enabled`, `_is_within_same_shift`,
`_make_download_attachment`, `_maybe_flag_no_schedule`,
`_maybe_flag_off_schedule`, `_maybe_flag_suspect_direction`,
`_perday_group_boundaries`, `_process_attendance_from_list`,
`_process_auto_attendance`, `_process_auto_per_day_attendance`,
`_process_traditional_attendance`,
`_process_traditional_per_day_attendance`, `_punch_begins_new_shift`,
`_punch_is_overtime_checkout`, `_raw_punch_type_at`, `_roster_tz`,
`_set_download_flag`, `_suggest_timezone_if_mismatch`,
`_sync_roster_calendars`, `action_activate_device`,
`action_check_server_ports`, `action_download_all`,
**`action_download_attendance`** (the one `attendance_download_wizard.py`
directly calls — prioritize this one),
`action_download_attendance_background`, `action_download_current_month`,
`action_download_current_week`, `action_download_today`,
`action_download_with_progress`, `action_import_employees_from_device`,
`action_restart_device`, `action_set_timezone`,
`action_sync_users_to_device`, `action_test_connection`,
`action_unlock_door`, `action_view_attendance_records`,
`action_view_device_logs`, `action_view_operation_logs`,
`cron_auto_close_stale_attendance`, `cron_download`,
`cron_refresh_device_info`

*35 ZK-only methods (ADMS transport, pyzk, LCD/audio, live capture,
fingerprint templates) — port as-is, no dispatch needed:*

`_display_attendance_lcd_message`, `_live_capture_worker`,
`_play_attendance_audio`, `_process_live_attendance_with_env`,
`_safe_get_attendance`, `_send_live_event_notification`,
`_send_live_event_notification_with_env`, `_send_storage_alert`,
`action_adms_enroll_fingerprint`, `action_adms_reboot`,
`action_adms_sync_users`, `action_bulk_download_templates`,
`action_bulk_upload_templates`, `action_clear_lcd`,
`action_download_adms_for_device`, `action_download_templates`,
`action_get_lock_state`, `action_open_transfer_wizard`,
`action_pull_templates_to_db`, `action_refresh_device_info`,
`action_reset_adms_stamps`, `action_reset_live_capture`,
`action_start_live_capture`, `action_stop_live_capture`,
`action_test_lcd`, `action_test_voice`, `action_upload_adms_for_device`,
`action_upload_templates_to_device`, `action_verify_employee_biometric`,
`action_view_adms_commands`, `action_view_enrolled_users`,
`action_view_fp_templates`, `action_view_live_capture_logs`,
`device_connect`, `log_adms_handshake`

*20 Hikvision-only methods (ISAPI transport, push event handling,
capability/timezone detection) — port as-is, no dispatch needed:*

`_auto_provision_employee`, `_detect_capabilities`,
`_detect_device_timezone`, `_download_attendance_isapi`, `_get_isapi`,
`_ingest_punch`, `_isapi_download_window`, `_isapi_fetch_punches`,
`_isapi_punch_type`, `_note_direction_support`, `_onchange_use_https`,
`_posix_tz_string`, `_record_isapi_result`, `_register_push_event`,
`_resolve_attendance_mode`, `_verify_method_from_event`,
`action_check_push_config`, `action_configure_push`,
`action_view_push_logs`, `log_push_handshake`

**Also still needed for Phase 3, beyond the method list above — ALL DONE,
see the "Phase 3 — landed" section below for how each was resolved.**

---

## Phase 2 — `biometric.device.details` redesign (original plan, superseded by the rescoped section above — kept for historical context)

- [x] Add `vendor` Selection field (`zk` / `hikvision`), required
- [x] Bring in ZK's field set unchanged (ADMS block, LCD/audio, live capture)
- [x] Bring in Hikvision's field set unchanged (push/ISAPI block, door/lock,
      location/geofence)
- [x] Split every vendor-differing method (`action_test_connection`,
      attendance-download cron logic, user CRUD helpers,
      `_get_isapi()`/pyzk connection helpers) on `self.vendor` — done in
      Phase 3, see below (not literally "on self.vendor" for every method —
      see the classification table, most needed only a repoint or small
      inline branch, not a full split)
- [ ] Write a test that instantiates one ZK-vendor and one Hikvision-vendor
      device and exercises every dispatched method for both — a manual
      smoke test did this for the read-only/connectivity-attempt paths
      (see Phase 3 below); a proper automated test suite is still open,
      tracked as a Phase 8 item

## Phase 3 — vendor-specific device layer (done, fresh-install + smoke-test verified 2026-08-01)

Full scope: bring in the raw attendance/command models, then port every one
of the ~250 action/cron/transport methods identified as missing at the end
of Phase 2, into `biometric_device_details.py`.

**Data models landed (no collisions, ported unchanged):**
- [x] `models/zk_machine_attendance.py` (`zk.machine.attendance`) — selection
      lists now import from `dotbd_attendance_constants.py` instead of
      defining their own copy (both source files were confirmed
      byte-identical there back in Phase 1).
- [x] `models/hikvision_machine_attendance.py`
      (`hikvision.machine.attendance`) — same constants-import treatment.
- [x] `models/hikvision_isapi.py` (`HikvisionISAPI` client + exception
      classes) — pure client code, zero module-qualified strings, copied
      unchanged.
- [x] `models/adms_device_command.py` (`adms.device.command`,
      `biometric.fp.template`) — ZK-only, byte-identical to source, copied
      unchanged. Unblocks `_compute_adms_command_count`.
- [x] `models/daily_attendance.py` — the deferred SQL view. Now a UNION ALL
      of `zk_machine_attendance` and `hikvision_machine_attendance` before
      the per-day grouping (previously it read one vendor's table only).
      The `id` column is synthesized as `id*2` (ZK) / `id*2+1` (Hikvision)
      before the union — the two source tables have independent, colliding
      primary-key sequences, and a naive UNION would silently alias rows
      from different tables under the same view `id`, corrupting grouping
      and detail-record navigation without ever raising an error. Caught by
      thinking through the view's correctness, not by a crash.
- [x] `security/ir.model.access.csv`: 20 new rows for the five models above.

**Method-porting layer landed, in `models/biometric_device_details.py`:**

The 69 same-named methods identified at the end of Phase 2 were classified
by AST-diffing both source files (see the module's own docstring for the
summary), not by eyeballing:
- [x] 36 byte-identical (zero vendor dependency) — copied once each.
- [x] 13 differed only in an `ir.config_parameter` key's module prefix —
      merged once, repointed to `dotbd_hr_zkteco_hikvision.*` per CLAUDE.md
      rule #2.
- [x] 13 differed only in a vendor-specific model/field name or cosmetic
      wording (e.g. `zk.machine.attendance` vs `hikvision.machine.attendance`,
      `adms_auto_registered` vs `push_auto_registered`) — merged into one
      method with a small inline `self.vendor` branch, same pattern as the
      pre-existing `_compute_device_status`. A new `_raw_attendance_model()`
      helper centralizes the "which raw table does this device use" lookup
      that several of these needed.
- [x] 7 were genuinely different transport code (pyzk/TCP vs ISAPI/HTTP) —
      kept as a dispatcher + `_zk_<name>`/`_hik_<name>` pair, ported
      verbatim: `action_download_attendance`, `action_test_connection`,
      `action_restart_device`, `action_set_timezone`,
      `action_sync_users_to_device`, `action_unlock_door`,
      `action_import_employees_from_device`.
- [x] 35 ZK-only methods (ADMS transport, pyzk, LCD/audio, live capture,
      fingerprint templates) ported as-is.
- [x] 20 Hikvision-only methods (ISAPI transport, push handling,
      capability/timezone detection) ported as-is.
- [x] `device_zk_attendance_ids` / `device_hik_attendance_ids` (two
      vendor-specific One2many fields, replacing the single
      `device_attendance_ids` dropped in Phase 2 — a relational field's
      comodel can't vary per record) and `log_raw_count` (folded into
      `_compute_log_summary`, dispatched via `_raw_attendance_model()`) —
      both re-enabled now that the vendor attendance models exist.
- [x] Top-of-file imports updated to match what the ported code actually
      needs: `base64`, `bisect`, `json`, `Markup`, `threading`, `time as
      _time`, `defaultdict`, `urlparse`, `UserError`/`ValidationError`,
      `odoo_registry`, `SUPERUSER_ID`, the `ZK`/`const` pyzk import (with the
      same graceful-fallback try/except as the ZK source module), and the
      five `Hikvision*` exception/client classes.
- [x] Confirmed neither vendor's transport code references any model name
      that got renamed during Phase 1 de-duplication — checked via
      `python -m pyflakes` (zero `F821` undefined-name errors across every
      file in `models/`), not just by reading.

**Verification:**
- [x] Fresh `-i` install verified clean on scratch DB `zkhik_p3` — only the
      same harmless duplicate-label warnings already noted in Phase 2 (ADMS
      vs Push field pairs sharing generic labels; Phase 5 cleanup item).
- [x] Manual smoke test via `odoo shell`: created one `vendor='zk'` and one
      `vendor='hikvision'` device (fake IPs, no real hardware), then called
      `_compute_device_status`, `action_view_attendance_records` (confirmed
      `res_model` differs correctly per vendor: `zk.machine.attendance` vs
      `hikvision.machine.attendance`), `action_download_with_progress`,
      `cron_download`, and `cron_refresh_device_info`. All ran without a
      Python error; the only failures were the *expected* "cannot reach
      fake IP" connection errors — and critically, the ZK device's error
      came from a pyzk TCP attempt while the Hikvision device's came from an
      ISAPI HTTP request, proving the dispatcher is really routing to
      different transport code per vendor, not just returning early.

**Deliberately still open (see the module docstring for why each is safe to
leave for now):**
- [ ] `port_number` still defaults to 4370 (ZK's default) regardless of
      vendor — flagged as a PHASE 5 TODO back in Phase 2, confirmed still
      true by this session's smoke test (the Hikvision device's ISAPI probe
      tried port 4370 instead of 80). Fix alongside the device form's
      `onchange('vendor')` in Phase 5.
- [x] **Closed 2026-08-01**: `action_import_employees_from_device` creates
      records in `zk.import.users.wizard` / `hikvision.import.users.wizard`
      — brought both in (`.py` + `.xml`, copied unchanged, no module-qualified
      strings), plus their `.line` sub-models (Hikvision's carries 3 extra
      `has_face`/`has_fingerprint`/`has_card` booleans the ZK one doesn't,
      matching what `action_import_employees_from_device` actually populates
      per vendor). 8 new `ir.model.access.csv` rows. Smoke-tested via shell:
      created a wizard line for each vendor, ran `action_import_selected()`,
      confirmed the `hr.employee` record was actually created with the
      right `device_id_num`.
- [ ] Relabel the 8 ADMS/Push field pairs that currently share identical
      `string=` labels (cosmetic warning, noted since Phase 2) once the
      device form view (Phase 5) puts them on separate vendor-only tabs.
- [ ] Automated test suite exercising both vendor branches of every
      dispatched method (Phase 2's original test-writing item, still open;
      the smoke test above covers the connectivity-attempt paths only).

## Phase 4 — transfer wizards (done, fresh-install + smoke-test verified 2026-08-01)

- [x] `dotbd.biometric.transfer.wizard` (+ `dotbd.biometric.transfer.conflict`)
      — copied unchanged, added `domain=[('vendor', '=', 'zk')]` to both
      `source_device_id` and `target_device_id`.
- [x] `hikvision.biometric.transfer.wizard` — copied unchanged, added
      `('vendor', '=', 'hikvision')` alongside the pre-existing
      `('connection_mode', '!=', 'push')` domain on both device fields.
- [x] **Found a real gap while testing, not just following the plan**:
      `fields.Many2one(domain=...)` is UI-only in Odoo — it is never
      enforced server-side on `create()`/`write()`. CLAUDE.md rule #4 says
      "no cross-vendor transfer, ever," so a domain alone doesn't actually
      deliver that guarantee; a cross-vendor pair could still reach either
      wizard via server-side code (e.g. an API call, an automated action) and
      bypass the UI restriction entirely. Added a real
      `@api.constrains('source_device_id', 'target_device_id')` /
      `_check_same_vendor` to both wizard classes, verified by shell test to
      actually raise `ValidationError` on a cross-vendor pair.
- [x] View files brought in with the same domain added to the form fields;
      the ZK view's `<menuitem>` (parent `biometric_device_details_menu`,
      which doesn't exist until Phase 5) deliberately dropped, same pattern
      as every other Phase-5-blocked menu in this module — the
      `ir.actions.act_window` record is still there and reachable via
      Settings > Technical, and via `action_open_transfer_wizard`'s button
      once Phase 5 adds it to the device form.
- [x] Fresh `-i` install verified clean on scratch DB `zkhik_p4`.
- [x] Manual smoke test via `odoo shell`: created 2 ZK + 2 Hikvision test
      devices, created a same-vendor `dotbd.biometric.transfer.wizard` (OK),
      attempted a cross-vendor one (source=ZK, target=Hikvision) and
      confirmed it raises `ValidationError`, created a same-vendor
      `hikvision.biometric.transfer.wizard` (OK), and called
      `action_open_transfer_wizard()` on a ZK device to confirm it opens the
      ZK wizard pre-filled with the correct `default_source_device_id`.
- [ ] Neither source module had an actual automated test suite for the
      transfer wizards (no `tcp_test.py`/`hik_transfer_test.py` found in
      either — the plan's assumption was wrong) — nothing to re-run. The
      manual smoke test above is what exists; an automated suite is still a
      Phase 8 open item, same as the rest of the vendor-dispatch layer.

## Phase 5 — device form view (done, fresh-install + smoke-test verified 2026-08-01)

Both source modules' `biometric_device_details_views.xml` were ~1480 lines
each. Rather than a pixel-perfect union of every decorative element in both,
pages were classified the same honest way the model layer was in Phases 2-3:
identical content → one shared page; genuinely different content (ADMS vs
Push/ISAPI setup) → two vendor-gated pages. See the new file's own top
comment.

- [x] `views/biometric_device_details_views.xml` — form, list, search views,
      one `ir.actions.act_window`, and menus, replacing the two ~1480-line
      source files with one ~640-line merged file:
  - [x] Header buttons: shared ones (download group, test connection, set
        timezone, restart, archive/activate) show for both vendors; ZK-only
        (live capture, ADMS enroll/sync/reboot) and Hikvision-only (configure
        push, check push settings) gated on `vendor`.
  - [x] Smart button box: shared (Status, Operation Logs, Download Logs,
        Attendance Records, Users Enrolled) + vendor-specific (ZK: Live
        Capture Logs, Events Today, ADMS Commands, Stored Biometrics;
        Hikvision: Push Logs).
  - [x] Identity header + metric tiles: one shared version (both source
        versions were structurally identical), with a vendor badge added.
  - [x] **Two** `Configuration` pages, `invisible="vendor != 'zk'"` /
        `'hikvision'` — ADMS and Push/ISAPI setup are different enough
        (different fields entirely) that merging them into one page with
        inline branches would have been harder to read and easier to get
        wrong than two pages.
  - [x] `Device Information`, `Capacity & Health`, `Location & Map` — one
        shared page each (fields were identical or Hikvision-only fields
        wrapped `invisible="vendor != 'hikvision'"` inside the shared page).
  - [x] `Live Monitoring`, `Messages & Audio` — ZK-only pages, unchanged,
        `invisible="vendor != 'zk'"`.
  - [x] `Door Control` — one shared page (`action_unlock_door` is one of the
        7 true-dispatch methods from Phase 3); `action_get_lock_state`
        (ZK-only) gated separately inside it.
  - [x] `Users` — one page, two vendor-gated blocks. Added an
        `action_import_employees_from_device` button for **both** vendors
        (the original ZK view never exposed this button even though the ZK
        model has always had the method — confirmed it's one of Phase 3's 7
        dispatch pairs, so it works for ZK too; this was a gap in the
        original ZK view, now fixed in the merged one). Each vendor's "Copy
        Users to Another Device" button opens its own wizard, per-vendor
        beta/compatibility text carried over unchanged.
  - [x] List view: added a `vendor` badge column; combined `decoration-danger`
        checks both `adms_pending_activation` and `push_pending_activation`.
  - [x] Search view: added `filter_vendor_zk`/`filter_vendor_hik` and
        `group_by_vendor`; combined `filter_pending_activation` into one
        two-branch domain (`'|' '&' adms... '&' push...`).
  - [x] Menus: one `menu_biometric_device_root` ("Biometric Devices"), with
        Devices, both transfer wizards, and Device Logs underneath — replaces
        both source modules' separate "ZKTeco Devices"/"Hikvision Devices"
        root menus.
  - [x] **Deliberately dropped**: the kanban "Device Health Dashboard" view
        and its menu — it was already commented out (unused) in both source
        modules' own menu files, so nothing regressed.
- [x] `views/biometric_device_log_views.xml` — confirmed byte-identical
      between both source modules, copied unchanged. Depends on
      `menu_biometric_device_root`, defined above it in the manifest.
- [x] **Found and fixed a real gap while building this, not just following
      the plan**: `connection_mode` is one Selection field with all 4 options
      (`direct`/`adms`/`push`/`hybrid`) on every record regardless of
      vendor — Odoo Selection widgets can't be domain-filtered per record
      the way Many2one fields can (tried it, `domain=` on a Selection field
      is invalid), so the radio buttons on both vendor's Configuration pages
      show all 4 options. A user could pick `push` on a ZK device with
      nothing stopping them. Added
      `@api.constrains('vendor', 'connection_mode')` /
      `_check_connection_mode_matches_vendor` to
      `biometric_device_details.py` to reject the mismatch server-side.
      Verified via shell: writing `connection_mode='push'` to a ZK device
      and `'adms'` to a Hikvision device both raise `ValidationError`.
- [x] **`port_number` vendor default, closed** (flagged since Phase 2):
      added `@api.onchange('vendor')` / `_onchange_vendor_port_number` —
      only touches the field when it's still at either vendor's own default
      (so a manually-set custom port like 443 survives switching vendor by
      mistake and back). Verified via shell: `vendor='zk'` → 4370,
      `vendor='hikvision'` → 80.
- [x] Fresh `-i` install verified clean on scratch DB `zkhik_p5` — only the
      same harmless warnings already noted in Phases 2-4.
- [x] Manual smoke test via `odoo shell`: created one device per vendor,
      called `get_view()` for the form (both vendors), list, and search
      views to force real view-arch validation (not just install-time XML
      parsing — this is what actually catches a bad field ref or unbalanced
      tag), confirmed the `port_number` onchange picks the right default per
      vendor, and confirmed the new cross-vendor `connection_mode` guard
      raises `ValidationError` for both vendors.
- [ ] Not done: `attendance_report_wizard_views.xml` and
      `dotbd_attendance_statement_views.xml` are still menu-less (see the
      manifest's own NOTE) — `attendance_report_wizard_views.xml`'s parent
      menu id needs repointing to `menu_biometric_device_root` first, and
      the statement view's parent lives in the still-deferred payroll menus
      file. Neither blocks anything else; revisit opportunistically.

## Phase 6 — controllers (done, fresh-install + smoke-test verified 2026-08-01)

- [x] Merged `attendance_main_dashboard.py` (`/attendance/export/status`,
      `/attendance/main/dashboard/filters`, `/attendance/main/dashboard/data`),
      `payroll_dashboard.py` (`/payroll/dashboard/filters`,
      `/payroll/dashboard/data`), `attendance_anomaly_dashboard.py`
      (`/attendance/anomaly/dashboard`, `/attendance/anomaly/dashboard/data`)
      into single vendor-agnostic implementations — these were true route
      collisions (identical paths in both source modules), confirmed by
      grepping `@http.route` in both before touching anything. Diffs were
      mechanical: `ir.config_parameter` key prefixes (repointed to
      `dotbd_hr_zkteco_hikvision.*`), and three raw
      `FROM zk_machine_attendance` SQL queries in
      `attendance_main_dashboard.py` — switched to `FROM daily_attendance`
      (the Phase 3 UNION view) instead of hand-writing a second UNION,
      since the columns needed (`employee_id`, `device_id`, `punching_time`)
      are already exactly what that view exposes.
- [x] Kept `adms_controller.py` (`/iclock/*`, `/db/<db>/iclock/*`, ZKTeco
      ADMS push) and `hikvision_event_controller.py` (`/hikvision/event*`,
      Hikvision push) vendor-only, unchanged except repointing each file's
      absolute cross-module Python import
      (`from odoo.addons.dotbd_hr_zk_attendance_suite.models.zk_machine_attendance
      import ZkMachineAttendance`, same pattern for Hikvision's
      `hikvision_isapi` import) to `dotbd_hr_zkteco_hikvision`.
- [x] Confirmed no duplicate-route error at module load (fresh `-i` install
      on scratch DB `zkhik_p6` — this fails loudly if it happens, and it
      didn't), then double-checked properly via `odoo shell`:
      `env['ir.http'].routing_map()` was queried directly and every one of
      the 13 expected paths (merged + both vendor-only sets) was confirmed
      present with no exception — actual verification, not just an absence
      of a crash.
- [x] **Found and closed a real gap while merging the controllers, not
      part of the original Phase 6 scope**: both `attendance_main_dashboard.py`
      and `attendance_anomaly_dashboard.py` reference fields
      (`zk_punch_count`, `late_check_in_id`, `attendance_source`, etc.) from
      an `hr.attendance` extension model (`models/hr_attendance.py`, 809
      lines — late check-in tracking, tolerance, HR review/flag workflow,
      auto-close, review digest email) that **no earlier phase had ever
      ported**, even though `late_check_in.py` (Phase 1) and these
      controllers both depend on it. Brought it in: `zk_punch_ids`/
      `hikvision_punch_ids` kept side by side (unrenamed — other code
      already depends on `zk_punch_count` by name) as two separate O2M
      fields to each vendor's raw-punch model (a relational field's comodel
      can't vary per record, same reasoning as Phase 3's
      `device_zk_attendance_ids`/`device_hik_attendance_ids`); the one
      genuinely vendor-branded piece (`_compute_attendance_source_icon`'s
      "🔐 ZK Device" badge) was generalized to "🔐 Biometric Device" since a
      badge can't tell which vendor without checking both O2M fields for a
      one-word label; ~15 config-key strings repointed. Smoke-tested via
      shell: created an `hr.attendance` record, confirmed
      `zk_punch_count`/`hikvision_punch_count`/`attendance_source`/
      `attendance_source_icon`/`checkin_distance` all compute without error.
- [ ] **Deliberately NOT brought in yet**: `device_map.py` (Leaflet-based
      device/attendance map, `/zkteco/device/map` + 3 more routes in the ZK
      module). Its actual code is already 100% vendor-agnostic — the only
      differences between the two source copies were the URL prefix, one
      group-check string, and a QWeb template ref, so unlike the three
      dashboards above it will merge into **one controller under new
      vendor-neutral routes**, not stay split. Not landed now because its
      QWeb template hard-codes the old ZK module's static asset path
      (`/dotbd_hr_zk_attendance_suite/static/src/lib/leaflet/leaflet.js`) —
      bringing in the controller without also vendoring Leaflet's JS/CSS
      into this module would ship a map page with a 404'ing map. Belongs
      with Phase 7 (frontend assets), where Leaflet is already a planned
      item — land both together.

## Phase 7 — frontend assets (done, fresh-install + live-request verified 2026-08-01)

- [x] `attendance_dashboard` (js/xml/scss) and `payroll_dashboard` (js/xml/scss)
      copied unchanged except the module-qualified `t-name`/`static template`
      strings (2 lines each in the `.js`/`.xml` pair — the `.scss` files were
      already byte-identical between both source modules, no vendor branding
      at all). Both OWL components self-register client-action tags
      (`attendance_main_dashboard`, `dotbd_payroll_dashboard`) that are
      generic strings, not module-qualified — no collision risk even if
      Odoo's JS registry were ever shared, though the `pre_init_hook` guard
      means that can't happen anyway.
- [x] `list_view_scroll_fix.css` — confirmed byte-identical, copied unchanged.
- [x] Vendored Leaflet lib (`static/src/lib/leaflet/`: `leaflet.js`,
      `leaflet.css`, 5 marker/layer images) — copied unchanged.
- [x] `'assets': {'web.assets_backend': [...]}` added to the manifest,
      7 entries matching both source modules' bundles exactly.
- [x] **Found and closed real gaps while wiring the dashboards, not part of
      the original Phase 7 scope**:
  - `attendance_dashboard.js`'s "Review" button calls
    `doAction("...action_hr_attendance_review")` — that action (plus the
    "Attendance Review" and "Open Attendance" list/search/form views and
    menus for the Phase 6 `hr_attendance.py` HR-review workflow) had never
    been ported in any phase. Brought in `views/hr_attendance_views.xml`
    (301 lines, byte-identical business logic between both source modules
    — only a view-record `name` field and one filter label, "ZK Device" →
    "Biometric Device", differed).
  - The two dashboards' own client-action + menu records
    (`attendance_main_dashboard_views.xml`, `dotbd_payroll_dashboard_views.xml`)
    were missing too — without them the OWL components have no
    `ir.actions.client` record to be loaded by, so nothing in the UI could
    have opened either dashboard even with the JS/XML/SCSS in place. Both
    confirmed byte-identical between source modules, copied unchanged.
- [x] `device_map.py` landed alongside Leaflet as planned in Phase 6's
      deferral note — merged into **one** controller under new
      vendor-neutral routes (`/biometric/device/map(/data)`,
      `/biometric/attendance/map(/data)`) rather than staying split, since
      its actual logic was already 100% vendor-agnostic in both source
      copies (only the URL prefix, one group-check string, and the QWeb
      template ref differed). `views/templates/device_map_template.xml`
      brought in with the hard-coded Leaflet asset path, the redirect URL,
      and the "ZK ID" label repointed. Added `action_attendance_map` +
      `menu_attendance_map` (parent `menu_biometric_device_root`) directly
      in `biometric_device_details_views.xml` next to the transfer-wizard
      menus — the source modules' own `device_map_views.xml` /
      `attendance_map_views.xml` files turned out to be empty stubs (the
      real menu lived in a not-yet-ported `biometric_device_attendance_menus.xml`
      that also defines two unrelated raw-punch-log menu items still
      deferred — see below).
- [x] Fresh `-i` install verified clean on scratch DB `zkhik_p7`.
- [x] **Live-request verification, not just install** — started the actual
      Odoo HTTP server against the scratch DB, logged in over `curl` with a
      real session cookie, and:
  - Confirmed `env['ir.qweb']._get_asset_content('web.assets_backend')`
    lists all 3 new JS/SCSS files under the new module's static path, and
    that `AssetsBundle(...).js()` / `.css()` both compile without raising —
    this is what actually catches an SCSS/JS syntax error, not just an
    install-time XML check.
  - `GET /biometric/attendance/map` (authenticated) returned a real `200`
    with `dotbd_hr_zkteco_hikvision/static/src/lib/leaflet/leaflet.js` in
    the response body — confirming the QWeb template renders successfully
    under a real HTTP request (a `MockRequest`-free shell-only render
    attempt was tried first and correctly failed on `web.layout`'s
    `request.csrf_token()`, which needs a real request context — not a bug,
    just the wrong test method, corrected by using an actual authenticated
    request instead).
  - Fetched the vendored Leaflet JS/CSS and the dashboard JS directly by
    URL — both `200`.
- [ ] **Deliberately NOT brought in**: `views/biometric_device_attendance_menus.xml`
      (source module's real map-menu location) was not copied wholesale —
      it also defines `daily_attendance_menu` (needs `daily_attendance_views.xml`,
      not ported) and `menu_zk_machine_attendance` (needs
      `zk_machine_attendance_views.xml`, not ported — a raw-punch-log list
      view). Only the map action/menu were hand-extracted and re-homed
      under this module's own Phase 5 menu structure. The two raw-punch-log
      views remain a real, separate backlog item — both models are
      installed and usable via Settings > Technical.

## Phase 8 — completion pass + test suite (done, fresh-install + full test run verified 2026-08-21)

**The gap this phase actually found.** Phases 1-7 were each scoped from what
the phase was *about*. Running a basename-level diff of every `.py`/`.xml`/
`.csv` in both source modules against this one turned up **44 files that no
phase had ever claimed** — not stragglers of a known area, whole features:
the settings layer, the employee form, six vendor wizards, the raw-punch and
ADMS-command views, the cron jobs, and both sources' entire test suites.
Nothing in Phases 1-7 was wrong; the phases just never asked "what is left
over?" as a mechanical question. **Do that diff before declaring any merge
complete** — it costs one command and it is the only check that finds a
feature nobody remembered to miss.

**Batch A — core-model extensions, settings, cron, payroll menus:**

- [x] `models/hr_employee_public.py`, `hr_leave_type.py`,
      `res_config_settings.py` (all ~60 `dotbd_hr_zkteco_hikvision.*` config
      keys the already-ported models/controllers read), `res_users.py`,
      `ir_ui_menu.py` (payroll-menu visibility), `dotbd_payslip_wizard.py`
      — de-duplicated single copies, module strings repointed.
      `device_id_num`'s label de-branded ("ZK Device User ID"/"Hikvision
      Device User ID" → "Device User ID").
- [x] `data/ir_cron_biometric.xml` — the ZKTeco superset (5 jobs; the extra
      one is the ADMS stale-command sweeper, a no-op on a Hikvision-only
      site). Every job targets a vendor-dispatching method, so one file
      serves both vendors. `data/hr_leave_type_default_codes.xml`.
- [x] `views/res_config_settings_views.xml`, `res_users_views.xml`,
      `hr_leave_type_views.xml`, `dotbd_payslip_wizard_views.xml`.
- [x] `views/dotbd_payroll_menus.xml` — the Phase 1 blocker is closed: all
      nine actions it references now exist. `dotbd_attendance_statement_views.xml`
      and `attendance_report_wizard_views.xml` (parent repointed from the
      ZK-only `biometric_device_details_menu` to `menu_biometric_device_root`)
      landed with it, closing the last three Phase 1/5 backlog items.
- [x] 2 new `ir.model.access.csv` rows for `dotbd.payslip.generator.wizard`.

**Batch B — the six vendor wizards that already-ported code called:**

- [x] ZKTeco: `biometric_template_wizard.py`, `bulk_template_wizard.py`,
      `adms_template_wizard.py` (+ views). **These were not optional**: the
      Phase 5 device form's template download/upload buttons create records
      in all three, so every one of those buttons raised `KeyError` at click
      time. Each got `domain=[('vendor','=','zk')]` on its device picker,
      and `bulk.template.wizard` a real `@api.constrains` — a fingerprint
      template file is ZKTeco data a Hikvision terminal cannot store.
- [x] Hikvision: `hikvision_card_enroll_wizard.py`,
      `hikvision_face_upload_wizard.py`, `hikvision_push_config_wizard.py`
      (+ views), each with `('vendor','=','hikvision')` and, on the push
      wizard, a matching `@api.constrains`.
- [x] 10 new `ir.model.access.csv` rows.
- [x] `tools/configure_push.py` (+ `.sh`/`.bat`) — the standalone
      set-push-by-hand script for sites whose Odoo cannot reach the device.

**Batch C — the employee form and its enrolment actions:**

- [x] `models/hr_employee.py` was missing **everything except payroll**:
      roster count/shift-template fields and actions, late-check-in
      count/action, `fp_template_count`, and all five enrolment actions.
      Brought in with vendor filtering added to each — ZK's
      `action_enroll_fingerprint` now searches `('vendor','=','zk')` (a
      Hikvision device can also be `hybrid`, but has no ADMS queue), and
      `_isapi_capable_device` searches `('vendor','=','hikvision')` (a ZK
      device can also be `direct`, but speaks pyzk not ISAPI). Both bugs
      were live and silent until the filter was added.
- [x] New `has_zk_device`/`has_hikvision_device` computes gate the two
      enrolment blocks on `views/hr_employee_views.xml`, so a single-vendor
      site sees exactly what it saw before the merge.
- [x] `views/daily_attendance_views.xml`, `zk_machine_attendance_views.xml`,
      `hikvision_machine_attendance_views.xml`, `adms_device_command_views.xml`
      (ADMS queue + stored-biometrics views) and a new
      `biometric_device_attendance_menus.xml` — closing the Phase 7 backlog.
      Two separate raw-punch menus, one per vendor: the merged read of both
      is what "Attendance Analysis" (the `daily.attendance` UNION) already is.
- [x] `data/salary_rule_data.xml` + `views/hr_payslip_views.xml` +
      `models/hr_payslip.py` — **not dead files**, as first assumed from
      their absence in the manifest: `post_init_hook` loads the first two
      conditionally when `hr_payroll_community` is installed, and the hook
      would have logged "could not load" on every such site. `hr_payslip.py`
      stays deliberately un-imported (documented in its own docstring).

**Batch D — model-layer gaps found by AST diff, not by reading:**

Running a field/method/class-attribute diff of both source models against
every merged model (`scratchpad/alldiff.py`, `constdiff.py`) found real
omissions that no view or install error would ever have surfaced:

- [x] `device_tz_readable` field + 8 Hikvision methods
      (`push_addressing_for`, `push_xml_body`, `push_config_defaults`,
      `apply_push_config`, `_configured_timezone`, `_utc_offset_hours`,
      `_compute_device_tz_readable`, `_push_log_details`) were missing from
      `biometric.device.details`. Four of them are called by the push config
      wizard; `_push_log_details` exists specifically so `_()` can resolve a
      language from a model frame, which a controller cannot.
- [x] `_MINOR_EVENT_VERIFY_METHOD` — a plain class-level dict, so **neither
      the field diff nor the method diff saw it**. It was referenced but
      undefined, so every pushed punch raised `AttributeError` inside
      `_ingest_punch`'s savepoint and was silently logged as a duplicate:
      **event push stored nothing at all**. Audit plain class attributes too.
- [x] `action_backup_templates` (a ZKTeco backwards-compatibility alias)
      restored for the same reason.
- [x] `_compute_device_tz_warning` replaced with the Hikvision source's
      version — the merged copy had lost its `@api.depends` entirely (so the
      warning never recomputed), warned only above a 0.5h gap (half-hour
      zones sit exactly on it), and reported an unsigned difference.
- [x] `_TZ_OFFSET_MAP` replaced with the Hikvision source's `Etc/GMT` map.
      The ZKTeco-era city-name map (`America/Chicago` for -6.0, …) mapped a
      **fixed** detected offset onto **DST-observing** zones, moving every
      device by an hour for half the year. Applies to both vendors.
- [x] `action_configure_push` replaced with the wizard-opening version; the
      inherited inline version could only work when Odoo can reach the
      device, and raised on Odoo.sh/NAT with no way to see the settings.
- [x] `port_number` now defaults per vendor at `create()` time, not only via
      the form's onchange — closing the Phase 3/5 backlog item. An onchange
      never fires for a record created from code, an import, the API, or a
      test, which is exactly how a Hikvision device kept getting ZKTeco's
      port 4370.
- [x] `action_open_transfer_wizard` now dispatches on vendor (found by the
      new test suite — the device form gated its two buttons correctly, so
      the bug was only reachable from a server action, menu or the API).
- [x] The 8 duplicate ADMS/Push field labels relabelled "ADMS: …"/"Push: …"
      — closing the last Phase 2/3 cosmetic item. Install log is now clean
      of the "Two fields … have the same label" warnings.

**Test suite (the real Phase 8 ask):**

- [x] Both source modules' test suites: only the Hikvision module had any
      (the ZK module has none — Phase 4's note was right that there was
      nothing to re-run). All five files ported: 153 tests covering ISAPI
      client behaviour, device config, attendance backfill, event push and
      enrolment. Every device fixture needed `'vendor': 'hikvision'` added,
      since this module defaults to `'zk'` — a good forcing function: the
      first run's 24 failures are what surfaced most of Batch D above.
- [x] New `tests/test_vendor_dispatch.py` — 26 tests for the behaviour that
      only exists because of the merge, and is untestable in either source
      module: per-vendor defaults and the `connection_mode` constraint,
      dispatch (`_raw_attendance_model`, attendance-records action, transfer
      wizard, push config), all the cross-vendor guards asserted at
      `create()` rather than through the form (a Many2one domain is a UI
      hint Odoo never enforces), the per-vendor enrolment actions, and the
      `daily.attendance` UNION including a check that ids from the two
      vendor tables do not collide in the view.
- [x] **179 tests, 0 failed, 0 errors** on a fresh scratch DB
      (`--test-tags /dotbd_hr_zkteco_hikvision`).
- [x] Fresh `-i` install verified clean on scratch DBs `zkhik_c1` … `zkhik_t6`
      after each batch — not once at the end.

**Live verification, not just install + unit tests (kept from Phase 7's
lesson — the things that install perfectly and fail on first click):**

- [x] Real HTTP server, real authenticated session: all four merged
      controller routes answer (`/attendance/main/dashboard/filters`,
      `/payroll/dashboard/filters`, `/attendance/export/status`,
      `/attendance/anomaly/dashboard/data`), `/biometric/device/map` and
      `/biometric/attendance/map` return 200 with Leaflet resolving, and
      both dashboards' JS assets serve. (The anomaly route 403s until the
      user is in this module's own `Attendance: Administrator` group —
      correct behaviour, and unchanged from the source modules, which also
      assign nobody to those groups on install.)
- [x] `routing_map()` confirms both vendor-only route families are
      registered: `/iclock/*` (ZKTeco ADMS) and `/hikvision/event`.
- [x] **The Phase 8 end-to-end smoke test, scripted rather than clicked**:
      one ZKTeco and one Hikvision device (correct per-vendor default port),
      one employee punching *in* on the ZKTeco door and *out* on the
      Hikvision door for five days → 10 rows in the `daily.attendance`
      UNION → payslip generated through `dotbd.payslip.generator.wizard`
      with 5 present days / 45 worked hours / 6 salary lines / gross 60,501
      / net 57,501 → confirmed → PDF rendered (45 KB). Both transfer
      wizard buttons open their own vendor's wizard. This is the scenario
      the whole module exists for, and it works.
      *Note for whoever repeats it:* `dotbd.employee.salary.basic_wage` is
      computed and non-stored, read from the employee's `hr.version.wage`
      (Odoo 19 replaced `hr.contract`) — passing `basic_wage` to `create()`
      is silently ignored and yields a zero payslip. Not a bug, but it
      wastes an hour if you assume otherwise.

## Phase 8b — live hardware test (done 2026-08-21)

Tested against the user's **real** devices, both in one database
(`zkhik_live`, installed with the instance's own `odoo.conf` addons path so
every other custom module was loaded too — no conflicts):

| | Device | Result |
| --- | --- | --- |
| ZKTeco | F18, fw Ver 6.60, ZMM210_TFT, `103.187.24.80:4370`, direct/pyzk | connected; serial BAY5234201363, MAC 00:17:61:12:1b:30, **17 users, 11,434 attendance records** |
| Hikvision | DS-K1T320EFWX, fw V3.9.50 build 260130, `103.107.240.76:443`, ISAPI direct over HTTPS | connected; serial DS-K1T320EFWX20260130V030950ENFG1948136, MAC 04:03:12:2d:03:23, **7 users** |

- [x] `action_test_connection` dispatches correctly per vendor against real
      hardware — the ZKTeco went over pyzk/TCP, the Hikvision over ISAPI
      HTTPS with digest auth, from the same button on the same model.
- [x] Two Phase 8 fixes proved themselves on real hardware rather than in a
      test: the Hikvision device reports its clock as `CST-6:00:00`, and the
      restored `device_tz_readable` decoded it correctly as
      **`UTC+6 — "CST-6:00:00" is POSIX, sign inverted`**, while the
      replaced `_compute_device_tz_warning` produced the signed gap and both
      remedies: *"Device clock runs at UTC+6 while Odoo interprets its
      punches as UTC+0 — every punch would be off by +6 hours. Either press
      Sync Time… or set Custom Timezone…"*. The old ZKTeco-inherited version
      would have said "2.0 hour(s)" with no `@api.depends` to recompute it.
- [x] `action_import_employees_from_device` pulled real rosters through both
      transports into one employee list: 17 ZKTeco + 6 new Hikvision = **23
      employees**.
- [x] Found a pyzk2-only install bug while doing it:
      `wizard/biometric_transfer_wizard.py` only tried `from zk import ZK`,
      with no `pyzk2` fallback — so on this machine (which has pyzk2, not
      pyzk) the device layer worked but the ZKTeco transfer wizard was
      silently disabled, logging "pyzk library not installed" while the
      library sat right there under its other name.
      `biometric_device_details.py` already had the fallback; the wizard now
      does too. **The same bug is in `dotbd_hr_zk_attendance_suite`** — add
      it to the back-port list above.

### The real finding: cross-vendor Device User ID collision

**Both devices number their users independently, so they collide.** The
ZKTeco F18's user **12** is *Md Junayed Hasan*; the Hikvision's employeeNo
**12** is *kabir*. `hr.employee.device_id_num` is UNIQUE per company and
shared by both vendors, so the importer reported kabir as "Already in Odoo",
linked him to Md Junayed Hasan's employee record, and every punch kabir made
from then on would have been recorded against the wrong person — silently.

This is the one failure mode that **cannot exist in either standalone
module**, so no amount of reviewing them would have found it. It took real
hardware from both vendors in one database.

- [x] `_import_line_status()` on `biometric.device.details` now returns
      `new` / `exists` / **`conflict`**, deciding by a loose name comparison
      (casefolded alphanumerics, prefix match) for the same reason the ZKTeco
      transfer wizard's conflict check is loose: devices truncate names to
      ~24 chars and drop punctuation, so an exact match would flag nearly
      every real employee and the warning would get clicked through.
      A device user with no name is never called a conflict — with nothing to
      compare, that would be a guess.
- [x] Both import wizards gained the `conflict` status, a `conflict_count`,
      a red banner explaining the cause and the fix, a red badge per row, no
      import checkbox on those rows, and a `UserError` naming each clashing
      ID with both names if someone gets one selected anyway.
- [x] 7 new tests in `tests/test_vendor_dispatch.py`
      (`TestCrossVendorIdCollision`), including that the *ordinary* paths
      still work — re-importing the same roster stays quiet, truncated and
      punctuated names still match, and a genuinely new user still imports.
- [x] **The import guard was not enough — attendance download had the same
      bug, and it was already doing damage.** The import wizard is the
      *optional* path; `download_attendance` matched `device_id_num`
      directly, with no name check, so the first live download of both
      devices put **158 real punches on the wrong people**:

      | ID | device says | Odoo had | punches |
      | --- | --- | --- | --- |
      | 1 | rafit | Hasnat Azam | 109 |
      | 12 | kabir | Md Junayed Hasan | 49 |
      | 2 | md | M.KamrulIslam | 1 |

      Attendance drives payroll, so this is a mis-paid person, not a
      cosmetic issue. Both vendors already hand over a name to check
      against, so the fix costs no extra device round-trip:
      - **ZKTeco bulk download** — `user_map` (the device's own
        `get_users()` roster) is already fetched before the loop starts;
        the punch is now dropped if that roster calls the ID somebody other
        than the employee holding it.
      - **Hikvision** — every event carries the person's name inline, so
        both the bulk download and `_ingest_punch` (push) check per punch.
        Per-event names turned out to matter: IDs 1 and 2 are no longer
        enrolled on the device, so a roster lookup could not have judged
        them, but their historical events still carry "rafit" and "md".
      - New `_device_identity_matches()`; `_ingest_punch` gained a
        `'conflict'` outcome, handled by the push controller and both
        download paths.
      - **Conservative by design**: a dropped punch is visible in the device
        log with both names and the fix; a mis-attributed one is invisible
        forever. An empty name on either side is never treated as a
        collision, so devices that store IDs without names are unaffected.
- [x] Verified on the real devices, not just in tests. Hikvision punches
      wiped and re-downloaded with the check active: **219 stored, all
      correct**; the three colliding IDs dropped with the log naming both
      names; ID 999 ("John", nobody in Odoo) correctly reported as *unmapped*
      rather than conflict. ZKTeco: all 17 roster IDs still attribute
      cleanly — **0 dropped**, so the check does not cost a single real
      punch on a correctly-numbered site.
- [x] 5 more tests (`TestCrossVendorPunchAttribution`), including the two
      that stop the fix becoming its own bug: a truncated device name still
      attributes, and a nameless punch still attributes.
- [x] Documented as a deployment rule in `docs/BIOMETRIC_TRANSFER.md`:
      give each brand a disjoint ID range before enrolling anybody (Hikvision
      `employeeNo` is a 1–32 char *string*, so a letter prefix like `H001` is
      the clearest option; ZKTeco PINs are numeric). **The module can detect
      the collision but cannot renumber hardware** — that has to be fixed on
      the device, followed by re-enrolling that person's biometrics.

## Phase 8c — per-device identity: resolve the collision, don't just guard it (done 2026-08-21)

Phase 8b's guard-and-drop was the safe stopgap, but it left the only fix as
"renumber the hardware and re-enrol biometrics" — expensive on a Hikvision
terminal, and unnecessary, since `device_id_num` reusing "12" for two people
across two independently-numbered vendors is the *normal* case, not an error
to eliminate.

- [x] New model `biometric.device.enrollment`: `(device, device_user_id) ->
      employee`, per device. `_employee_for_device_user()` on
      `biometric.device.details` resolves the mapping first, `device_id_num`
      (name-checked, as before) second — so one person with one ID
      everywhere still needs zero mapping rows, and every existing
      single-vendor database is untouched.
- [x] Both import wizards' `action_import_selected()` now **import a
      conflicting row instead of refusing it** — it becomes a separate
      employee, mapped to that device only — and write a mapping row for
      every "Already in Odoo" line too, so a later rename can't turn a
      settled match back into a guess. Wizard views updated: conflict rows
      are selectable, badge downgraded from danger to warning, banner text
      rewritten to explain the resolution instead of demanding a renumber.
- [x] Both attendance-download paths (ZKTeco bulk, Hikvision bulk,
      `_ingest_punch`/push) consult the mapping before falling back to
      `device_id_num`. Log messages rewritten: point at "Import Employees
      from Device" and the new Device User Mapping menu instead of "give one
      of them a different ID on its device."
- [x] New menu `Biometric Devices → Device User Mapping` for the case the
      importer can't solve on its own — a user already **deleted** from a
      device, so their ID has no roster entry to import, but their punch
      history is still stored on the device.
- [x] 8 new tests (`TestPerDeviceIdentity`): the same ID resolving to two
      people on two devices, a mapping beating a matching `device_id_num`,
      one person mapped on both devices (the *other* legitimate case —
      badging in on either door), the unique-per-device constraint, and that
      importing a conflict actually produces a separate, correctly-mapped
      employee. One earlier test
      (`TestCrossVendorIdCollision.test_a_conflicting_line_cannot_be_imported`)
      was rewritten — refusing import was the old, now-superseded behaviour.
      **199 tests, 0 failures.**
- [x] **Verified end-to-end on the real devices**, not just in tests. Wiped
      the Hikvision punches and re-downloaded twice:
      1. After re-importing the still-enrolled roster (which auto-mapped 6
         of 7 users, kabir included): 268 of 469 events stored correctly,
         kabir's 49 punches landing on kabir, not on Md Junayed Hasan. Only
         `rafit` (109) and `md` (1) — both **deleted from the device** —
         still dropped, since the importer had nothing to import.
      2. After hand-mapping those two via Device User Mapping: **all 378
         Hikvision punches stored against the correct person**. The one
         remaining drop, ID 999 ("John"), is correctly *unmapped* — nobody
         in Odoo claims that ID at all, which is a different situation from
         a collision and was never touched by this fix.
      ZKTeco (9,155 punches, no mapping needed) was unaffected throughout.
- [x] `tools/merge_audit/model_diff.py` / `class_attr_diff.py` re-run after
      landing this — no new unexplained gaps against either source module.
- [x] Manifest version bumped `19.0.1.0.0` → `19.0.1.1.0`.

## Phase 9b — unique brand assets + repricing (done 2026-08-21)

`static/description/icon.png` and `banner.png` were, until now, straight
copies of the ZKTeco module's own files — nothing about them represented the
Hikvision half of this product.

- [x] `icon.png` rebuilt (512×512): a single badge combining a ZKTeco-style
      fingerprint ridge pattern (left) and a Hikvision-style face-scan
      outline with corner brackets (right), split by a connecting ring and
      a small attendance-clock badge at the bottom — one symbol, not either
      vendor's mark. Rendered from SVG via headless Chrome
      (`tools/` scratch assets not kept in the repo; the source SVG is
      reproducible from this file's own description if it needs regenerating).
- [x] `banner.png` rebuilt (1600×800): "ZKTeco + HIKVISION" brand row, a
      combined headline and feature grid (Dual Device Layer, Real-Time
      Attendance, Native Payroll, No Cross-Vendor Mixups — the last one
      calling out Phase 8c by name), and two device mockups side by side
      (a fingerprint reader labelled ZKTeco, a face-match reader labelled
      HIKVISION) rather than either source banner's single-vendor hero shot.
- [x] Manifest `'images'` already pointed at `static/description/banner.png`
      — no manifest change needed for the App Store thumbnail to update.
- [x] **Price changed to a flat $299** (user decision, 2026-08-21),
      replacing the earlier $89.99 "+$20 over one source module" figure —
      see the manifest's own comment and the correction logged under Phase 9
      below for what changed and why. `README.md`'s pricing table updated to
      match; the two standalone modules' prices are unchanged.
- [x] Fresh `-i` install verified clean after the asset/price change.

## Phase 8d — ADMS feature gaps closed: user provisioning + manual retry (done 2026-08-22)

User asked, after watching a competing module's demo, whether this module
covers "create user in device from Odoo" / "download" / "retry" the way
other ZKTeco ADMS integrations do. Investigated before writing anything —
findings and what was actually missing:

- **Download**: already solid (Phase 3/8), no change needed.
- **Create user in device**: existed only as a device-level bulk action
  (`action_adms_sync_users`, "Sync Users" button) — no per-employee action,
  unlike the Hikvision side which already has one-employee enrolment
  actions. **And the bulk action had a real bug**: it queued a
  `sync_user` command for every employee in the *entire database* with any
  Device User ID, not just this device's company — a multi-company site
  would push a stranger's name onto a device nobody in that company can
  even see.
- **Retry**: existed only as an unattended cron sweeper
  (`_cron_requeue_stale_commands`) that re-queues a command stuck in `sent`
  past a timeout. It **never** touches a command the device explicitly
  rejected (`/iclock/devicecmd` reports `Return != 0`) — that command is
  marked `failed` immediately and sits there forever with no way to retry
  it from the UI at all.

Closed, in both this module and the standalone `dotbd_hr_zk_attendance_suite`
(user approved back-porting):

- [x] `hr.employee.action_sync_to_zk_device()` — one-employee "Create/Sync
      User on Device" action, queuing `DATA UPDATE USERINFO` to every
      ADMS/hybrid device the employee's own company can see. New button on
      the employee form's Biometric Data page, next to Enroll Fingerprint.
      New `_adms_capable_zk_devices()` helper (company-scoped) backs both
      this and the existing `action_enroll_fingerprint`, which had the same
      unscoped-search bug and is now fixed too.
- [x] Same bug fixed on the Hikvision side while touching this pattern:
      `_isapi_capable_device()` had no company filter either — added.
- [x] `action_adms_sync_users` on `biometric.device.details` — added the
      missing `('company_id', '=', self.company_id.id)` filter.
- [x] `adms.device.command.action_retry()` — resets a `failed` command to
      `pending` with `dispatch_attempts` reset to 0 (a fresh dispatch
      budget, so it isn't immediately re-failed by the sweeper's
      `_MAX_DISPATCH_ATTEMPTS`), and a new `manual_retries` counter that is
      never reset — so the record's history shows how many times a human
      intervened, separate from the automatic dispatch count. Deliberately
      **not** folded into the automatic sweeper: an explicit device
      rejection can be a real, unfixed data problem (bad PIN, template too
      large, device full), and retrying that forever unattended would just
      waste getrequest cycles — a human decision is the right gate.
      Retry button added to both the command list (per row) and form
      (header, when `status == 'failed'`), plus a new search view with
      Failed/Pending/Sent filters and group-bys.
- [x] 11 new tests in the combined module
      (`TestAdmsUserProvisioning`, `TestAdmsCommandRetry`) — company-scoping
      on both the per-employee and bulk sync paths, the retry state
      transition, that `manual_retries` and `dispatch_attempts` are tracked
      separately, and — the one that matters most — that the automatic
      sweeper genuinely never touches an explicit failure.
      **210 tests, 0 failures.**
- [x] Verified live on the real F18 (`zkhik_live`, temporarily flipped to
      `hybrid` mode inside a rolled-back transaction so nothing was
      permanently changed): single-employee sync queued the correct
      `DATA UPDATE USERINFO PIN=1 Name=Hasnat Azam Pri=0` command; bulk sync
      queued exactly 23 commands for the 23 ZK-numbered employees in that
      company (not more); retry correctly reset a simulated `Return=-1`
      failure to `pending` with a fresh attempt budget.
- [x] Standalone `dotbd_hr_zk_attendance_suite` (Odoo 19 only — the other
      six version folders are NOT yet updated, see below): identical
      `action_retry`/`manual_retries`, `action_sync_to_zk_device`, and the
      `action_adms_sync_users` company-scope fix, ported and verified live
      via `odoo shell` against a fresh scratch install (no test suite
      exists for this module — none did before either).
      No test suite exists for this module (confirmed again — none did
      before either), so live shell verification is what stands in for it,
      same as everywhere else in this module family.

**Deliberately not done, scope call for one session:**
- [ ] The retry/provisioning fixes were **not** back-ported to the other six
      `dotbd_hr_zk_attendance_suite` copies (15, 16, 17, 18, 18e, 19e) — a
      real feature addition (new field, new views, new methods) is a bigger
      back-port than the two-bug DST/pyzk2 patch from Phase 9's correction,
      and doing it well for five more Odoo-version API surfaces was more
      than fit in this pass. Ask if you want it done for the rest.
- [ ] Still not implemented (see PLAN.md's ADMS feature-coverage note): a
      real audit-log model for `OPERLOG` (currently read only for clock-drift
      detection, then discarded), and the rest of the ADMS command
      vocabulary (`CLEAR PHOTO`, `CLEAR ADMIN`, `TESTVOICE`, `POWEROFF`,
      workcode). Neither was part of this ask.

## Phase 9 — docs & pricing (done 2026-08-21)

- [x] `docs/ISAPI_REFERENCE.md` carried over, module references repointed.
- [x] Transfer docs: rather than fusing two vendor-specific documents into
      one blurred doc, `docs/BIOMETRIC_TRANSFER.md` is a new short index that
      states the same-vendor-only rule and *why* it is not a roadmap item,
      lists every wizard and what it is restricted to, and points at
      `BIOMETRIC_TRANSFER_ZKTECO.md` and `BIOMETRIC_TRANSFER_HIKVISION.md`
      for the per-vendor detail (each carried over intact — both contain
      hardware-verified specifics that would be lost in a merge).
- [x] `README.md` rewritten for the combined module.
- [x] `static/description/index.html` — built from the ZKTeco listing (the
      more complete of the two, and already sanitizer-safe per
      `ODOO_APP_STORE_HTML_GUIDE.md`), rebranded, with a new "Two Vendors,
      One Database" section stating plainly what is shared and what is
      deliberately not, a Hikvision ISAPI capability table (including an
      explicit "ISUP: not implemented, and not needed" row), and the
      connection-mode lists rewritten for four modes across two vendors.
      All screenshots from both source modules carried over.
- [x] Manifest: version `19.0.1.0.0` (later `19.0.1.1.0` for the per-device
      identity feature), rewritten summary/description, `pytz` added to
      `external_dependencies`, `images` key added.
      **Price set to $89.99 at Phase 9, repriced to a flat $299 on
      2026-08-21 (user decision)** — reflects the combined device layer, the
      per-device identity mapping (Phase 8c) that resolves cross-vendor ID
      collisions, and one payroll engine over mixed hardware, rather than a
      "+$20 over one source module" delta. The two standalone modules keep
      their own prices ($69.99 ZKTeco, $54.99 Hikvision) — this is a third,
      independently-priced product, not a bundle discount calculation.
- [x] `hooks.py`: the stale NOTE about needing to copy the source modules'
      raw `ir_model` bootstrap for `biometric.device.log` is resolved and
      documented — this module does not need it, verified by fresh install,
      and deliberately does not copy it.
- [x] **Decided by the user (2026-08-21): the two standalone modules are
      NOT deprecated.** They stay on the store as individual products for
      single-vendor customers; this combined module is a third product for
      sites that actually run both brands. Consequences to keep in mind
      whenever any of the three changes:
      - All three `pre_init_hook` guards stay exactly as they are. They are
        now permanent, not a transitional measure — do not "simplify" them
        away.
      - A fix made in one module has to be considered for the other two.
        This session found the cost of letting them drift: the ZKTeco copy
        of `_TZ_OFFSET_MAP` was **older** than the Hikvision copy, and that
        bug came into this module with it. Back-ported 2026-08-21 — see the
        note below.
      - Pricing stays a three-tier ladder: ZKTeco $69.99, Hikvision $54.99,
        combined $299 (repriced 2026-08-21, see Phase 9).
- [x] **Back-ported to the standalone ZKTeco module (2026-08-21, on the
      user's go-ahead).** Two real bugs, not three — see the correction
      below. Applied to **every** copy, not just the Odoo 19 one, because
      the module ships for 15/16/17/18/18e/19/19e:

      1. **DST-unsafe `_TZ_OFFSET_MAP`** — a detected device offset is a
         fixed number of hours and carries no daylight-saving rule, but it
         was mapped onto DST-observing city zones (`-6.0 →
         America/Chicago`, `+9.5 → Australia/Adelaide`), so an affected
         device reads an hour out for half the year. Replaced with the fixed
         `Etc/GMT` map the Hikvision module already had. **All 7 copies were
         affected; all 7 fixed**, each verified DST-free across January and
         July for every entry.
      2. **Transfer wizard had no `pyzk2` fallback** — it imported only
         `from zk import ZK`, so on a normal install (`requirements.txt`
         asks for `pyzk2`, not `pyzk`) the module's device layer worked
         while the transfer wizard silently set `ZK = None` and logged "pyzk
         library not installed". **4 copies have that wizard (17, 18, 19,
         19e); all 4 fixed**; 15/16/18e do not ship it.

      Versions bumped on all 7 (required, or Odoo.sh raises
      `UndefinedColumn`), and a dated `##### FIX` entry added to each
      `doc/RELEASE_NOTES.md`.

      **Verified, not assumed**: fresh `-i` install of the patched Odoo 19
      copy is clean; in `odoo shell` the offset map has 33 entries with zero
      DST drift and the wizard's `ZK`/`Finger`/`User` resolve to the
      `pyzk2` classes; and against the **real F18** (`103.187.24.80:4370`)
      the wizard imported the 17-user roster, pulled **23 real fingerprint
      templates**, and read the target device's user list to report "No user
      ID conflicts found" — the exact code path that was dead before.

- [x] **Correction to an earlier claim in this file.** It previously said
      the ZKTeco module also carried a `_compute_device_tz_warning` with no
      `@api.depends`. **That was wrong.** Checked before patching: the ZKTeco
      module has no `device_tz_warning` field and no such compute at all —
      zero references in any of the 7 copies. That compute is Hikvision-only,
      and the missing `@api.depends` was introduced in **this merged
      module** during Phase 2/3, not inherited. The lesson is the one
      CLAUDE.md rule 10 already states, turned on itself: verify which copy
      has what before asserting it, including when the assertion is your own.

      **Explicitly NOT for back-porting**: the cross-vendor ID-collision
      guards (`_device_identity_matches`, the `conflict` import status). That
      bug requires two vendors sharing one `device_id_num` namespace, which
      the standalone modules structurally cannot do — adding the check there
      would only risk dropping legitimate punches for no benefit.

## Phase 10 — migration for existing single-vendor customers

- [x] `migrations/19.0.1.0.0/pre-migrate.py` — backfills `vendor` on
      existing `biometric.device.details` rows from **evidence already in
      the database**, in four escalating passes: Hikvision-only columns
      carrying a value → which raw-punch table holds the device's rows →
      `connection_mode` at its vendor-exclusive values (`adms`/`push`) →
      finally, which standalone module is installed. Devices that reach the
      last pass with no evidence at all are logged as a **warning naming the
      count**, because a wrong vendor points pyzk at an ISAPI terminal.
      Deliberately not a "which vendor were you on?" flag: that is one
      question with two wrong answers and no way to check.
- [x] The XML-ID re-homing procedure is documented step by step at the
      bottom of that file, including the ordering that matters (re-home
      first, install, uninstall last — uninstalling first cascade-deletes
      the devices, punches and payslips).
- [x] **Procedure exercised end-to-end against synthetic re-homed databases
      (2026-09-07)**, since no real standalone-module production database
      exists in this workspace. Built two scratch DBs from a real install of
      each standalone module (`dotbd_hr_zk_attendance_suite` and
      `dotbd_hr_hikvision_attendance_suite`), seeded devices covering all
      four evidence tiers, then followed the documented re-homing steps.

      **This caught a real bug in the documented procedure itself**: step 4
      as originally written (`-i dotbd_hr_zkteco_hikvision` after re-homing)
      never runs `pre-migrate.py` at all. Odoo's `MigrationManager` only
      fires a module's migration scripts when `load_state == 'to upgrade'`
      (`odoo/modules/migration.py`); a fresh `-i`, even over pre-existing
      re-homed tables, has `load_state == 'to install'`. Confirmed by log:
      zero output from the script's logger, including its unconditional
      final summary line, and every device silently got the ORM's `'zk'`
      column default — the exact "quietly labels Hikvision terminals as
      ZKTeco" bug this script exists to prevent, reintroduced by the
      install path around it. A Hikvision-origin migration under the old
      step 4 would have mislabeled every device with no error and no log
      trace.

      **Fixed by changing the procedure, not the code**: seed the module's
      own `ir_module_module` row as `state = 'to upgrade'` with
      `latest_version` below `19.0.1.0.0` before running `-u` instead of
      `-i`. No hooks.py change was possible here — `pre_init_hook` and
      `post_load` both run too late in Odoo's own per-module loading loop to
      register `registry._force_upgrade_scripts` in time for that same
      module's own 'pre' migration stage, so the fix has to be in how the
      module's row is seeded, not in the module's Python. `pre-migrate.py`'s
      worked procedure at the bottom of the file now has the corrected
      steps, with the failure mode spelled out inline.

      Re-ran with the fix on both origins: ZK-origin backfilled to
      `{'zk': 3}` (evidence-based, not default) and Hikvision-origin to
      `{'hikvision': 2}`, both matching seeded ground truth, module state
      `installed`, punch/employee counts intact. Still owed by whoever has
      an actual production database: running this against a *real* dump
      rather than a synthetic one, since synthetic data cannot reproduce
      every real-world edge case (e.g. a device genuinely mid-migration
      with mixed evidence).
