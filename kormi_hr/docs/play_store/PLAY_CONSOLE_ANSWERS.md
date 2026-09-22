# Play Console — answers for every setup task

One page per task, in the order Play Console lists them under
**Dashboard → Set up your app**. Everything here matches what the app actually
does; if a feature changes, change the answer with it.

---

## 1. Sign-in details (was "App access")

The console asks: **"Is any part of your app restricted?"** — and for this app
the honest answer is **Yes**. Opening it at all needs an Odoo account, and there
is an optional biometric lock. The "No" branch means "no account sign-in
required in any country/region", which is not true here; declaring it would be a
false statement to Google and a problem the day the app goes to production.

Answering **Yes** means supplying a username and password that work. Until a
demo server exists, there is none to give.

**So, for now: leave this declaration untouched.** Internal testing is not
reviewed and does not need it — the app is already out to testers with this and
the other declarations open. Fill in everything else; this one waits.

When there is a demo server, answer Yes and add one instruction set:

- **Name:** Sign in to the kormiDotHRM demo Odoo
- **Username:** `demo@dotbdsolutions.com` *(fill in the real demo login)*
- **Password:** *(the demo password)*
- **Any other instructions:**
  ```
  This app is a client for an Odoo server. Each company runs its own; there is
  no account with us and no sign-up in the app.

  1. Open the app. On the first screen choose https:// and enter:
     demo.dotbdsolutions.com            <-- your demo server
  2. Tap Next. The database is detected automatically.
  3. Sign in with the username and password above.

  The demo account is an HR manager, so every screen is reachable: Overview,
  Attendance, Team, Approvals, and under More: my day, my attendance, my time
  off, payslips, timesheets, recruitment and the HR workspace.
  ```

### The owner does not want to hand out a server (decision, 22 Sep 2026)

That is workable, but it decides how far the app can go on Play:

**A — a demo database on our own Odoo (recommended).** `admin.dotbdsolutions.com`
already runs Odoo; add a second database, say `kormi_demo`, holding nothing but
invented employees and invented attendance. No customer data is on it and no new
hosting is paid for. The reviewer only ever signs in there. Our own
`kormi_demo_19` (61 demo employees, demo email addresses) can be restored onto
it as a starting point. What it needs:

1. `dotbd_kormi_hr` installed (free; it ships with the ZKTeco / Hikvision suites).
2. One attendance suite installed, so payroll and the device screens show
   something.
3. 10–20 employees, a few weeks of attendance, leave types with allocations, two
   or three payslips, one job position with applicants.
4. One user with HR-manager rights and its own password.
5. Left running — Google reviews again on every later update, not just the first.

**B — start it only for the review.** Same database, switched on while a
submission is being reviewed. Cheaper in attention, but an update submitted while
it is off gets rejected the same way.

**C — stay off public Play.** Internal testing needs no review at all: up to 100
testers by invitation, plus the APK on GitHub. Closed and open testing and
production all go through review, so choosing this means the app is never
searchable on Google Play and "available on Google Play" cannot be used in sales.

Until A or B exists, App access cannot be filled in honestly, and a production
submission will be rejected for "we could not access the app".

---

## 2. Ads

**Does your app contain ads? → No.** The app shows no advertising of any kind.

---

## 3. Content rating

Start the questionnaire. Email: `info@dotbdsolutions.com`, category **Utility,
Productivity, Communication or Other**. Answer **No** to everything:

| Question | Answer |
|---|---|
| Violence, sexuality, language, controlled substances | No |
| Gambling, contests, crypto | No |
| Users can interact / share content with each other | No (data goes only to the employer's Odoo) |
| Shares user location with other users | No |
| Allows purchase of digital goods | No |
| Contains unrestricted web browsing | No |

Expected result: rated for everyone / PEGI 3 in most regions.

---

## 4. Target audience and content

- **Target age group:** 18 and over only. (Workplace tool; no other age selected.)
- **Appeal to children:** No.
- **Ads:** none, so no further questions.

---

## 5. Data safety

**Does your app collect or share any of the required user data types? → Yes**
(the app sends data to the employer's Odoo server, which counts as collection).
**Is all data encrypted in transit? → Yes.**
**Do you provide a way for users to request that their data be deleted? → Yes**
(through their HR team; the privacy policy explains it).

Declare these types. For every one: **collected = yes, shared = no,
processed ephemerally = no, required (not optional)** except where noted, and the
purpose is **App functionality** (plus **Account management** for the account
types).

| Category | Data type | Why |
|---|---|---|
| Location | Approximate location | Recorded with a check-in when the employer enables it. **Optional** — the user may decline the permission. |
| Location | Precise location | Same as above. **Optional.** |
| Personal info | Name | The employee's name from Odoo. |
| Personal info | Email address | The sign-in account. |
| Personal info | Phone number | Work / mobile number on the employee record, when set. **Optional.** |
| Personal info | Other info | Employee record fields the company keeps (job title, department, badge). |
| Photos and videos | Photos | Profile picture and documents attached to a request. **Optional.** |
| Files and docs | Files and docs | Attachments on a time-off request or a CV opened by HR. **Optional.** |
| App activity | Other user-generated content | Attendance punches, time-off requests, timesheet entries, notes. |
| Device or other IDs | Device or other IDs | The enrolled device, so HR can see and revoke the phones signed in. |

Do **not** tick: financial info (the app shows payslips but takes no payment),
health, messages, contacts, search history, installed apps, or analytics.

In the "Data usage and handling" section for each type, tick only
**App functionality** (and **Account management** for name, email and device ID).
Nothing is used for advertising, personalisation or analytics.

---

## 5b. Photo and video permissions

The build no longer asks for `READ_MEDIA_IMAGES`, `READ_MEDIA_VIDEO` or
`READ_MEDIA_AUDIO`: image_picker and permission_handler pulled them in, and they
are removed in the manifest from 1.0.0+6 on. Picking a profile photo or an
attachment goes through Android's own photo picker, which needs no permission —
verified on an Android 16 emulator, where the picker opens with "kormiDotHRM
will only have access to the photos you select".

So: **the app does not need broad photo and video access.** If the declaration
still appears, it is reading an older build; upload 1.0.0+6 or later and it
goes away. Never claim a core use of the gallery — this app has none.

---

## 6. Government apps

**Is your app a government app? → No.**

---

## 7. Financial features

**Does your app have financial features? → No.** Payslips are displayed;
no payment, lending, banking, crypto or investment feature exists.

---

## 8. Health apps

**Is your app a health app? → No.**

---

## 9. Advertising ID

The app does not use an advertising ID. Answer **No** when asked whether the app
uses one.

---

## 10. News apps / COVID apps

**No** to both.

---

## 11. Store listing

See STORE_LISTING.md for the texts and the graphics paths.

---

## 12. App category and contact

- Category: **Business**
- Email: `info@dotbdsolutions.com`
- Phone: `+880 9614501160`
- Website: `https://dotbdsolutions.com`
- Privacy policy: `https://www.dotbdsolutions.com/kormi-privacy-policy`

---

## After the setup tasks

1. **Internal testing** is already live. Keep testing there while the rest is
   filled in.
2. **Closed testing** — if this is a personal (not organisation) developer
   account opened after November 2023, Google requires **12 testers who stay
   opted in for 14 continuous days** before you may apply for production.
3. **Production** — create the release, then Google's review takes a few days
   for a first submission.
