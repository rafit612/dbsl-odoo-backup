# Odoo Companion (GNOME Shell extension)

A GNOME Shell extension that connects **directly** to your own Odoo 18/19
instance — no middleman server — to show desktop notifications and a
quick-stats dropdown in the top bar. It's the GNOME-desktop sibling of the
Odoo Companion browser extension, covering the highest-value part of that
project (notifications + at-a-glance stats) rather than the full dashboard.

Targets **GNOME Shell 45 and newer** (the ES-module extension API). It will
not load on GNOME 44 or older — those use a different, incompatible
`imports.*` API.

## Features

- **Inbox notifications** — mentions, assignments, follower updates on any
  model.
- **Discuss chat/channel messages** — scoped strictly to channels you're
  actually a member of.
- **Discuss voice/video call notifications** — detects an active call in
  one of your channels (works on both Odoo 18 and 19; Odoo 19 removed the
  old "X started a call" chat message, so this needs its own check).
- **No-check-in-yet reminder.**
- **Quick-stats dropdown** in the top-bar menu: checked-in/out time, hours
  worked today, open tasks.
- Click any notification (or "Open Odoo" in the menu) to jump straight to
  the relevant page in your default browser.
- Per-category mute toggles and a configurable poll interval, in Settings.

Not included in this build (the browser extension has these; this is a
focused subset, not a full port): the per-module dashboard tabs, the task
timer, charts, and the server-status indicator. These could be added later
following the same polling pattern already established here.

## Install

Requires `libsoup-3.0` and `libsecret-1.0` GObject Introspection typelibs.
On Debian/Ubuntu:

```sh
sudo apt install gir1.2-soup-3.0 gir1.2-secret-1
```

Then:

```sh
./install.sh
```

This copies the extension into
`~/.local/share/gnome-shell/extensions/odoo-companion@dotbdsolutions.com/`
and compiles its GSettings schema. After that:

1. **X11**: press `Alt+F2`, type `r`, press Enter to restart GNOME Shell.
   **Wayland**: log out and back in instead — Shell can't restart in-place.
2. Enable it: `gnome-extensions enable odoo-companion@dotbdsolutions.com`
   (or toggle it on in the "Extensions" app).
3. Click the new top-bar icon → **Settings**, enter your Odoo URL, database,
   username, and password or API key, click **Test login**, then **Save**.

## Security

- **No middleman server.** Every request goes from this machine straight to
  the Odoo URL you configure, using Odoo's own external API
  (`object.execute_kw`), authenticated as your real Odoo user — the same
  access path the Odoo web client itself uses. There is no `sudo`/elevated
  access anywhere in this code; it can never see more than your Odoo user
  could already see by logging into Odoo directly.
- **The password/API key is stored in your system keyring** (GNOME
  Keyring/KWallet, via libsecret — `secrets.js`), which is encrypted at
  rest and unlocked alongside your own login session. This is a genuine
  improvement over the browser extension, which has no equivalent secure
  storage available to it and must use plain browser local storage. Only
  the non-secret connection details (URL, database, username, poll
  interval, mute toggles) live in GSettings/dconf — dconf is plain,
  user-readable config, not encrypted storage, so nothing sensitive is kept
  there.
- **No markup injection from Odoo data.** Every piece of dynamic,
  Odoo-derived text (message bodies, sender names, etc.) is set via plain
  `St.Label.text` / `MessageTray.Notification` `title`/`body` properties —
  never via `set_markup()`/`use_markup`. That means Odoo data can never be
  used to inject Pango markup (e.g. a malicious `<a href="...">`) into the
  Shell UI — the GJS-UI equivalent of the browser extension's HTML-escaping
  discipline.
- Recommended: use an Odoo API key instead of your real password (generate
  one at *Settings → My Profile → Account Security → "New API Key"*) —
  independently revocable, and works with 2FA-enabled accounts.

## Known limitations

- I (the AI) cannot run a GNOME Shell session to test this directly — unlike
  the browser extension, where screenshots let us iterate quickly, this
  needs to be tested on your actual desktop. If something doesn't work,
  check `journalctl -f -o cat /usr/bin/gnome-shell` (or just
  `journalctl -f` and grep for "Odoo Companion") while reproducing the
  issue, and share the error.
- Notification/poll watermarks (which messages have already been seen,
  etc.) are kept in memory only — they reset on a GNOME Shell restart or
  when the extension is disabled/re-enabled. This is a simplification
  versus the browser extension, which persists this state to
  `chrome.storage.local`.
- GNOME Shell's notification/`MessageTray` API has had minor signature
  changes across 45/46/47/48 point releases. This was written against the
  45+ ES-module API as documented, but if notifications silently don't
  appear, that API surface is the first place to check via the journal.

## Developer

Rafiur Rahman Rafit — [rafiurrahmanrafit.com](https://rafiurrahmanrafit.com)

DotBD Solutions Limited — [www.dotbdsolutions.com](https://www.dotbdsolutions.com)
