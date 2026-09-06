#!/usr/bin/env python3
"""Rebuild data/*.csv from the raw Odoo exports of the test database.

Run from anywhere:  python3 tools/build_data.py /path/to/export/dir

The exports are Odoo list exports, which means display names rather than
external ids, computed columns that cannot be written back, and blank
"continuation" rows carrying one2many sub-records. This turns them into
narrow, import-shaped files that reference each other by a stable key.
"""
import csv
import os
import re
import sys

SRC = sys.argv[1] if len(sys.argv) > 1 else "/home/odoo-dbsl/Downloads/odoo"
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

F_DEPT = "Department (hr.department).csv"
F_CAL = "Resource Working Time (resource.calendar).csv"
F_EMP = "Employee (hr.employee) (1).csv"
F_ATT = "Attendance (hr.attendance).csv"
F_DEV = "Biometric Device Details - Enhanced (biometric.device.details).csv"

STD_CALENDAR = "Standard 40 hours/week"   # Odoo's own default, never recreated


def read(fname):
    with open(os.path.join(SRC, fname), encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def write(fname, fieldnames, rows):
    path = os.path.join(OUT, fname)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)
    print("  %-38s %d row(s)" % (fname, len(rows)))


def clean(v):
    """Exports wrap values that look like formulas/numbers in a leading
    apostrophe (Excel's text escape); strip it."""
    v = (v or "").strip()
    return v[1:].strip() if v.startswith("'") else v


def leaf(path):
    """'Management / Accounts / Inventory' -> 'Inventory'."""
    return (path or "").split("/")[-1].strip()


def parent_of(path):
    """'Management / Accounts / Inventory' -> 'Accounts'."""
    parts = [p.strip() for p in (path or "").split("/") if p.strip()]
    return parts[-2] if len(parts) > 1 else ""


