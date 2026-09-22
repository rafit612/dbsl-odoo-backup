# Play Console — one-page answer sheet

Updated 22 September 2026. Longer reasoning in PLAY_CONSOLE_ANSWERS.md.

**Upload `kormiDotHRM-1.0.0+6.aab` first.** It is the build with the broad
gallery permissions removed, and one declaration below depends on it.

## App content → the eleven declarations

| Declaration | Answer |
|---|---|
| **Privacy policy** | `https://www.dotbdsolutions.com/kormi-privacy-policy` (host `privacy_policy.html` there first) |
| **Ads** | No, my app does not contain ads |
| **Sign-in details** | **Leave it open for now.** The truthful answer is *Yes* (an Odoo account is required), and *Yes* demands a working login we do not have. *No* would be a false declaration. Internal testing is not reviewed, so nothing is blocked. |
| **Content ratings** | Questionnaire: email `info@dotbdsolutions.com`, category *Utility, Productivity, Communication or Other*, every question **No** |
| **Target audience and content** | **18 and over** only; appeal to children: No |
| **Data safety** | Collects data: **Yes** · Encrypted in transit: **Yes** · Deletion route: **Yes**. Types below. |
| **Advertising ID** | No, my app doesn't use advertising ID |
| **Government apps** | No |
| **Financial features** | **No** — payslips are shown, no payment, lending or investment |
| **Health apps** | No |
| **Photo and video permissions** | **No broad access needed.** From 1.0.0+6 the build no longer declares `READ_MEDIA_IMAGES/VIDEO/AUDIO`; picking a photo uses Android's photo picker. If the task still shows, Play is reading an older build. |

## Data safety — what to tick

Every type: **collected = Yes, shared = No, ephemeral = No**, purpose
**App functionality** (add **Account management** for name, email, device ID).

| Category | Type | Required? |
|---|---|---|
| Location | Approximate location, Precise location | Optional |
| Personal info | Name, Email address | Required |
| Personal info | Phone number, Other info | Optional |
| Photos and videos | Photos | Optional |
| Files and docs | Files and docs | Optional |
| App activity | Other user-generated content | Required |
| Device or other IDs | Device or other IDs | Required |

Leave unticked: financial info, health, messages, contacts, search history,
installed apps, analytics, crash logs.

## Store listing (Grow users → Store presence)

- **App name:** `kormiDotHRM — HR for Odoo`
- **Short description:** `Attendance, time off and payslips from your own Odoo — for staff and managers.`
- **Full description:** the block in STORE_LISTING.md
- **Icon:** `assets/icon_512.png` · **Feature graphic:** `assets/feature_graphic.png`
- **Phone screenshots:** the four in `assets/screenshots/`
- **Category:** Business · **Email:** `info@dotbdsolutions.com` ·
  **Phone:** `+880 9614501160` · **Website:** `https://dotbdsolutions.com`

## Where this leaves the app

Internal testing works today with Sign-in details open: up to 100 testers by
invitation, and we hand a client the server address ourselves when they ask.

Closed testing, open testing and production are all reviewed, and the reviewer
has no Odoo of their own — so those need a demo server. The cheapest version is
a `kormi_demo` database on our own Odoo holding invented employees only; it also
demos the app to a prospect before their own server exists. Until then the app
stays on internal testing.
