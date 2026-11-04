# Security review, 2026-11-01

Reviewed by the author, using the `security-review`, `ai-security` and `testing-oauth2-implementation-flaws` skills: all non-test code read, attacks run against a throwaway server, and `bandit` run (3 low results, all false positives on the strings `none` and `Bearer`). This is not an independent review or a penetration test.

**Status:** see the latest run in `dev/TASKS.md`.

Rerun with `dev/live_checks/security_check.py`. Regression tests are in `tests/test_security_review.py`.

## Found and fixed

| # | Severity | Problem | How it was shown | Fix |
|---|---|---|---|---|
| 1 | High | `update_records` with `bank_ids: []` deleted a bank account. Delete was off, and that model was not even exposed. A one2many replace deletes children linked with ondelete=cascade, and moves others | Ran it: the row was gone | One2many writes need write on the child model's rule, and delete too when the link cascades |
| 2 | Medium | Tools were public methods, so Odoo's external API could call them. A user outside the MCP group searched contacts and listed the rules, with the server's checks and audit log skipped. Still limited by that user's own Odoo rights | Ran it | Tools are marked `_api_private` |
| 3 | Medium | Anyone without a login could make the server fetch a URL through `/token` and `/revoke`. The timeout covered each read only, so a slow server could hold a worker | Fetch seen in the tunnel log. The slow part is from reading the code | Anonymous routes use existing clients only. Whole fetch has a deadline. The group check runs before the fetch |
| 4 | Medium | `resources/read` returned records with no audit row, also when refused | Ran it: 0 rows added | Logged like tools |
| 5 | Medium | Update permission also allowed `comment` messages, which can email outsiders. A hostile record could use that to send data out | From the code | New setting, off by default. Notes still work |
| 6 | Medium | `update_records` and `call_method` said they were not destructive, so clients could skip asking the user | From the code | Marked destructive |
| 7 | Medium | Registration accepted `https://claude.ai@evil.example/cb`, which reads like Claude on the consent page | Ran it | Refused, with `ms-*`, `search` and `shell` schemes. Self-registered apps are flagged as unverified |
| 8 | Low | A 200,000 character tool or model name was stored whole in the log | Ran it | Capped at 128 |
| 9 | Low | Tokens survived a password change | Ran it | Password change ends the user's OAuth connections. API keys keep working, as in core Odoo |
| 10 | Low | Replaying a code did not end the token it gave | Ran it | It does now |
| 11 | Low | Block list missed `ir.asset`, `ir.logging`, `payment.provider`, `mail.mail`, `mail.template`, `fetchmail.server` and others. Field name filter missed `smtp_pass`, `password_crypt`, `adyen_hmac_key` | From the code | All `ir.*` and those models blocked, more names added |
| 12 | Low | `res.users` could be exposed for write, and `role` sets groups without touching `group_ids` | From the code | `res.users` can only be read |
| 13 | Low | Connection test did not warn about `web.base.url.freeze`. Without it, an admin logging in from another address changes the base URL and breaks OAuth | Odoo source, `res_users.py` | New check on the screen |

## Permission review, same day

Requirement: admin, normal and light users each get their own Odoo level through AI, never more.

| Severity | Problem | Fix |
|---|---|---|
| Medium | Filter paths through `bypass_search_access` fields, such as `res.users.partner_id.x`, skip the next model's record rules, so a filter could test hidden records | Refused in paths. Those fields can be filtered by id only |
| Medium | `call_method` used `getattr`, so an admin-listed `@api.private` method could run although Odoo closes it to its API | Uses Odoo's `get_public_method` |
| Medium | On Odoo 20, giving a light user MCP User would make them a regular user | MCP User registered in `_get_light_group_xmlids`, with tests |
| Low | OdooBot's key would run as superuser. It is archived, so Odoo refuses it first | `_may_connect` refuses it anyway |
| Low | Field group checks relied on each ORM call | `_check_field_path` and `_checked_values` check `_has_field_access` |
| Low | Block list used `auth_passkey` for a model named `auth.passkey.key`, found in the browser, and missed `iap.*`, `mail.ice.server`, `sms.*` | Fixed |

