# Kormi HR — Feature List

Kormi HR is a mobile HR app built on **Odoo ERP**. It is two parts:

- **App** (`kormi_hr/app`, Flutter, Android/iOS) — one app for employees, managers and HR.
- **Backend module** (`kormi_hr/addons/dotbd_kormi_hr`, version 1.11.3; `20.0.1.1.3` on Odoo 20) —
  installed in Odoo 18, 19 or 20, Community or Enterprise.

It works with plain Odoo (Employees, Attendances, Time Off). It unlocks more with our other
modules:

| Module | Adds |
|---|---|
| `dotbd_kormi_chat` (1.1.10 / `20.0.1.1.10`) | Chat, voice and video calls, group calls, screen sharing, meetings, recordings, @mentions, polls and favorites |
| `dotbd_kormi_ai` | The HR assistant |
| `dotbd_hr_zk_attendance_suite` | ZKTeco devices, attendance dashboard, review, reports, Dot BD payroll |
| `dotbd_hr_hikvision_attendance_suite` | Hikvision devices, attendance dashboard, review, reports, Dot BD payroll |
| `dotbd_hr_zkteco_hikvision` | Both device families in one module (includes everything of the two above; they cannot be installed next to it) |

## What each workplace gets

The app asks the server once, at sign-in, what it has — the Odoo version (18, 19, 20),
Community or Enterprise, which of our modules are installed, and which newer Odoo features exist
(detected from the database itself, not guessed from the version). Then:

- A feature the server has is shown and works.
- A feature that needs **one of our modules** that is not installed is **locked**: the Chat tab and
  the AI assistant show a "Not installed" card with what the module adds and how to get it —
  WhatsApp **+880 1810-025181** or **rafit@dotbdsolutions.com**.
