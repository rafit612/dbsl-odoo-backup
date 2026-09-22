# Play Store screenshots

Taken on a phone-sized emulator (1080 × 1920, well inside Google's 320–3840 px
limits) against the Odoo 19 demo database `kormi_demo_19` — 61 demo employees,
demo email addresses, no customer data.

| File | Screen | Suggested caption |
|---|---|---|
| `01_overview.png` | Manager Overview | Today at a glance: present, on leave, late |
| `02_attendance.png` | Attendance, grouped by month | Every punch, month by month |
| `03_team.png` | Team list | Your people, searchable |
| `04_approvals.png` | Approvals | Approve time off in a tap |

Two are the minimum; all four are worth uploading. If you want more later, the
ones that sell the app best are **My payslips** (payroll) and **My time off**
(the balance cards) — both need a server with demo payroll and allocations.

## Re-taking them

1. Start an Odoo with demo data and the module installed.
2. Install the debug build and sign in to that server.
3. `adb shell screencap -p /sdcard/s.png && adb pull /sdcard/s.png <name>.png`

Keep the status bar as it is — Google accepts it, and it looks like a real
phone. Never take a screenshot against a customer's live database.