`tests/test_permissions.py` tests each level against record rules, companies, group-limited fields and rights removed mid-connection. `tests/test_user_access.py` tests AI Access. Odoo 20 also has `tests/test_light_user.py`.

## Second audit, 2026-11-02

Written as failing tests first, in `tests/test_audit_round2.py`. All failed before the fix, on at least one version.

| Severity | Problem | Fix |
|---|---|---|
| High | "Only a system administrator can link a server action" never worked, since the first version. Odoo runs constraints as superuser, so `is_system()` was always true there. An MCP Administrator could link any server action to a tool, and its code may use sudo | Checked in `create` and `write`, which see the real user. No earlier test tried a non-system user |
| High | The nightly cleanup deleted apps with no connections, including blocked ones. The block went with the row, so the app could connect again | Cleanup keeps any app a person is blocked from or limited to |
| Medium | A person blocked from a model could still read its names through a link, such as `country_id` on a contact, and filter or group by them | Links to a model the person may not use are refused |
| Medium | An MCP Administrator could change who runs a system admin's custom tool, and that action's code may use sudo | Only a system administrator can change it |
| Medium | `id:array_agg` returned every id, past the record limit | Aggregates are on an allow-list |
| Medium | A model built on a blocked one through `_inherits`, such as `website.page` on `ir.ui.view`, could be exposed | Blocked by inheritance, and `website*` blocked |
| Medium | Blocked AI Apps can be avoided by registering the same app under a new name | **Only These AI Apps** added. The limit is documented |

Chatter, as hardening rather than a proven hole: the tool now checks each model's `_mail_post_access` itself instead of relying on `message_post`. On Odoo 20 a read-only person may post on a contact, because Odoo allows that.

Checked and held: the protocol parser has no finding. The Odoo 20 copy differs only where its APIs differ.

Also found: the VS Code setting from the laptop fix had not been applied, because a commented-out copy satisfied the script's check. Unrelated to the module.

## Attacked and held

SQL through `inselect`, order and aggregates. `any` in any case. Filters on hidden or binary fields. Raw one2many commands. Foreign and null Origin. Key in the URL. Deep JSON and oversized bodies. Redirect tricks. Implicit flow, missing or plain PKCE, wrong verifier, code on another client. Scope escalation. Refresh replay and rotation. Missing CSRF on consent. XSS in the client name and chatter. Private addresses as client ids, including IPv6-mapped, decimal and hex forms. Forged `X-Forwarded-For` through ngrok.

## AI security

The server cannot stop prompt injection, because the AI client decides what to do with what it reads. What it can do is limit the damage, and that is what changed above: notes only by default, honest destructive hints, an untrusted-content warning in the tool descriptions every client sees, and a read-only default.

Not done yet: planted-injection tests with real AI clients, per-client results recorded here. ChatGPT's `private_key_jwt` is still open. The skill's signature scanner was not used, because it checks prompts sent to a model and this module has no model.

## Still open

- Independent review by someone other than the author.
- **Same as Odoo, not stricter:** `display_name` of a linked record shows even if the record itself is hidden, `exists` reveals that an id exists, and `child_of` walks a hierarchy with sudo. Odoo's own API behaves the same way.
- **Language models:** MCP does not tell the server which language model an app uses, so AI Access blocks apps, not language models.
- **DNS rebinding on metadata fetches** is still possible for a logged-in MCP user, as `SECURITY.md` says.
- **Self-registered client phishing:** an attacker can register an app and send a user the consent link. The page warns and shows the address, but a user who clicks Allow gives real access. Admins can turn registration off. Consider making that the default once Claude, ChatGPT and other clients are confirmed to work through metadata documents.
- **Archiving** is a normal update, so delete-off does not stop it. It can be undone. Documented in `SECURITY.md`.
- **Readonly fields** can be written, as on Odoo's own API. Use field rules to hide them.