- A feature that needs **Odoo 20**, **Odoo Enterprise**, another Odoo app, or an Odoo setting is
  simply not drawn where it cannot work; **About ‣ What you get** lists every feature with ✓ or 🔒
  and the exact reason ("Needs Odoo 20 (this server runs Odoo 19)", "Needs Odoo Enterprise
  Payroll, or a Dot BD attendance suite on Community", "Switch on in Odoo: Attendances ‣ Settings ‣
  Take Pictures on Check-In", "Needs Kormi AI — not installed").

| Feature | Odoo 18 / 19 | Odoo 20 Community | Odoo 20 Enterprise |
|---|---|---|---|
| Attendance, time off, team, approvals, offline | ✓ | ✓ | ✓ |
| Photo at check-in (when the company asks for it) | — | ✓ | ✓ |
| Time off counted in calendar or working days | — | ✓ | ✓ |
| Chat, calls, meetings *(Kormi Chat)* | ✓ | ✓ | ✓ |
| Polls and favorite chats *(Kormi Chat)* | — | ✓ | ✓ |
| Payroll | Dot BD payroll with a suite | Dot BD payroll with a suite | Odoo Payroll, or Dot BD payroll |
| Timesheets, Recruitment | when the Odoo app is installed | same | same |
| Expenses *(Odoo Expenses app, internal users)* | ✓ (18: a one-expense report is made for you) | ✓ + job-position limits | ✓ + receipt scanning |
| Approvals *(Odoo Approvals app)* | Enterprise only | — | ✓ |

---

## Who sees what

- **Internal users** (Odoo users) — see and do what their own Odoo groups allow:
  Attendances, Employees, Time Off, Recruitment, Expenses, Approvals, and the suite groups
  (Attendance Officer / Manager / Administrator).
- **Portal users** — see and do only what their **Mobile Access Grant** allows
  (own attendance, check-in from mobile, view team, request / approve leave,
  view review, download reports, payroll …), inside the grant's scope
  (self, team, department, company or chosen employees).
- A plain employee never sees team screens, dashboards or KPIs.
- Expenses and Approvals are for internal users only; portal users can neither see nor use them.

---

## Sign-in and security

- Server address + database, then email/password (or a mobile token).
- Biometric unlock, 2-factor authentication, company switcher.
- Every portal action is written to the **Mobile Audit Log**.
- Mock-location and rooted-device blocking (configurable).

## Home / My day

- Greeting, today's working time with a **live timer**, overtime colour.
- **Check in / Check out** with GPS and IP recorded.
  - **Photo at check-in** *(Odoo 20)*: when the company has "Take Pictures on Check-In" on, the
    front camera takes a small photo that Odoo keeps on the attendance (same as Odoo's own
    kiosk and systray). Cancelling the camera still checks in, without a photo.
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
- *(Odoo 20)* Leave types counted in **calendar days** say so in the request form
  ("Paid leave · counted in calendar days") — a week off then counts 7 days, not 5.

## Chat and calls *(Kormi Chat)*

- Chats, groups and #channels, on Odoo Discuss (Odoo web sees the same conversations).
- Photos, files, voice notes, video, replies, reactions, pinning, edit and delete, read ticks.
- **@mentions**: "@" opens the people picker, plus **@everyone** in groups. A mentioned person is
  told even in a muted chat ("Alice mentioned you · Team"); Odoo web shows the same mention.
- **Polls** *(Odoo 20)*: staff start a poll (question, 2–10 options, one or several answers, open
  for an hour to a week); everyone votes and changes their vote, results live, the starter ends it.
- **Favorites** *(Odoo 20)*: long-press a chat to star it; starred chats come first, and the star is
  shared with Odoo web.
- Voice and video calls, phone to phone or with Odoo web: "Calling…" until the other phone rings,
  then "Ringing…"; busy, declined and unavailable are said plainly; calling each other at once
  connects; a third caller hears "… is on another call".
- Rings on a locked phone, full screen, with the caller's photo; missed calls noted.
- In a call: mute, camera on/off (voice ↔ video), flip camera, speaker, raise hand, screen share
  (one person at a time), picture-in-picture, signal bars, "Reconnecting…" through network drops
  (up to 60 s); **Add people** turns a one-to-one call into a group call.
- Group calls with Odoo web users; meetings now or scheduled, with a join link, a notice and
  reminders 10 minutes before and at the start; call recordings (from Odoo web) shared by link.

## AI assistant *(Kormi AI)*

- **Answers from this app only**: attendance, lateness, overtime, time off and balances, payroll,
  expenses, approvals, employees, headcount, KPIs — and the company's own policies and documents.
  General knowledge, news and outside questions are politely refused. Every data tool reads with
  the asking person's own Odoo rights, so nobody sees more than Odoo shows them.
- **Several AI models, one after another** (Kormi HR › Settings › AI): lines for Google Gemini,
  Groq, OpenAI, Anthropic or any OpenAI-compatible service, each ticked for Chat, Listen
  (voice → text), Speak (text → voice) or Image. When a line is at its limit or busy it rests and
  the next line answers; when every line is out the app says so and stops.
- **Add models from an API key**: paste a key — the provider is recognised, its recommended
  models are added for chat, listening and speaking, best answers first, each chat model tested
  with an HR question.
- **Rules, skills, policies, references (PDF)** — added and edited by Kormi administrators, each
  for everyone, managers or HR only. Rules are always followed; skills say how to handle a kind of
  request; policies and documents are searched and named in the answer.
- **References** under every answer: the documents and the app data it came from.
- **Voice**: mic button for a voice question; **Talk live** for a spoken conversation — it
  listens, answers aloud (the company's speech model, or the phone's own voice) and listens
  again; an animated orb follows the voice while listening, thinking and speaking.
- **Any language**: it answers in the language it is asked in (English when unsure); voice
  questions are recognised in any language and answered aloud in the same language.
- **Floating assistant bubble** on the dashboards: drag it anywhere (it snaps to an edge and
  remembers its place); tap to chat, long-press to talk live.
- **Memory**: earlier conversations can be reopened; "remember that…" keeps a personal note
  (only that person sees it, and can delete it); a short company summary is reused all day
  instead of being looked up for every question.
- **Does things in Odoo, after Confirm** (managers and HR; everything with the person's own
  rights): add an employee (from a CV/NID photo or PDF attached in the chat — it asks when a
  mobile, email, department or working schedule is unclear, and notes a missing job position or
  emergency contact as "add later"), time off (warns about clashes and others off from the
  department; asks what to do when there is no allocation), allocations and accrual plans,
  approve/refuse time off, public holidays (asks the year and the working schedule, or all),
  mandatory days, payslips or a batch (full preview of every payslip first), a manual check-in
  for someone in the field, an expense (from a receipt photo, a voice message or text),
  Approvals requests (Enterprise), and calling a person or a department meeting (checks the
  people exist; the phone places the call). The chat shows a card with the preview, questions
  and warnings; nothing changes until Confirm. Portal managers can ask and read, but may only
  make check-ins and time-off requests for people they cover.
- **Attach files and photos** in the chat (up to 4, 10 MB each: photo, PDF, Word, text); they are
  read for the request and attached to the record made from them.
- **AI helpers around the app**, hidden when no model can answer (error or limits reached):
  receipt reading on the expense form, "check before approving" on expenses and time off, daily
  insights and attendance anomalies on the manager dashboard, plain-words search (✨ in the
  search bar), notification digest, payslip explainer, applicant brief, monthly HR report (PDF).
- **Token budgets and storage**: per-person daily and company monthly token limits; repeated
  questions answered from a short cache; conversations and logs deleted after a set number of
  days; administrators see the storage used and can clear the AI cache or old conversations
  (Settings › AI).
- Every question, answer, model and reference is logged (Kormi HR › Reporting › AI Questions).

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

## Expenses *(internal users, when Odoo Expenses is installed)*

- **Never shown to portal users** — the server refuses them and the app draws nothing.
- The Odoo 20 way on every Odoo: write one expense (category, amount — or quantity for fixed-cost
  categories like mileage — date, currency, paid by me / the company, notes), add the receipt from
  the camera, gallery or a PDF, then **Submit for approval**, or save a draft. On Odoo 18, which
  approves expense *reports*, the server makes a one-expense report behind the scenes.
- Mine: drafts, in progress, paid & refused, with the refusal reason Odoo recorded.
- **To approve** (Odoo's Team Approver / All Approver / Administrator groups, or someone named as
  an employee's expense approver): approve, refuse with a reason (Odoo requires one), reset to
  draft. A possible duplicate asks "Approve anyway?" with the look-alike expenses listed, as Odoo
  web does. Odoo 20: expenses above the job-position limit are flagged and can be capped.
- **All** (All Approver / Administrator): every employee's expenses.
- Enterprise reads the receipt itself (amount, date, vendor) once it is saved.
- Odoo's own rights decide every read and change — nothing runs as superuser.

## Approvals *(Odoo Enterprise, internal users)*

- Odoo's Approvals app: business trips, borrowing items, payments, contracts, procurement… —
  whatever categories the company set up. Hidden where the app is missing (all Community
  servers); About ‣ What you get says "Needs Odoo Enterprise".
- New request: pick the category, then only the fields it asks for (date, period, amount,
  quantity, reference, location, documents), required ones marked; submit or save a draft.
- Approvers review what waits for them: approve, refuse (optional reason), withdraw their
  decision. Owners cancel; approvers or Approval Officers put a cancelled request back to draft.
- Approval Officers see **All** requests. Categories that need product lines open in Odoo web.

## Dashboard: Expenses & approvals

- On the manager Overview and the employee home, tiles that each open their list:
  expenses to approve (count and amount), company expenses this month and approved-but-unpaid
  (All Approver / Administrator), my expenses waiting, my drafts / to reimburse, requests to
  review, open requests (Approval Officers), my requests.
- Each person sees only their share, counted with their own Odoo rights.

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
- **What you get**: every feature of the app, grouped by area, ✓ or 🔒 with the reason, and
  "Connected to Odoo 20 · Community. You have N of M features."
- Each of our modules (attendance suites, Kormi Chat, Kormi AI): Installed / Included / Not
  installed, what it unlocks, and — when missing — WhatsApp +880 1810-025181 and
  rafit@dotbdsolutions.com buttons.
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

## New in app 1.2.0 (22 Nov 2026)

- **Hikvision terminals** (More, admins; needs the latest Hikvision module or the ZKTeco + Hikvision bundle):
  terminals list and health, connect a terminal over ISUP, one terminal in ten tabs (people, punches, schedules,
  departments, network and Wi-Fi, security in plain words, door, tools), each person's fingers on a drawing of two
  hands, cards and face, employees on terminals, terminal alerts. **Portal managers** too, when their access grant has
  "Hikvision Terminals Admin" (role Manager — read and write). An older module shows "Update needed" with what the new
  version brings.
- **About**: every module (also `dotbd_kormi_hr`) with its Odoo Apps link for the server's Odoo version (18/19/20).
- **Attendance suite reminder**: admins and HR managers on a company without any attendance suite (ZKTeco, Hikvision
  or both) see a soft reminder about once a week ("Not now" = 1 week, "Ignore for 2 weeks"); never when the app cannot
  tell what is installed. Test builds: `--dart-define=KORMI_NUDGE_TEST=true` skips the first-week wait.
