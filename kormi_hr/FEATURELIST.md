# Kormi HR — Feature List

Kormi HR is a mobile HR app built on **Odoo ERP**. It is two parts:

- **App** (`kormi_hr/app`, Flutter, Android/iOS) — one app for employees, managers and HR.
- **Backend module** (`kormi_hr/addons/dotbd_kormi_hr`, version 1.7.0) — installed in Odoo 18.0, 19.0 or 19.5.

It works with plain Odoo (Employees, Attendances, Time Off). It unlocks more when one of the
Dot BD attendance suites is installed:

| Module | Adds |
|---|---|
| `dotbd_hr_zk_attendance_suite` | ZKTeco devices, attendance dashboard, review, reports |
| `dotbd_hr_hikvision_attendance_suite` | Hikvision devices, attendance dashboard, review, reports |
| `dotbd_hr_zkteco_hikvision` | Both device families in one module (includes everything of the two above; they cannot be installed next to it) |

Everything that needs a suite is **hidden** when no suite is installed.

---

## Who sees what

- **Internal users** (Odoo users) — see and do what their own Odoo groups allow:
  Attendances, Employees, Time Off, Recruitment, and the suite groups
  (Attendance Officer / Manager / Administrator).
- **Portal users** — see and do only what their **Mobile Access Grant** allows
  (own attendance, check-in from mobile, view team, request / approve leave,
  view review, download reports, payroll …), inside the grant's scope
  (self, team, department, company or chosen employees).
- A plain employee never sees team screens, dashboards or KPIs.

---

## Sign-in and security

- Server address + database, then email/password (or a mobile token).
- Biometric unlock, 2-factor authentication, company switcher.
- Every portal action is written to the **Mobile Audit Log**.
- Mock-location and rooted-device blocking (configurable).

## Home / My day

- Greeting, today's working time with a **live timer**, overtime colour.
- **Check in / Check out** with GPS and IP recorded.
  - Location off → "Turn on location" prompt, then the check-in continues.
  - **Geofence**: outside the allowed area the check-in is refused with the distance
    ("You are 2223 m from Head Office (allowed 200 m)").
- At a glance: yesterday's hours, leave balance, requests, payslip, next leave.

## Offline mode

- Everything viewed in the last **7 days** is kept on the phone and shown when there is no
  internet, under a red banner "No internet · showing data saved 3 min ago".
- When the connection returns the banner turns green, disappears, and screens refresh.
- **Offline check-in / check-out**: without internet the app asks
  "Record this check-in now?", keeps the phone time and GPS (or why there is none),
  shows "Saved offline · waiting to sync", and sends it when back online
  ("Sent to Odoo: Check-in at 08:41 PM").
  - Odoo stores it at the tapped time, marked **Offline**, with the time it reached the
    server, the GPS state and a note — managers see an Offline badge and filter.
  - Refused: future time, older than the limit (72 h, configurable), already checked in,
    nothing open to check out, overlaps. Can be switched off in settings.
- **Offline time off**: requests, approvals and refusals are kept and sent later the same way
  (attachments need a connection).
- Nothing is sent twice when sending is retried.

## Attendance (tab)

- Attendance list with search, filters, group by month / employee, create and edit.
- Shortcut strip (only what the user may use):
  - **Working today** — live board of present / absent / late with timers.
  - **Attendance map** — geofence circles, check-in/out pins, list, "Open in Google Maps",
    correct an attendance (with rights). Own points for everyone, team for managers.
  - **Attendance reports** — worked hours and trends, bar and line charts.
  - **Attendance dashboard** *(suite)* — today's KPIs (total, present, absent, on leave, late,
    fines), roster, charts, **monthly grid** (P / A / L / W / H / LT) with filters by month,
    year, department, device, work location, employee; top present / absent / late / leave;
    names fixed while days scroll; **tap a day** for status, in/out, hours, late minutes,
    leave type and **Open attendance**; download Excel.
  - **Attendance review** *(suite)* — flagged punches (auto-closed, duplicates…):
    approve or correct; portal users per grant.
  - **Report downloads** *(suite)* — Excel attendance reports saved to the phone.
  - **Device manager** *(suite, device rights)* — ZKTeco / Hikvision devices: status, users,
    records, test connection, refresh info, download attendance, sync time, sync users,
    live capture, restart (with confirmation), add device; device logs.

## Approvals (tab)

- Calendar, time-off requests, allocation requests: approve / validate / refuse.
- Shortcut strip: **Time off**, **Allocations & accrual plans**, **Public holidays**,
  **Mandatory days**.

## Team (tab)

- Team members with details (managers / people with team rights).

## Time off (employees)

