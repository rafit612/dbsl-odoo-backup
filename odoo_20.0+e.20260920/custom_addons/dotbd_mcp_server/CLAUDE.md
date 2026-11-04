# dotbd_mcp_server

Paid (OPL-1) MCP server for Odoo Community. Code is ours: never copy from the reference modules in `~/Downloads/MCP MODULE ODOO/`, whose licences forbid it. Read `dev/TASKS.md` and `dev/PLAN.md` first. The Enterprise plan is `dev/ENTERPRISE_PLAN.md`. The rules customers rely on are in `SECURITY.md`: change it when behaviour changes. The `dotbd-mcp-server` skill has the recipes.

## Layout

- `core/`: no Odoo imports. `protocol.py` (versions, headers), `policy.py` (permanent rules), `tool.py` (`@mcp_tool`).
- `controllers/mcp.py`: transport, login, rate limit, dispatch. `controllers/oauth.py`: OAuth.
- `models/mcp_server.py`: registry and `_gate`. `mcp_tools_*.py`: tools.

## Rules

- Every tool goes through `_gate`, and every field path through `_check_field_path`. No exceptions.
- No `sudo` for tool work. Any `sudo` needs a comment saying why.
- New features start off, read-only or admin-only.
- Test each tool with a limited user. Admin-only testing hides real bugs: it hid the `fields=['*']` crash.
- In tests, don't write `server or self.server`. An empty recordset is falsy, and that silently drops a restricted user.
- Parallel-write counters need READ COMMITTED (see `mcp_rate.py`). Tests can't catch this; run `dev/live_checks/rate_check.py`.
- A write tool must not change a model beyond the one it passed through `_gate`. One2many writes can delete children, so see `_check_one2many_write`.
- `@mcp_tool` closes the method to Odoo's external API. A public helper on `dotbd.mcp.server` without it is reachable by any user.
- Anything that returns records must log. `resources/read` once did not.
- AI Access on the user form may only narrow. Anything that reaches a model must pass `_user_allows`; `_gate` does it for tools.
- Never test the user in `@api.constrains`: Odoo runs constraints as superuser, so the check always passes. Use `create` and `write`.
- No `_sql_constraints`, `config_parameter` fields with truthy defaults, or settings fields starting with `default_`.

## Odoo 20 copy

`odoo_20.0+e.20260920/custom_addons/dotbd_mcp_server`. Port a change by hand, not by merge. Differences: `security/ir.access.csv` replaces the CSV and rules; `set_str`/`get_str` replace `set_param`/`get_param`; `models/res_groups.py` makes MCP User a light group; `bytes(attachment.raw)`; `odoo.http.session.SessionExpiredException`; `odoo.modules.db.list_dbs`; `res.partner.bank.account_number`; tests use `ir.access`.

## Test

PostgreSQL runs on port 5433. Start it with `bash ~/Downloads/odoo/pg-start.sh`. Use a scratch addons folder holding only a symlink to this module, because other folders in `custom_addons` break the scan.

Passing unit tests are not enough: also run the live checks in `dev/live_checks/` against a server with `--workers=3` on port 8182. They need a venv with `mcp` and `playwright`. `security_check.py` replays the attacks from `dev/SECURITY_REVIEW.md`; run it after any change to auth, tools or the gate.

## Release

Ship without `CLAUDE.md` and `dev/`. Bump the manifest version when adding a stored field. Commit by path, with no Claude attribution, as `rafit612`.
