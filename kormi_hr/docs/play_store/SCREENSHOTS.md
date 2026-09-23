# Play Store screenshots

All taken against the Odoo 19 demo database `kormi_demo_19` — 61 demo
employees, demo email addresses, no customer data. Never take a screenshot
against a customer's live database.

Play Console keeps a separate set per form factor. Phone is required; tablet,
Chromebook and XR are optional, but filling tablet and Chromebook stops Google
showing the "not optimised for this device" warning on those store listings.

## Phone — `assets/screenshots/` (1080 × 1920)

| File | Screen | Suggested caption |
|---|---|---|
| `01_overview.png` | Manager Overview | Today at a glance: present, on leave, late |
| `02_attendance.png` | Attendance, grouped by month | Every punch, month by month |
| `03_team.png` | Team list | Your people, searchable |
| `04_approvals.png` | Approvals | Approve time off in a tap |
| `05_hr_workspace.png` | HR workspace | 22 HR tools in one place |
| `06_attendance_dashboard.png` | Attendance dashboard | Charts, fines and a month at a glance |
| `07_welcome.png` | Welcome / server address | Point it at your own Odoo |
| `08_sign_in.png` | Sign in | Your workplace. Your account. |

## 7-inch tablet — `assets/screenshots_tablet_7/` (1200 × 1920)

`01_overview`, `02_attendance` (dashboard), `03_team`, `04_time_off`.

## 10-inch tablet — `assets/screenshots_tablet_10/` (1600 × 2560)

`01_overview`, `02_attendance` (dashboard), `03_team`, `04_time_off`.
The KPI cards lay out four across and the monthly attendance grid shows 22 days
without scrolling — this is the set that best shows the tablet layout.

## Chromebook — `assets/screenshots_chromebook/` (1920 × 1080, landscape, 16:9)

`01_overview`, `02_attendance_dashboard`, `03_team`, `04_time_off`.

## Android XR

Not produced. XR assets have to come from an XR device or the XR emulator
image, neither of which is installed here, and the app has no XR-specific
layout — so there is nothing honest to show. The section is optional; leave it
empty.

## Re-taking them

One emulator is enough — resize it instead of creating a second AVD (two
running emulators are slow):

```bash
adb shell wm size 1600x2560 && adb shell wm density 240   # 10-inch tablet
adb shell wm size 1200x1920 && adb shell wm density 213   # 7-inch tablet
adb shell wm size 1920x1080 && adb shell wm density 160   # Chromebook
adb shell wm size reset && adb shell wm density reset     # back to phone
```

Relaunch the app after each resize, then
`adb exec-out screencap -p > <name>.png`.

Keep the status bar as it is — Google accepts it, and it looks like a real
device.