def main():
    os.makedirs(OUT, exist_ok=True)
    print("Building data/ from %s" % SRC)

    # ---- 01 departments -------------------------------------------------
    depts = []
    for r in read(F_DEPT):
        name = clean(r.get("Department Name"))
        if not name:
            continue
        depts.append({"name": name, "parent_name": leaf(clean(r.get("Parent Department")))})
    write("01_hr_department.csv", ["name", "parent_name"], depts)
    dept_names = {d["name"] for d in depts}

    # ---- 02 jobs (derived: the export has no separate hr.job file) -------
    emp_rows = [r for r in read(F_EMP) if clean(r.get("Employee Name"))]
    jobs, seen = [], set()
    for r in emp_rows:
        job = clean(r.get("Job"))
        dept = leaf(clean(r.get("Department")))
        if not job or (job, dept) in seen:
            continue
        seen.add((job, dept))
        jobs.append({"name": job, "department_name": dept if dept in dept_names else ""})
    write("02_hr_job.csv", ["name", "department_name"], jobs)

    # ---- 03/04 calendars + their working-time lines ----------------------
    # The export names each line ("Monday Morning") but never its hours, so
    # the shift hours are parsed out of the calendar name itself. Each one is
    # cross-checked against the exported Hours per Week before being written.
    cals, lines = [], []
    for r in read(F_CAL):
        name = clean(r.get("Name"))
        if not name or name == STD_CALENDAR:
            continue
        m = re.search(r"(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})", name)
        if not m:
            print("  ! skipped calendar with no parseable hours: %s" % name)
            continue
        h_from = int(m.group(1)) + int(m.group(2)) / 60.0
        h_to = int(m.group(3)) + int(m.group(4)) / 60.0
        friday_off = "friday off" in name.lower()
        days = [("0", "Monday"), ("1", "Tuesday"), ("2", "Wednesday"), ("3", "Thursday"),
                ("5", "Saturday"), ("6", "Sunday")]
        if not friday_off:
            days.insert(4, ("4", "Friday"))
        expected = float(r.get("Hours per Week") or 0)
        actual = (h_to - h_from) * len(days)
        if expected and abs(actual - expected) > 0.01:
            print("  ! %s: derived %.1f h/week but export says %.1f - CHECK" % (name, actual, expected))
        cals.append({"name": name, "tz": clean(r.get("Timezone")) or "UTC",
                     "hours_per_day": "%.2f" % (h_to - h_from)})
        for dow, label in days:
            lines.append({"calendar_name": name, "name": label,
                          "dayofweek": dow, "hour_from": "%.2f" % h_from, "hour_to": "%.2f" % h_to})
    write("03_resource_calendar.csv", ["name", "tz", "hours_per_day"], cals)
    write("04_resource_calendar_attendance.csv",
          ["calendar_name", "name", "dayofweek", "hour_from", "hour_to"], lines)

    # ---- 05 employees ---------------------------------------------------
    SEX = {"Male": "male", "Female": "female", "Other": "other"}
    MARITAL = {"Single": "single", "Married": "married", "Cohabitant": "cohabitant",
               "Widower": "widower", "Divorced": "divorced"}
    emps = []
    for r in emp_rows:
        emps.append({
            "name": clean(r.get("Employee Name")),
            "department_name": leaf(clean(r.get("Department"))),
            "job_name": clean(r.get("Job")),
            "job_title": clean(r.get("Job Title")),
            "calendar_name": clean(r.get("Working Hours")),
            "work_phone": clean(r.get("Work Phone")),
            "mobile_phone": clean(r.get("Work Mobile")),
            "work_email": clean(r.get("Email")),
            "device_id_num": clean(r.get("Hikvision Device User ID")),
            "sex": SEX.get(clean(r.get("Gender")), ""),
            "marital": MARITAL.get(clean(r.get("Marital Status")), ""),
            "tz": clean(r.get("Timezone")),
            "work_location_name": clean(r.get("Work Location")),
            "manager_name": clean(r.get("Manager")),
            "coach_name": clean(r.get("Coach")),
        })
    write("05_hr_employee.csv", list(emps[0].keys()), emps)

    # ---- 06 biometric device -------------------------------------------
    # Runtime state (status, counters, last-download, clock drift) and the
    # push endpoint are deliberately NOT carried over: the endpoint encodes
    # the source database's own URL and must be regenerated on the target.
    ATT_MODE = {"Auto Per Day (First Punch = In, Last Punch = Out)": "auto_per_day",
                "Auto Mode (Auto Check-in/Check-out)": "auto",
                "Traditional Mode (Use Device Punch Type)": "traditional",
                "Traditional Per Day (One Check-in & One Check-out Per Day)": "traditional_per_day"}
    SYNC = {"Custom Timezone": "custom", "Odoo User Timezone": "odoo",
            "Server Timezone (UTC)": "server", "Manual Time": "manual"}
    CONN = {"Hybrid (Push Attendance + ISAPI Control)": "hybrid",
            "Hybrid (Push/ADMS Attendance + Direct Control)": "hybrid",
            "Direct Connection (PyZK / ISAPI)": "direct",
            "Push Connection (Hikvision Event Notification)": "push",
            "Cloud Connection (ZKTeco ADMS Push)": "adms"}
    CRON = {"Current Week Only": "weekly", "All Records (Full Download)": "all",
            "Current Month Only": "current_month", "Today Only": "today"}
    devs = []
    for r in read(F_DEV):
        if not clean(r.get("Name")):
            continue
        devs.append({
            "name": clean(r.get("Name")),
            "vendor": "hikvision",
            "device_ip": clean(r.get("Device IP")),
            "port_number": clean(r.get("Port Number")) or "80",
            "device_username": clean(r.get("Username")),
            "device_password": clean(r.get("Password")),
            "use_https": "True" if clean(r.get("Use HTTPS")) == "True" else "False",
            "device_serial": clean(r.get("Device Serial Number")) or clean(r.get("Serial Number")),
            "mac_address": clean(r.get("MAC Address")),
            "attendance_mode": ATT_MODE.get(clean(r.get("Attendance Mode")), "auto_per_day"),
            "time_sync_method": SYNC.get(clean(r.get("Time Sync Method")), "custom"),
            "custom_timezone": clean(r.get("Custom Timezone")) or "UTC",
            "connection_mode": CONN.get(clean(r.get("Connection Mode")), "hybrid"),
            "cron_download_mode": CRON.get(clean(r.get("Scheduled Download Mode")), "weekly"),
        })
    write("06_biometric_device.csv", list(devs[0].keys()), devs)

    # ---- 07 attendance --------------------------------------------------
    SRC_MAP = {"Biometric Device": "biometric", "Manual Entry": "manual",
               "Mobile App": "mobile_app", "Web Browser": "web", "System Generated": "system"}
    CLOSE = {"Real Device Punch": "device", "Auto — Last Real Punch": "auto_last_punch",
             "Auto — Shift/Roster End": "auto_shift_end", "Auto — End of Day (23:59)": "auto_eod",
             "Assumed Check-In (was missing)": "assumed_check_in",
             "Manual HR Correction": "manual_correction"}
    atts = []
    for r in read(F_ATT):
        emp = clean(r.get("Employee"))
        ci = clean(r.get("Check In"))
        if not emp or not ci:
            continue
        atts.append({
            "employee_name": emp,
            "check_in": ci,
            "check_out": clean(r.get("Check Out")),
            "attendance_source": SRC_MAP.get(clean(r.get("Attendance Source")), "biometric"),
            "dotbd_close_type": CLOSE.get(clean(r.get("Close Type")), ""),
            "late_check_in": clean(r.get("Counted Late Time (Minutes)")) or "0",
            "dotbd_original_check_in": clean(r.get("Original Check-In")),
            "dotbd_original_check_out": clean(r.get("Original Check-Out")),
            "dotbd_needs_review": "True" if clean(r.get("Needs HR Review")) == "True" else "",
        })
    atts.sort(key=lambda a: (a["employee_name"], a["check_in"]))
    write("07_hr_attendance.csv", list(atts[0].keys()), atts)
    print("done.")


if __name__ == "__main__":
    main()
