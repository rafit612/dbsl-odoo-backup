# Play Console — answers for every setup task

One page per task, in the order Play Console lists them under
**Dashboard → Set up your app**. Everything here matches what the app actually
does; if a feature changes, change the answer with it.

---

## 1. App access

kormiDotHRM cannot be used without an Odoo server, so the reviewer needs one.
Choose **"All or some functionality is restricted"** and add one instruction set:

- **Name:** Sign in to a demo Odoo
- **Username:** `demo@kormidothrm.test` *(replace with the real demo login)*
- **Password:** *(the demo password)*
- **Any other instructions:**
  ```
  This app is a client for an Odoo server that each customer runs themselves.
  There is no account with us.

  1. Open the app. On the first screen enter the server address:
     https://demo.dotbdsolutions.com        <-- replace with your demo server
  2. Tap Next. The database is detected automatically.
  3. Sign in with the username and password above.

  The demo account is an HR manager, so every screen is reachable:
  Overview, Attendance, Team, Approvals, More (payslips, timesheets,
  recruitment, HR workspace).
  ```

**Before you fill this in you need a demo server.** Keep it separate from any
customer database: a small Odoo with the kormiDotHRM module, a handful of demo
employees, some attendance and a couple of payslips. Never give a real
customer's server to a reviewer.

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
- Privacy policy: the URL where you host `privacy_policy.html`

---

## After the setup tasks

1. **Internal testing** is already live. Keep testing there while the rest is
   filled in.
2. **Closed testing** — if this is a personal (not organisation) developer
   account opened after November 2023, Google requires **12 testers who stay
   opted in for 14 continuous days** before you may apply for production.
3. **Production** — create the release, then Google's review takes a few days
   for a first submission.
