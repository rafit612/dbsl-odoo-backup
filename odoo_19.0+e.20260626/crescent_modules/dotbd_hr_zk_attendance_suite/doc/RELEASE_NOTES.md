## Module <hr_zk_attendance>

#### 31.10.2026
#### Version 19.0.8.15.1
##### FIX

- **Attendances > Management export.** The file now comes out sorted by employee,
  also with "select all" (Odoo's export ignored the list order).
- Saved attendance export templates are updated on upgrade: Check In and Check Out
  become separate date and time columns, Late Check becomes late minutes, and
  Device Punches becomes Check In Device and Check Out Device. Device Punches was
  what spread one attendance over several rows and left the others blank.
- Management list shows Employee Code, and date and time in separate columns.

## Module <hr_zk_attendance>

#### 30.10.2026
#### Version 19.0.8.15.0
##### FIX

- **Device filter now filters people, not only days.** Generate Report (all
  report types) and Employee Attendance Sheet (Excel, PDF, combined and
  individual) list only the employees who punched on the selected device(s) in
  the period. It works with date, department, work location and employee
  filters. A device with no punches in the period shows a clear message.
- Dashboard **Download Excel** opens the sheet window with the dashboard's
  device, work location, department, employee and month already filled in.

- A module update no longer switches the biometric scheduled jobs back on. Before
  this, every update re-enabled them, including on neutralized staging copies,
  which then tried to reach the real devices.

##### ADD

- **Employee Code** column in the Summary and Detailed reports and the Employee
  Attendance Sheet, next to Device ID. Read from `employee_code` when another
  module provides it, otherwise Badge ID / Identification No.
- **Punch Report** report type: Sr. No., Employee Code, Employee Name,
  Department, Punch Date, Punch Time, Punch Type, Device, sorted by employee.
- `hr.attendance`: stored `check_in_date`, `check_in_time`, `check_out_date`,
  `check_out_time`, `check_in_device_id`, `check_out_device_id`, so an export
  has one row per attendance.
- Attendances > Management: sorted by employee, Late (min) and device columns,
  search and group by device. Summary and Detailed reports sort by employee.
- **Org chart by Department or Work Location**, with both filters combining;
  one chart per group showing its reporting line. Boxes can show department and
  work location; a manager outside the group shows as "Reports to".
- Work Locations filter on the Employee Attendance Sheet.

## Module <hr_zk_attendance>

#### 10.09.2026
#### Version 19.0.8.13.0
##### ADD

- **New Connection Mode: BioTime Server (Pull)**. For clients who already run
  a ZKTeco BioTime server and want Odoo to pull from it instead of switching
  devices to push via ADMS. Odoo authenticates against BioTime's
  `/jwt-api-token-auth/` endpoint and polls `/iclock/api/transactions/` for a
  device's mapped terminal serial on a 15-minute cron (`_cron_fetch_biotime`)
  — far tighter than Odoo Enterprise's own equivalent module
  (`hr_attendance_zkteco`), which polls every 12h and requires a manual
  "Process" click before punches become attendance records. Punches pulled
  from BioTime are converted to pyzk-shaped stand-ins and run through the
  exact same `_process_attendance_from_list()` pipeline Direct-mode uses, so
  employee matching, duplicate handling and hr.attendance pairing behave
  identically across Direct/ADMS/BioTime.
- **Hybrid + BioTime**: a new "Also Pull From BioTime" toggle lets a device in
  Hybrid mode (ADMS push + PyZK control) also be polled via BioTime at the
  same time, for sites where the same physical device already reports to an
  existing BioTime server.
- New fields on `biometric.device.details`: `biotime_server_url`,
  `biotime_email`, `biotime_password`, `biotime_company`,
  `biotime_terminal_sn`, `biotime_fetch_days`, `biotime_last_sync`,
  `biotime_last_error`, `hybrid_enable_biotime`. New buttons: Test Connection,
  Fetch Now.

## Module <hr_zk_attendance>

#### 22.08.2026
#### Version 19.0.8.12.0
##### ADD / FIX

- **Create/Sync User on Device**: a new button on the employee form queues
  the ADMS command to create or update just that one employee's PIN and
  name on their ZKTeco device(s), instead of only being able to push the
  entire company roster at once from the device form's "Sync Users" button.
- **Retry**: a command the device explicitly rejected (a non-zero Return
  code on /iclock/devicecmd) previously had no way to be retried — the
  automatic sweeper only re-queues commands that timed out waiting for
  acknowledgement, a different failure mode. A new Retry button (list and
  form) gives a rejected command a fresh dispatch attempt budget.
- **Fixed**: "Sync Users" on the device form (and the new per-employee
  button) now only queues commands for employees in that device's own
  company. Previously it queued a sync command for every employee in the
  database with any Device User ID set, regardless of company.

## Module <hr_zk_attendance>

#### 21.08.2026
#### Version 19.0.8.11.16
##### FIX

- **Device timezone detection no longer drifts with DST.** The offset a device
  reports is a fixed number of hours and carries no daylight-saving rule, but
  it was being mapped onto DST-observing city zones (UTC-6 became
  America/Chicago, which is UTC-6 in January and UTC-5 in July). Any site whose
  detected offset landed on such a zone had its punches read an hour out for
  half the year. The map now uses fixed Etc/GMT zones; the half-hour zones that
  have no Etc/GMT equivalent were checked and none of them observes DST.
- **Copy Users Between Devices works on a pyzk2 install.** The wizard imported
  only `pyzk`, with no fallback to the maintained `pyzk2` fork that
  requirements.txt actually asks for — so on a normal install the device layer
  worked while the transfer wizard silently disabled itself and logged "pyzk
  library not installed". It now accepts either, and says so accurately when
  neither is present.

#### 26.03.2025
#### Version 18.0.1.0.0
##### ADD

- Initial commit for Biometric Device Integration
