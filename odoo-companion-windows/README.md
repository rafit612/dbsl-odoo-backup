# Odoo Companion for Windows

A native **Windows 10/11** desktop app that connects directly to your own **Odoo**
server and gives you live desktop (toast) notifications, a full multi-module dashboard
with charts, a background task timer, and a system-tray indicator — without a browser.

This is the Windows port of the Linux app. It **reuses the exact same Odoo client and
business logic** (`client.py`, `features.py` are byte-identical to the Linux build); only
the shell differs:

| Concern | Linux build | Windows build |
|--------|-------------|---------------|
| GUI toolkit | GTK4 / Libadwaita | **PySide6 (Qt)** |
| Notifications | libnotify | **Windows toasts** (tray balloons) |
| Tray | AppIndicator | **QSystemTrayIcon** |
| Credentials | libsecret keyring | **Windows Credential Manager** (`keyring`) |
| Background service | systemd user service | **in-process polling thread** |
| Autostart | systemd `--user` unit | **registry `Run` key** |
| Config/state | `~/.config` | `%APPDATA%\OdooCompanion` |

## Features (same as Linux)

- Live toast notifications: Discuss chats/channels, calls, inbox mentions, employee
  check-in/out, server up/down, and reminders (stale lead, meeting soon, helpdesk SLA,
  running timer, smart "you haven't checked in" warning).
- Pages with donut/bar charts, filters, search-as-you-type, **sortable** columns and
  rows that **double-click to open** the Odoo record: Dashboard, Attendance (incl.
  monthly view + working-hours schedules), Time Off, Activities, Sales, CRM, Project,
  Purchase, Inventory, Accounting, Expenses, Recruitment, Helpdesk, Point of Sale,
  Timer, Timesheets, Notifications, Settings.
- Pages for modules you don't have installed / can't access are **hidden automatically**.
- Task timer with a live-ticking clock; the tray tooltip shows your live attendance
  worked-time / last check-out.
- Floating desktop widget, enabled by default: live working time, check-in time,
  live task timer, current task, notification count, and idle auto-stop countdown.
  It is draggable, remembers position, becomes solid on hover, is partially
  transparent when idle, and clicking the widget opens the main app.
- Timesheet idle protection: warns about 20 seconds before auto-stop, auto-stops
  after the configured idle limit, and stops the timer when Windows locks,
  disconnects, sleeps, shuts down, or restarts. If Windows powers down before the
  Odoo write finishes, the corrected stop time is saved locally and retried on the
  next app start/poll.
- Closing the window keeps it running in the tray (background notifications continue).

## Run from source (quick test)

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Requires **Python 3.10+** on Windows.

## Where is the installer .exe? How do I get it built?

The `.exe` is **created when the project is built on Windows** — it is not committed to
the repo. You get it one of two ways:

### Option A — let GitHub build it for you (no Windows PC needed) ✅ recommended
This repo includes a workflow at `.github/workflows/build-windows-installer.yml`. Once
the project is pushed to GitHub:
1. Go to the **Actions** tab → **Build Windows installer** → **Run workflow**
   (it also runs automatically on every push, and on version tags like `v2.21.0`).
2. When it finishes, download **`OdooCompanionSetup`** from the run's *Artifacts*.
3. Push a tag (`git tag v2.21.0 && git push --tags`) and the installer is also
   **attached to the GitHub Release** automatically.

A cloud Windows machine compiles everything (PyInstaller + Inno Setup) for you.

### Option B — build locally on a Windows 10/11 PC
Install [Python 3.10+](https://python.org) and [Inno Setup 6](https://jrsoftware.org/isdl.php),
then run `build-installer.bat`. Output appears at **`dist\OdooCompanionSetup.exe`**.

> The app and setup `.exe` both carry the **app icon**, and the file properties /
> installer wizard show **"Developed by Rafiur Rahman Rafit for DotBD Solutions
> Limited"** (publisher: DotBD Solutions Limited).

## Does the end user need to install Python, libraries or a compiler?

**No. Nothing.** PyInstaller bundles the Python interpreter, PySide6/Qt and every
library *inside* the app, and the installer packages all of that. A normal,
non-technical user just:

1. Double-clicks **`OdooCompanionSetup.exe`**
2. Clicks Next → Install (path is pre-filled, desktop shortcut is a checkbox)
3. Launches the app

No Python, no pip, no compiler, no Visual C++ download — Windows 10/11 already ship the
runtime Qt needs, and the rest is bundled. It's a single, self-contained, hassle-free
installer.

> The Python + Inno Setup requirements below are **only for you, the developer, to
> build the installer once.** They are never needed on the user's machine.

## Build a Windows installer (recommended) — `OdooCompanionSetup.exe`

This produces a proper setup wizard: the user runs it, **picks an install folder**
(default `C:\Program Files\Odoo Companion`), gets a **Start Menu** entry, an **optional
desktop shortcut**, an **optional "start with Windows"** checkbox, and the app is
**registered** in *Apps & features* with a working uninstaller.

Requirements on the build machine:
- **Python 3.10+** — https://python.org
- **Inno Setup 6+** — https://jrsoftware.org/isdl.php (provides `ISCC.exe`)

Then:

```bat
build-installer.bat
```

It builds the app with PyInstaller (one-folder) and compiles the installer, producing:

```
dist\OdooCompanionSetup.exe      <- give this to users
```

Double-clicking `OdooCompanionSetup.exe` launches the install wizard. After install it
appears in the Start Menu, optionally on the Desktop, optionally auto-starts with
Windows, and can be removed from *Settings → Apps* like any normal program.

### Just the app folder (no installer)

```bat
build-windows.bat
```

Produces `dist\OdooCompanion\OdooCompanion.exe` (portable folder, no setup wizard).
To run straight from source while developing: `python run.py`.

### Tweaking the installer

Edit `installer.iss` (Inno Setup script) — e.g. change the default folder, add a
license page (`LicenseFile=`), require admin vs per-user (`PrivilegesRequired`), or add
code signing (`SignTool=`). Edit `OdooCompanion.spec` to change how the app is bundled.

## First run

1. Launch the app (it opens on **Settings** the first time).
2. Enter your Odoo URL, click **Detect** for the database, enter username and
   password/API key, click **Test login**, then **Save settings**.
3. Tick **Start automatically after login** to have it launch with Windows (writes an
   `HKCU\...\Run` entry).
4. Use **Show floating desktop widget** to enable/disable the always-on-top status
   widget. It is enabled by default.

Credentials go into the Windows Credential Manager; config/state live in
`%APPDATA%\OdooCompanion`. Nothing is sent anywhere except your own Odoo server.

## Notes & known differences

- **Tray live timer:** the Windows system tray shows an icon only (no inline text), so
  the live worked-time / timer appears in the **tray tooltip** (hover) rather than as
  text next to the icon.
- **Open record:** rows open on **double-click** (standard Windows table behavior).
- Timesheets grouping (the Linux "Group by" view) isn't ported yet — the Windows page
  shows the filtered detail table with totals.
- This port was authored on Linux; **build and smoke-test it on a Windows machine**.
  If a dependency or Qt plugin is missing in the bundled exe, run `python run.py` first
  to see the error, then adjust `requirements.txt` / `OdooCompanion.spec`.

Developed by Rafiur Rahman Rafit for DotBD Solutions Limited.
