# AGENTS.md — messenger (Odoo 16 port)

Facebook Messenger + Instagram Direct integration (webhook → Discuss livechat
channels, async queue, multi-page). Ported from Odoo 17 (`17.0.3.0`) to
**Odoo 16** (`16.0.3.0`, price 109.99 USD = 17 price + 10).

## Environment / test loop

- Instance: `/home/odoo-dbsl/Downloads/odoo/odoo_16.0/`; run
  `PYTHONPATH=odoo-16.0 ./venv/bin/python -m odoo -c odoo.conf ...`.
- Deps: base, mail, website, im_livechat (+ auto-installed website_livechat
  provides `livechat_visitor_id`). External: `html2text` (pip-installed in venv).
- Scratch test: fresh db `-i messenger --stop-after-init`; boot + `/web` 200.
- Installed on `odoo16ce`.

## 17 → 16 changes (do not revert)

| Area | 17 | 16 port |
|---|---|---|
| Channel model | `discuss.channel` / `discuss.channel.member` | `mail.channel` / `mail.channel.member` (global rename incl. bus payload strings, `discuss_channel_id_seq` → `mail_channel_id_seq`) |
| Discuss client action | tag `mail.discuss` | tag `mail.action_discuss` |
| Channel vals helper | `im_livechat._get_livechat_discuss_channel_vals()` (17+) | **removed** — channel vals built directly in `messenger_queue._process_facebook_message` and `controllers/webhook.py` (complete livechat dict incl. members) |
| Operator lookup | `_get_operator_info()` (17+) | `_get_random_operator()` w/ admin fallback |
| Member pinning | `write({'unpin_dt': False})` | `write({'is_pinned': True})` |
| Views | new-style `invisible=` exprs (14) | `attrs=` domains |

Unchanged & verified in 16: `mail.guest` (create/search), `author_guest_id`
on mail.message, `bus.bus._sendone(channel, type, payload)`,
`last_interest_dt`, member `fold_state/is_pinned/is_minimized`,
`custom_channel_name` (exists in 16!), OWL2 realtime JS (16 web client is
OWL2 — `messenger_realtime.js` loads unchanged).

## Conventions / notes

- `messenger.sender.discuss_channel_id` keeps its field NAME (only the
  comodel changed) — don't rename, it's referenced everywhere.
- `models/rename_channels.py`, `static/src/js/discuss_patch.js`,
  `messenger_simple.js`, `views/discuss_auto_popup.xml` are not loaded by the
  manifest — inert utilities.
- Real end-to-end flow needs a Facebook App (webhook verify + page token) —
  see TODO.md for the manual QA list.
