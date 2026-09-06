# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
#    PRIVATE - NOT FOR DISTRIBUTION.
#    Contains one client's real employee records, device credentials and
#    attendance history. Never publish to the Odoo Apps Store or any public
#    index.
#
################################################################################
{
    'name': 'Tiger SS - HR & Attendance Data (PRIVATE)',
    'version': '19.0.1.0.0',
    'category': 'Human Resources',
    'summary': "One-click migration of the prepared Tiger SS employees, shift "
               "schedules, Hikvision device and attendance history. Install, "
               "preview, import, uninstall.",
    'description': """
Tiger SS - HR & Attendance Data (PRIVATE)
==========================================

Everything is already bundled. Install this module, open the wizard, click
Preview to check, click Import, then uninstall it.

**Employees > Configuration > Import HR & Attendance Data**
(also under **Attendances > Configuration**)

What it loads
-------------
* 6 departments, with their hierarchy
* 12 job positions
* 5 shift work schedules, with their working-time lines
* 17 employees - department, job, shift, phone, timezone, work location,
  biometric device user ID, and their manager/coach links
* 1 Hikvision biometric device - IP, port, credentials, serial, sync settings
* 123 attendance records (30 Jul - 30 Aug 2026), with source, close type,
  counted late minutes and HR-review flags

Safety
------
Preview resolves every row against this database first and reports it as
Create / Update / Unchanged / Warning without writing anything. The import is
idempotent - re-running matches existing records and leaves them alone - and
each row is written in its own savepoint, so one bad row cannot abort the rest.

Uninstalling does NOT remove the records it created.

What is NOT carried over
------------------------
* **Attendance Source** reads "Manual Entry" on every imported record. It is a
  computed field derived from the raw device punch records, and those are not
  part of this export - so there genuinely is no device punch behind them in
  the target database. Export ``hikvision.machine.attendance`` as well if that
  link matters to you.
* **Counted late minutes** are recomputed by Odoo against each employee's
  imported shift, rather than copied from the source.

Close type, the HR-review flag and the original check-in/out times ARE carried
over exactly.

Note on the device
------------------
The push/listening endpoint is deliberately NOT copied: it encodes the source
database's own URL. Re-register the device against this server after importing.

CONTAINS REAL CLIENT DATA - employee names, phone numbers and device
credentials. Keep it private.
""",
    'author': 'Dot BD Solutions Limited',
    'company': 'Dot BD Solutions Limited',
    'maintainer': 'Rafiur Rahman Rafit',
    'website': "https://dotbdsolutions.com",
    'depends': ['hr', 'hr_attendance', 'dotbd_hr_hikvision_attendance_suite'],
    'data': [
        'security/ir.model.access.csv',
        'wizard/hr_data_import_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
    'license': 'OEEL-1',
}
