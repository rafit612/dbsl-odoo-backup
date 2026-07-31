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

**What did NOT land — this is the real Phase 3 scope, generated by diffing
method names between both source files and this new merged file (not
hand-written, so treat it as accurate):**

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

**Also still needed for Phase 3, beyond the method list above:**
- [ ] `zk_machine_attendance.py` + `hikvision_machine_attendance.py` (the
      actual attendance-record models these methods write to) — bring in
      unchanged, no collision, but note both need
      `dotbd_attendance_constants.py`'s `ATTENDANCE_TYPE_SELECTION`/
      `PUNCH_TYPE_SELECTION` instead of defining their own copies
- [ ] `adms_device_command.py` (`adms.device.command`,
      `biometric.fp.template`) — ZK-only, unblocks `_compute_adms_command_count`
- [ ] `daily_attendance.py` — the deferred SQL view, now needs a UNION
      across both vendor tables (see its own note in `models/__init__.py`)
- [ ] Re-check `device_attendance_ids`/`log_raw_count` — bring back once
      both vendor attendance models exist
- [ ] Relabel the 8 ADMS/Push field pairs that currently share identical
      `string=` labels (cosmetic warning noted above) once the device form
      view (Phase 5) puts them on separate vendor-only tabs

---

## Phase 2 — `biometric.device.details` redesign (original plan, superseded by the rescoped section above — kept for historical context)

- [ ] Add `vendor` Selection field (`zk` / `hikvision`), required
- [ ] Bring in ZK's field set unchanged (ADMS block, LCD/audio, live capture)
- [ ] Bring in Hikvision's field set unchanged (push/ISAPI block, door/lock,
      location/geofence)
- [ ] Split every vendor-differing method (`action_test_connection`,
      attendance-download cron logic, user CRUD helpers,
      `_get_isapi()`/pyzk connection helpers) on `self.vendor`
- [ ] Write a test that instantiates one ZK-vendor and one Hikvision-vendor
      device and exercises every dispatched method for both — the whole
      point of Challenge #2 in PLAN.md is that partial vendor coverage fails
      silently, so the test must assert both branches, not just one

## Phase 3 — vendor-specific device layer (no redesign expected)

- [ ] `zk_machine_attendance.py` + pyzk/ADMS transport — copy unchanged
- [ ] `hikvision_machine_attendance.py` + `hikvision_isapi.py` — copy
      unchanged
- [ ] `adms_device_command.py`, `biometric.fp.template` — copy unchanged (ZK
      only)
- [ ] Confirm neither vendor's transport code references any model name that
      got renamed during Phase 1 de-duplication — this is the most likely
      place for Phase 1 to silently break Phase 3

## Phase 4 — transfer wizards (minimal new work)

- [ ] `dotbd.biometric.transfer.wizard` — copy unchanged, add
      `domain="[('vendor','=','zk')]"` to `source_device_id` and
      `target_device_id`
- [ ] `hikvision.biometric.transfer.wizard` — copy unchanged, add
      `domain="[('vendor','=','hikvision')]"` to the same fields
- [ ] Re-run both modules' existing transfer test suites
      (`tcp_test.py`-equivalent, `hik_transfer_test.py`) against the new
      combined models, adjusted only for the new `vendor` field — if more
      than that needs to change, something in Phase 1/2 broke an assumption
      the wizard relied on

## Phase 5 — device form view

- [ ] Vendor-conditional `<page>` tabs (`invisible="vendor != 'zk'"` /
      `'hikvision'`)
- [ ] Per-vendor "Copy Users to Another Device" button, each opening its own
      vendor's wizard (mirrors the button placement already shipped in both
      standalone modules' Users tabs)
- [ ] Per-vendor beta/compatibility warning text carried over unchanged

## Phase 6 — controllers

- [ ] Merge `/payroll/dashboard/*`, `/attendance/main/dashboard/*`,
      `/attendance/export/status`, `/attendance/anomaly/dashboard*` into
      single vendor-agnostic implementations
- [ ] Keep `/zkteco/*`, `/iclock/*` ZK-only; `/hikvision/*` Hikvision-only,
      unchanged
- [ ] Confirm no duplicate-route error at module load (this fails loudly,
      but confirm anyway rather than assuming)

## Phase 7 — frontend assets

- [ ] One copy of `attendance_dashboard` (js/xml/scss), rescoped `t-name` to
      `dotbd_hr_zkteco_hikvision.*`
- [ ] One copy of `payroll_dashboard` (js/xml/scss), same rescoping
- [ ] `list_view_scroll_fix.css`, vendored Leaflet lib — copy unchanged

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
