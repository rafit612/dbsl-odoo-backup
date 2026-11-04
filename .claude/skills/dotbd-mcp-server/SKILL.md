---
name: dotbd-mcp-server
description: Work on dotbd_mcp_server, the Odoo MCP server module. Use when adding MCP tools, changing MCP access rules or OAuth, running its tests and live checks, porting it to Odoo 20, or building its Enterprise add-ons.
---

# dotbd_mcp_server

Module: `odoo_19.0.20260626/custom_addons/dotbd_mcp_server`. Read its `CLAUDE.md` and `dev/TASKS.md` first.

## Add a tool

Inherit `dotbd.mcp.server` in `models/mcp_tools_*.py`, or from another module:

```python
@mcp_tool('open_invoices', 'Unpaid invoices for a customer.',
          {'type': 'object', 'properties': {'partner_id': {'type': 'integer'}},
           'required': ['partner_id'], 'additionalProperties': False}, read_only=True)
def tool_open_invoices(self, partner_id):
    moves, rule = self._gate('account.move')              # always first
    rows = moves.search_read([('partner_id', '=', partner_id)], ['name'], limit=self._limit(rule, None))
    self._audit(count=len(rows), record_ids=[r['id'] for r in rows])
    return {'invoices': rows}
```

Checklist:
1. `_gate(model, operation)` before touching data.
2. Pass caller-supplied fields, domains and order through `_fields_to_read`, `_checked_domain`, `_checked_order`.
3. Set `read_only=True` only if it truly writes nothing. Read-only sessions rely on it.
4. Call `_audit(...)`. Never log values unless `_log_values_on()`, and then through `_masked_values`.
5. Add allow and deny tests with a limited user. Tools are found automatically.

Raise `McpDenied` for rule refusals and `McpToolError` for input the AI can correct.

## Run the unit tests

```bash
bash ~/Downloads/odoo/pg-start.sh
mkdir -p $SCRATCH/addons && ln -sfn <module path> $SCRATCH/addons/dotbd_mcp_server
cd ~/Downloads/odoo/odoo_19.0.20260626/odoo-19.0.post20260626
../venv/bin/python -m odoo --addons-path=$SCRATCH/addons,odoo/addons --db_host=/tmp --db_port=5433 --db_user=odoo \
  -d mcp_t1 --data-dir=$SCRATCH/data -i dotbd_mcp_server --test-enable --test-tags=/dotbd_mcp_server \
  --stop-after-init --logfile=$SCRATCH/test.log --http-port=8181
grep -E "failed, |post-tests in" $SCRATCH/test.log
```

Output goes to the logfile. Use a new database, or `-u` in place of `-i`.

## Run the live checks

Unit tests share one cursor and one process, so they cannot find concurrency, cache or browser problems. Those checks found real bugs here.

1. Create a venv with `mcp` and `playwright`.
2. Start Odoo with `--workers=3 --http-port=8182`. Set `web.base.url` to `http://localhost:8182`.
3. Create the user `mina` (password `mina_pw_12345`) in the MCP User group, with an `mcp` key saved to a file. Expose `res.partner` with create and update.
4. Run these with `python -I`, from a folder other than the scripts':
   - `dev/live_checks/sdk_check.py <keyfile>`: the official SDK in every mode, plus OAuth.
   - `dev/live_checks/rate_check.py <keyfile> <limit>`: restart Odoo after changing the limit by SQL or shell, because workers cache it.
   - `dev/live_checks/ui_check.py <output folder>`: opens every screen in Chrome.

5. `dev/live_checks/security_check.py` replays the attacks (env: `MCP_BASE`, `MCP_KEY`, `MCP_PASSWORD`, `MCP_ADMIN_PASSWORD`, `MCP_DB`, optional `MCP_PUBLIC`). Wait a minute between runs, because it uses up the failed-login and registration limits.

The tab is at Settings > Users, through `/odoo/action-base.action_res_users/<id>`. `/odoo/res.users/<id>` opens a small default form with no tabs.

## Odoo 20

The copy is in `odoo_20.0+e.20260920/custom_addons/dotbd_mcp_server`, and `CLAUDE.md` lists the differences. Test with `--addons-path=<scratch>,addons,odoo/addons`, from the `odoo-20.0+e.20260920` folder, where `<scratch>` holds a symlink to the module.

## Protocol changes

Read the current spec first; don't work from memory. All version logic is in `core/protocol.py`. Requests with `_meta` are served as 2026-07-28 (stateless, strict headers, `resultType`, cache hints). `initialize` picks a legacy revision.

## Porting to Odoo 20

Convert `ir.model.access.csv` and `rules.xml` to `ir.access`. Recheck `make_key` against `ai_mcp`, which adds its own `scope` choice, and test side by side on a PostgreSQL with pgvector. See `dev/ENTERPRISE_PLAN.md`.
