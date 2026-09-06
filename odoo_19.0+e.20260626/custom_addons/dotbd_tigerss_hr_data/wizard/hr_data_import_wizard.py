# -*- coding: utf-8 -*-
import csv
import logging
import os
from datetime import datetime

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

DATA_FILES = [
    "01_hr_department.csv",
    "02_hr_job.csv",
    "03_resource_calendar.csv",
    "04_resource_calendar_attendance.csv",
    "05_hr_employee.csv",
    "06_biometric_device.csv",
    "07_hr_attendance.csv",
]


def _data_dir():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


def _read(fname):
    with open(os.path.join(_data_dir(), fname), encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _dt(value):
    """Exported datetimes are already UTC, the format Odoo stores."""
    value = (value or "").strip()
    if not value:
        return False
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")


def _f(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


class TigerSSHrImportWizard(models.TransientModel):
    _name = "tigerss.hr.import.wizard"
    _description = "Tiger SS - HR, Attendance & Device Import"

    state = fields.Selection(
        [("draft", "Draft"), ("previewed", "Previewed"), ("done", "Imported")],
        default="draft")
    log = fields.Text(readonly=True)
    preview_line_ids = fields.One2many(
        "tigerss.hr.import.preview.line", "wizard_id", readonly=True)
    preview_count = fields.Integer(compute="_compute_preview_count")

    do_structure = fields.Boolean(
        "Departments, Jobs & Work Schedules", default=True,
        help="6 departments (with their hierarchy), 12 job positions and the 5 "
             "shift calendars, each with its working-time lines.")
    do_employees = fields.Boolean(
        "Employees", default=True,
        help="17 employees with department, job, shift, phone, timezone, work "
             "location, biometric device user ID, and their manager/coach links.")
    do_device = fields.Boolean(
        "Biometric Device", default=True,
        help="The Hikvision device record with its IP, port, credentials, serial "
             "and sync settings. The push endpoint is NOT copied - it encodes the "
             "source database URL and is regenerated for this database.")
    do_attendance = fields.Boolean(
        "Attendance Records", default=True,
        help="123 attendance records (30 Jul - 30 Aug 2026), including their "
             "source, close type, counted late minutes and HR-review flags.")

    @api.depends("preview_line_ids")
    def _compute_preview_count(self):
        for w in self:
            w.preview_count = len(w.preview_line_ids)

    # ------------------------------------------------------------------
    # Shared resolution helpers - preview and import must agree on how a
    # source row maps onto an existing record, or the preview is a lie.
    # ------------------------------------------------------------------
    def _find_department(self, name):
        return self.env["hr.department"].search([("name", "=", name)], limit=1)

    def _find_employee(self, name):
        return self.env["hr.employee"].with_context(active_test=False).search(
            [("name", "=", name)], limit=1)

    def _find_employee_by_device_id(self, device_id_num):
        """Whoever already owns this device ID in this company - device_id_num is
        unique per company, so a collision here would abort the row's create()."""
        if not device_id_num:
            return self.env["hr.employee"]
        return self.env["hr.employee"].with_context(active_test=False).search(
            [("device_id_num", "=", device_id_num),
             ("company_id", "=", self.env.company.id)], limit=1)

    def _find_calendar(self, name):
        return self.env["resource.calendar"].search([("name", "=", name)], limit=1)

    def _preflight(self):
        problems = []
        if self.do_device and "biometric.device.details" not in self.env:
            problems.append(
                "The biometric device model is not installed. Install "
                "'dotbd_hr_hikvision_attendance_suite' before importing the device.")
        if self.do_attendance and "attendance_source" not in self.env["hr.attendance"]._fields:
            problems.append(
                "hr.attendance has no 'attendance_source' field, so this database "
                "is missing 'dotbd_hr_hikvision_attendance_suite'. Install it first.")
        return problems

    # ------------------------------------------------------------------
    # PREVIEW - reports what each row would do. Writes only preview lines.
    # ------------------------------------------------------------------
    def action_preview(self):
        self.ensure_one()
        self = self.sudo()
        self.preview_line_ids.unlink()
        rows, counts, seq = [], {}, [0]

        def add(stage, kind, name, detail, op):
            b = counts.setdefault(stage, {})
            b[op] = b.get(op, 0) + 1
            seq[0] += 10
            rows.append({"wizard_id": self.id, "sequence": seq[0], "stage": stage,
                         "model_label": kind, "name": name or "(unnamed)",
                         "detail": detail, "operation": op})

        for p in self._preflight():
            add("0. Readiness", "Configuration", "Not ready", p, "warn")

        # Stages run in order and see each other's records, so an attendance
        # row whose employee is created one stage earlier is not a warning.
        pending_employees = set()

        if self.do_structure:
            st = "1. Structure"
            for r in _read("01_hr_department.csv"):
                hit = self._find_department(r["name"])
                add(st, "Department", r["name"],
                    "already exists (id=%s)" % hit.id if hit
                    else "new%s" % (" under %s" % r["parent_name"] if r["parent_name"] else " (top level)"),
                    "skip" if hit else "create")
            for r in _read("02_hr_job.csv"):
                hit = self.env["hr.job"].search([("name", "=", r["name"])], limit=1)
                add(st, "Job Position", r["name"],
                    "already exists" if hit else "new, under %s" % (r["department_name"] or "no department"),
                    "skip" if hit else "create")
            lines = _read("04_resource_calendar_attendance.csv")
            for r in _read("03_resource_calendar.csv"):
                hit = self._find_calendar(r["name"])
                n = sum(1 for l in lines if l["calendar_name"] == r["name"])
                add(st, "Work Schedule", r["name"],
                    "already exists (id=%s), left untouched" % hit.id if hit
                    else "new, %d working-time line(s), %s" % (n, r["tz"]),
                    "skip" if hit else "create")

        if self.do_employees:
            st = "2. Employees"
            for r in _read("05_hr_employee.csv"):
                hit = self._find_employee(r["name"])
                dup = self._find_employee_by_device_id(r["device_id_num"])
                dup = dup if dup and dup != hit else self.env["hr.employee"]
                if hit:
                    want = {"mobile_phone": r["mobile_phone"], "work_email": r["work_email"],
                            "device_id_num": r["device_id_num"], "job_title": r["job_title"]}
                    fill = [k for k, v in want.items()
                            if v and k in hit._fields and not hit[k]]
                    if dup and "device_id_num" in fill:
                        fill.remove("device_id_num")
                    add(st, "Employee", r["name"],
                        "exists (id=%s); would fill in %s" % (hit.id, ", ".join(fill)) if fill
                        else "exists (id=%s); nothing missing" % hit.id,
                        "update" if fill else "skip")
                    if dup:
                        add(st, "Employee", r["name"],
                            "device ID %s already belongs to %s (id=%s) - would NOT be set" % (
                                r["device_id_num"], dup.name, dup.id), "warn")
                elif dup:
                    add(st, "Employee", r["name"],
                        "device ID %s already belongs to %s (id=%s) - create would fail, "
                        "row would be skipped" % (r["device_id_num"], dup.name, dup.id), "warn")
                else:
                    pending_employees.add(r["name"])
                    add(st, "Employee", r["name"],
                        "new - %s / %s, %s, device ID %s" % (
                            r["department_name"] or "no dept", r["job_name"] or "no job",
                            r["calendar_name"] or "default schedule", r["device_id_num"] or "-"),
                        "create")

        if self.do_device and "biometric.device.details" in self.env:
            st = "3. Device"
            for r in _read("06_biometric_device.csv"):
                hit = self.env["biometric.device.details"].search(
                    ["|", ("device_serial", "=", r["device_serial"]), ("name", "=", r["name"])], limit=1)
                add(st, "Biometric Device", r["name"],
                    "already exists (id=%s), left untouched" % hit.id if hit
                    else "new %s device at %s:%s (%s)" % (
                        r["vendor"], r["device_ip"], r["port_number"], r["connection_mode"]),
                    "skip" if hit else "create")

        if self.do_attendance:
            st = "4. Attendance"
            att_rows = _read("07_hr_attendance.csv")
            missing_emp, dup, new = set(), 0, 0
            for r in att_rows:
                emp = self._find_employee(r["employee_name"])
                if not emp:
                    if r["employee_name"] in pending_employees:
                        new += 1          # created by the Employees stage first
                    else:
                        missing_emp.add(r["employee_name"])
                    continue
                if self.env["hr.attendance"].search_count(
                        [("employee_id", "=", emp.id), ("check_in", "=", _dt(r["check_in"]))]):
                    dup += 1
                else:
                    new += 1
            for name in sorted(missing_emp):
                add(st, "Attendance", name,
                    "employee does not exist and the Employees stage would not create one - "
                    "their records would be skipped", "warn")
            if new:
                add(st, "Attendance", "%d record(s)" % new,
                    "would be created (%s to %s)" % (
                        min(r["check_in"] for r in att_rows)[:10],
                        max(r["check_in"] for r in att_rows)[:10]), "create")
            if dup:
                add(st, "Attendance", "%d record(s)" % dup,
                    "already present for the same employee and check-in time", "skip")
            if new:
                add(st, "Attendance", "Attendance Source",
                    "will read 'Manual Entry' on every imported record - it is computed from "
                    "raw device punches, which this export does not contain", "skip")

        self.env["tigerss.hr.import.preview.line"].create(rows)

        out = ["=" * 74, "PREVIEW - nothing has been written.", "=" * 74, ""]
        grand = {}
        for stage in sorted(counts):
            b = counts[stage]
            for k, v in b.items():
                grand[k] = grand.get(k, 0) + v
            out.append("%-24s create %-5d update %-5d unchanged %-5d warning %-5d" % (
                stage, b.get("create", 0), b.get("update", 0), b.get("skip", 0), b.get("warn", 0)))
        out += ["-" * 74,
                "%-24s create %-5d update %-5d unchanged %-5d warning %-5d" % (
                    "TOTAL", grand.get("create", 0), grand.get("update", 0),
                    grand.get("skip", 0), grand.get("warn", 0)), ""]
        out.append("Resolve the %d warning(s) below before importing."
                   % grand["warn"] if grand.get("warn")
                   else "No warnings. Click Import to apply exactly what is listed below.")
        out.append("=" * 74)
        self.write({"log": "\n".join(out), "state": "previewed"})
        return self._reload()

    # ------------------------------------------------------------------
    # IMPORT - idempotent get-or-create, one savepoint per row so a single
    # bad row cannot abort the batch.
    # ------------------------------------------------------------------
    def action_import(self):
        self.ensure_one()
        blockers = self._preflight()
        if blockers:
            raise UserError(_(
                "This database is not ready:\n\n%(list)s\n\nNothing has been imported.",
                list="\n".join("  • %s" % b for b in blockers)))
        self = self.sudo()
        lines = []

        def create(model, vals, label):
            try:
                with self.env.cr.savepoint():
                    rec = self.env[model].create(vals)
                lines.append("  + %s (id=%s)" % (label, rec.id))
                return rec
            except Exception as e:  # noqa: BLE001 - keep importing the rest
                lines.append("  ! %s FAILED - %s" % (label, e))
                return self.env[model]

        if self.do_structure:
            lines.append("== Departments ==")
            dept_rows = _read("01_hr_department.csv")
            # parents first, so a child never points at a department that does
            # not exist yet
            for _pass in range(2):
                for r in dept_rows:
                    if self._find_department(r["name"]):
                        continue
                    parent = self._find_department(r["parent_name"]) if r["parent_name"] else None
                    if r["parent_name"] and not parent:
                        continue  # picked up on the second pass
                    create("hr.department",
                           {"name": r["name"], "parent_id": parent.id if parent else False},
                           r["name"])
            lines.append("  %d department(s) present" % len(dept_rows))

            lines.append("== Job positions ==")
            for r in _read("02_hr_job.csv"):
                if self.env["hr.job"].search_count([("name", "=", r["name"])]):
                    continue
                dept = self._find_department(r["department_name"])
                create("hr.job", {"name": r["name"], "department_id": dept.id if dept else False},
                       r["name"])

            lines.append("== Work schedules ==")
            att_lines = _read("04_resource_calendar_attendance.csv")
            for r in _read("03_resource_calendar.csv"):
                if self._find_calendar(r["name"]):
                    lines.append("  = %s already existed" % r["name"])
                    continue
                cmds = [(0, 0, {"name": l["name"], "dayofweek": l["dayofweek"],
                                "hour_from": _f(l["hour_from"]), "hour_to": _f(l["hour_to"])})
                        for l in att_lines if l["calendar_name"] == r["name"]]
                # (5, 0, 0) wipes Odoo's auto-generated Mon-Fri default so it
                # cannot overlap the real shift hours
                create("resource.calendar",
                       {"name": r["name"], "tz": r["tz"] or "UTC",
                        "hours_per_day": _f(r["hours_per_day"], 8.0),
                        "attendance_ids": [(5, 0, 0)] + cmds},
                       "%s (%d line(s))" % (r["name"], len(cmds)))

        if self.do_employees:
            lines.append("== Employees ==")
            emp_rows = _read("05_hr_employee.csv")
            loc_cache = {}

            def work_location(name):
                if not name:
                    return False
                if name not in loc_cache:
                    loc = self.env["hr.work.location"].search([("name", "=", name)], limit=1)
                    if not loc:
                        # address_id is required on hr.work.location; the
                        # company's own partner is the sane default
                        loc = self.env["hr.work.location"].create({
                            "name": name, "address_id": self.env.company.partner_id.id})
                    loc_cache[name] = loc
                return loc_cache[name].id

            for r in emp_rows:
                vals = {
                    "department_id": self._find_department(r["department_name"]).id or False,
                    "job_title": r["job_title"] or False,
                    "mobile_phone": r["mobile_phone"] or False,
                    "work_phone": r["work_phone"] or False,
                    "work_email": r["work_email"] or False,
                    "tz": r["tz"] or False,
                }
                job = self.env["hr.job"].search([("name", "=", r["job_name"])], limit=1)
                if job:
                    vals["job_id"] = job.id
                cal = self._find_calendar(r["calendar_name"])
                if cal:
                    vals["resource_calendar_id"] = cal.id
                # sex/marital are delegated from hr.version in Odoo 19 and the
                # field is `sex` (there is no `gender`), so write them only when
                # the target database actually exposes them
                for fname in ("sex", "marital"):
                    if r.get(fname) and fname in self.env["hr.employee"]._fields:
                        vals[fname] = r[fname]
                if r["device_id_num"] and "device_id_num" in self.env["hr.employee"]._fields:
                    vals["device_id_num"] = r["device_id_num"]
                loc = work_location(r["work_location_name"])
                if loc:
                    vals["work_location_id"] = loc

                emp = self._find_employee(r["name"])
                dup = self._find_employee_by_device_id(r["device_id_num"])
                dup = dup if dup and dup != emp else self.env["hr.employee"]
                if dup:
                    lines.append("  ! %s: device ID %s already belongs to %s (id=%s) - not set"
                                 % (r["name"], r["device_id_num"], dup.name, dup.id))
                if emp:
                    fill = {k: v for k, v in vals.items() if v and not emp[k]}
                    if dup:
                        fill.pop("device_id_num", None)
                    if fill:
                        try:
                            with self.env.cr.savepoint():
                                emp.write(fill)
                            lines.append("  ~ %s: filled in %s" % (r["name"], ", ".join(fill)))
                        except Exception as e:  # noqa: BLE001
                            lines.append("  ! %s update FAILED - %s" % (r["name"], e))
                    else:
                        lines.append("  = %s already complete" % r["name"])
                elif dup:
                    lines.append("  ! %s SKIPPED - device ID conflict, see above" % r["name"])
                else:
                    create("hr.employee", dict(vals, name=r["name"]), r["name"])

            # second pass: manager and coach are employees themselves, so they
            # can only be linked once everyone exists
            linked = 0
            for r in emp_rows:
                emp = self._find_employee(r["name"])
                if not emp:
                    continue
                link = {}
                mgr = self._find_employee(r["manager_name"]) if r["manager_name"] else None
                coach = self._find_employee(r["coach_name"]) if r["coach_name"] else None
                if mgr and mgr != emp and not emp.parent_id:
                    link["parent_id"] = mgr.id
                if coach and coach != emp and not emp.coach_id:
                    link["coach_id"] = coach.id
                if link:
                    try:
                        with self.env.cr.savepoint():
                            emp.write(link)
                        linked += 1
                    except Exception as e:  # noqa: BLE001
                        lines.append("  ! %s manager/coach FAILED - %s" % (r["name"], e))
            lines.append("  %d employee(s) linked to a manager/coach" % linked)

        if self.do_device:
            lines.append("== Biometric device ==")
            for r in _read("06_biometric_device.csv"):
                Dev = self.env["biometric.device.details"]
                if Dev.search_count(["|", ("device_serial", "=", r["device_serial"]),
                                     ("name", "=", r["name"])]):
                    lines.append("  = %s already existed, left untouched" % r["name"])
                    continue
                # "vendor" only exists on the merged dotbd_hr_zkteco_hikvision model -
                # dotbd_hr_hikvision_attendance_suite is Hikvision-only and has no such
                # field, so it is dropped rather than raising "Invalid field 'vendor'"
                vals = {k: r[k] for k in ("name", "vendor", "device_ip", "device_username",
                                          "device_password", "device_serial", "mac_address",
                                          "attendance_mode", "time_sync_method",
                                          "custom_timezone", "connection_mode",
                                          "cron_download_mode")
                        if r.get(k) and k in Dev._fields}
                vals["port_number"] = int(_f(r["port_number"], 80))
                vals["use_https"] = r["use_https"] == "True"
                dev = create("biometric.device.details", vals, r["name"])
                if dev:
                    lines.append("    NOTE: the push/listening endpoint is generated by this "
                                 "database - re-register the device against this server before "
                                 "expecting live punches.")

        if self.do_attendance:
            lines.append("== Attendance ==")
            Att = self.env["hr.attendance"]
            created = skipped = failed = 0
            for r in _read("07_hr_attendance.csv"):
                emp = self._find_employee(r["employee_name"])
                if not emp:
                    lines.append("  ! %s: employee not found, record skipped" % r["employee_name"])
                    failed += 1
                    continue
                ci = _dt(r["check_in"])
                if Att.search_count([("employee_id", "=", emp.id), ("check_in", "=", ci)]):
                    skipped += 1
                    continue
                vals = {"employee_id": emp.id, "check_in": ci}
                co = _dt(r["check_out"])
                if co:
                    vals["check_out"] = co
                # attendance_source and late_check_in are STORED COMPUTED fields:
                # the first derives from linked device punches (which are not in
                # the export), the second recalculates against the employee's
                # shift. Writing them here would be silently discarded, so they
                # are deliberately left to Odoo - see the note logged below.
                for fname, val in (("dotbd_close_type", r["dotbd_close_type"]),
                                   ("dotbd_needs_review", r["dotbd_needs_review"] == "True"),
                                   ("dotbd_original_check_in", _dt(r["dotbd_original_check_in"])),
                                   ("dotbd_original_check_out", _dt(r["dotbd_original_check_out"]))):
                    if val and fname in Att._fields:
                        vals[fname] = val
                try:
                    with self.env.cr.savepoint():
                        Att.create(vals)
                    created += 1
                except Exception as e:  # noqa: BLE001
                    lines.append("  ! %s %s FAILED - %s" % (r["employee_name"], r["check_in"], e))
                    failed += 1
            lines.append("  %d created, %d already present, %d failed" % (created, skipped, failed))
            lines.append("  Close type, HR-review flag and the original check-in/out times are "
                         "carried over exactly.")
            lines.append("  NOTE: 'Attendance Source' will read Manual Entry on every imported "
                         "record. It is computed from the linked raw device punches, and those "
                         "punch records are not part of this export - so there is genuinely no "
                         "device punch behind them in this database. Counted late minutes are "
                         "likewise recomputed against each employee's shift rather than copied.")

        lines.append("")
        lines.append("IMPORT COMPLETE. You can uninstall this module now - the records it "
                     "created stay in the database.")
        self.write({"log": "\n".join(lines), "state": "done"})
        return self._reload()

    def _reload(self):
        return {"type": "ir.actions.act_window", "res_model": self._name,
                "view_mode": "form", "res_id": self.id, "target": "new"}


class TigerSSHrImportPreviewLine(models.TransientModel):
    _name = "tigerss.hr.import.preview.line"
    _description = "Tiger SS - HR Import Preview Line"
    _order = "sequence, id"

    wizard_id = fields.Many2one("tigerss.hr.import.wizard", required=True,
                                ondelete="cascade", index=True)
    sequence = fields.Integer(default=10)
    stage = fields.Char(readonly=True)
    model_label = fields.Char("Record Type", readonly=True)
    name = fields.Char("Record", readonly=True)
    detail = fields.Char("Details", readonly=True)
    operation = fields.Selection(
        [("create", "Create"), ("update", "Update"),
         ("skip", "Unchanged"), ("warn", "Warning")], "Action", readonly=True)
