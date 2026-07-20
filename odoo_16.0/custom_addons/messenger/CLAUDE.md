# CLAUDE.md — messenger (Odoo 16)
Read AGENTS.md for the full port table. Quick facts: target 16.0, version
16.0.3.0, price 109.99 USD, installed+boot-verified on odoo16ce (2026-07-16).
Do-nots: model is mail.channel (NOT discuss.channel); discuss action tag is
mail.action_discuss; never call _get_livechat_discuss_channel_vals /
_get_operator_info (17+ only — vals are built inline); member pinning uses
is_pinned, not unpin_dt; views use attrs= domains.