- Balances, own requests, request time off with attachment, calendar.
- **Balance cards, one per leave type** (Casual, Sick, Paternity, Annual…), the way Odoo's
  Time Off screen opens: amount available in large type, in the type's own unit (hours read
  "40:00", days read "14"); tap for Allocated / Approved / Pending / Available and the
  allocation's expiry. On My time off, the Approvals calendar tab and the portal Time off
  screen.
- **Who sees whose cards:** everyone (portal or internal) sees their own. Managers also get
  **Team balances** — every person in their team with their cards (Time Off officers: the
  company; a Time Off approver: the employees they approve; a line manager: direct reports; a
  portal manager: their grant's scope). A plain employee can never read a colleague's.
- Works on Odoo 18, 19, 19.5 and 20.

## Notifications

- **Time-off request** → the approver, manager, department manager and portal managers
  covering the employee get a phone notification and an in-app pop-up.
  Internal users can **Approve / Refuse** right from the pop-up; portal managers are informed.
- **Decision** → the employee gets a notification and pop-up (approved / refused /
  waiting for final approval).
- **Public holidays and mandatory days** → pop-up at login for the coming days, and phone
  reminders a set number of days before and on the last working day before (during working
  hours), even with the app closed. Timing and switches in Kormi settings.

## Recruitment *(internal users, when Odoo Recruitment is installed)*

- Shown to Odoo's Recruitment Interviewer, Officer and Manager groups (More › Recruitment and
  HR workspace).
- Job positions with new applications, applications, to recruit, hired and published state.
- Applications by stage with counts and search; stars, status (in progress / hired / refused).
- Application detail: contact (e-mail, phone, LinkedIn), recruiter, interviewers, degree,
  availability, tags, salaries, hire date, notes, activity history.
- Open the CV and other files in the phone's own viewer.
- Officers and managers move applications between stages and set the evaluation stars;
  anyone with access adds notes. Odoo's own rights decide every change.
- New applications notify recruiters with ONE notification and pop-up per batch, however the
  CVs arrived (e-mail, website, entered in Odoo): "12 people applied" with a count per job, or
  "New application: name" for one. More arriving before it is read update the same
  notification; "View applications" opens the list. Interviewers hear only about their jobs.
  Switch in Kormi HR › Settings › Recruitment.
- Works on Odoo 18, 19 and 19.5.

## Payroll *(when installed)*

- **Whichever payroll the database has**: Odoo's own payroll (Enterprise) or **Dot BD payroll**
  from the ZKTeco / Hikvision suites (Community). Detected automatically; can be pinned in the
  Kormi settings.
- My payslips: net total, draft / confirmed / paid counts, filter by state.
- Payslip detail: gross, deductions, net, paid and remaining; salary template and batch; the
  attendance behind it (working / present / absent days, late count and minutes, leave, public
  holidays, worked hours); Earnings / Deductions / All lines with each line's calculation note.
- For HR (per rights / grant): payslip batches, salary templates, and for Odoo payroll also
  structures, rules and contracts.
- Hidden entirely when there is no payroll, or when the user has no payroll rights.

## Timesheets *(when the Timesheets app is installed)*

- My timesheets: hours this week and day by day, recent entries grouped by day with project,
  task and description.
- Log time from the phone: project, hours, date, description.
- Hidden when Timesheets is not installed or switched off in the Kormi settings.

## HR workspace (More)

- The complete list of HR tools this user may open, including payroll.

## More

- My attendance, my time off, my profile (edit own contact details), settings
  (language, security), **My company** (company details from Odoo), About.

## About

- Kormi HR is built on Odoo ERP; Dot BD Solutions Limited, author, licence, website, email,
  social links, all Odoo modules.
- Each attendance suite: Installed / Included / Not installed, and what it unlocks in the app.
- Open-source acknowledgement: "Built with open source from Cybrosys Technologies. Thank you." 

## Look and feel

- Light theme, Kormi colours, clean screens — only what the user has rights for is shown.
- Languages from Odoo; dates and numbers per language.

---

## Backend (Odoo) settings — Kormi HR › Configuration › Settings

- Mobile check-in on/off, enforce geofence, show sites on map.
- Portal edits need approval, mock location / rooted device blocking, tokens.
- Offline check-in: allow, maximum age, send to HR review.
- Notifications: time-off requests / decisions, holidays, mandatory days, reminder days and
  times, pop-up window, look-ahead.
- Geofences: global and per-employee sites with radius; per employee "use global
  geofences" and "remote check-in allowed".
- Mobile Access Grants, enrolled devices, audit log, app notifications.
- What the app shows: payroll source (whichever is installed / Odoo payroll / Dot BD payroll /
  off), show timesheets, show time-off balances.
