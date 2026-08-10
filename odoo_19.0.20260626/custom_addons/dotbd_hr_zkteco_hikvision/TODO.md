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

## Phase 8 — fresh-install test discipline

- [ ] Fresh `-i` install on a scratch DB after every phase above, not just
      at the end — the menu-load-order bug found in both source modules this
      session was invisible under `-u` and only surfaced under `-i`
- [ ] Full manual smoke test: create one ZK device, one Hikvision device,
      run both transfer wizards, run payroll for an employee clocked by
      both device types, view both dashboards

## Phase 9 — docs & pricing (only after Phase 8 is green)

- [ ] `docs/ISAPI_REFERENCE.md` carried over from Hikvision module, updated
      module-name references
- [ ] New `BIOMETRIC_TRANSFER.md` (or equivalent) explaining both
      vendors' transfer features honestly, same-vendor-only, in one doc
- [ ] `static/description/index.html` — combined feature set, honest
      "works with ZKTeco AND Hikvision, one database" headline, both
      transfer features documented per the pattern already used in both
      source modules
- [ ] Manifest price bump (+$20 over the higher of the two source modules,
      per version) — only once functionally complete, not before
- [ ] Decide and document what happens to the two standalone modules going
      forward (deprecated? kept for single-vendor customers? — this needs a
      user decision, not an assumption)

## Phase 10 — migration for existing single-vendor customers

- [ ] Write `migrations/19.0.0.1.0/pre-migrate.py` or post-migrate script
      that backfills `vendor` on existing `biometric.device.details` rows
      when a customer switches from a standalone module
- [ ] XML-ID remapping so switching modules doesn't cascade-delete existing
      data
- [ ] Test the actual upgrade path on a copy of a real standalone-module
      database, not just a fresh scratch DB
