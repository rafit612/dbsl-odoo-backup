# CLAUDE.md — Tiger Project Two (metal trade module, Odoo 19)

Client: **Tiger Stainless Steel Limited** (Bangladesh) — imports SS/aluminium coils under LC, cuts them,
sells by kg. Runs Odoo 19 **Enterprise on Odoo.sh**. Earlier Tiger work (opening data, HR) lives in
`odoo_19.0+e.20260626/custom_addons/dotbd_tigerss_*` — unrelated code, but its product xlsx shows real data shape.

**The module is international and goes to the Odoo Apps Store** (user, 2026-09-15): no country, currency,
tax or Bangla text in code or module docs. Mention Tiger only in this project folder's planning docs.

## Read in this order
1. [01_REQUIREMENTS_AND_FIT_GAP.md](01_REQUIREMENTS_AND_FIT_GAP.md) — IDs QTY/PRC/LC/SAL/DUE/DLV/RET/KSK, scenario
2. [02_ODOO_MODULE_INVENTORY.md](02_ODOO_MODULE_INVENTORY.md) — all Odoo 19 EE modules classified (`python3 tools/module_inventory.py`)
3. [03_ARCHITECTURE.md](03_ARCHITECTURE.md) — AD-1…AD-14
4. [PLANNING.md](PLANNING.md) · [TODO.md](TODO.md)
5. Skill: [.claude/skills/odoo19-metal-trade/SKILL.md](.claude/skills/odoo19-metal-trade/SKILL.md)
6. Module: `addons/dotbd_metal_trade/` — user guide `HOW_TO_USE.md`
7. Bridge: `addons/dotbd_metal_trade_mrp/` — coil cutting on Manufacturing / Shop Floor (03 AD-33, `04_MRP_SHOP_FLOOR_PLAN.md`); test with `-i ...,mrp,mrp_account,dotbd_metal_trade_mrp --test-tags /dotbd_metal_trade_mrp`. Shop Floor (Enterprise): `addons/dotbd_metal_trade_shop_floor/` auto-installs with `mrp_workorder`; add `mrp_workorder` to `-i` and `/dotbd_metal_trade_shop_floor` to the tags

## Non-negotiables
1. **kg is the only UoM**; coils / pieces are **forms** (`metal.product.form`, `mt_count_uom_id` + `mt_count_qty` on every line). One product can have several forms. Never store on-hand counts on quants — use the ledger views (AD-2). Read the SQL views with `_read_group`, not repeated `search()`.
2. **Standard documents first.** Deliveries, returns, landed costs, invoices stay standard; the module adds fields, buttons, wizards.
3. **Verify against Odoo's own source** (`odoo_19.0+e.20260626/odoo-19.0+e.20260626/odoo/addons`), cite `file:line`. Not `custom_addons`.
4. **Community dependencies only** (AD-1). Any Enterprise dependency needs a new AD.
5. Every button that only creates records shows a notification and a chatter note (user feedback, garment project).
6. Guide steps are verified on a fresh DB by `tools/walkthrough.py` before being called done.
7. New stored field ⇒ bump manifest version. Update TODO/PLANNING/03 with the work.
8. Every feature entry point calls `require_feature()` and its view element has `groups=` (AD-12). New feature ⇒ new group in `FEATURE_GROUPS`.
9. When code writes `product_uom_qty` on a confirmed sale line, write `price_unit`/`discount` too (AD-13).
10. A button added to the product template form also lands on the **variant** form (it inherits it); `_inherits` shares fields, not methods — define the method on `product.product` too.
11. Multi-company (AD-14): stock models stay strictly per company, the LC is branch-aware (`parent_of`), every model with `check_company=True` fields needs `_check_company_auto = True`, and no field may carry the same label as another field of the same model.

## Odoo 19 gotchas
`<list>` not `<tree>` · `<chatter/>` · `models.Constraint` (no `_sql_constraints`) · `res.groups.privilege` · `group_ids` ·
search `<group>` without `expand/string` · no `@string` xpath selectors · onchange doesn't run from code ·
OWL templates have no JS globals · `procurement.group` → `stock.reference` · valuation layers gone → `stock.move.value`.

## Environment
- Source: `/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626`, venv `../venv`, config `../odoo.conf`, run `../venv/bin/python -m odoo`.
- PostgreSQL: socket `/tmp`, **port 5433** (start: `/usr/lib/postgresql/18/bin/pg_ctl -D /home/odoo-dbsl/Downloads/odoo/pgdata -l /home/odoo-dbsl/Downloads/odoo/pgdata/server.log -o "-p 5433 -k /tmp" start`).
- `tiger2_base` = fresh DB with `sale_management, sale_stock, purchase_stock, stock_landed_costs` only.
- Test run:
  ```bash
  cd /home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626
  /usr/lib/postgresql/18/bin/dropdb -h /tmp -p 5433 -U odoo --if-exists tiger2_test
  /usr/lib/postgresql/18/bin/createdb -h /tmp -p 5433 -U odoo -T tiger2_base tiger2_test
  cp -r ../data-dir/filestore/tiger2_base ../data-dir/filestore/tiger2_test 2>/dev/null
  ../venv/bin/python -m odoo -c ../odoo.conf -d tiger2_test --db_port=5433 --db-filter=tiger2_test \
    --addons-path=/home/odoo-dbsl/Downloads/odoo/tiger_project_two/addons,./odoo/addons \
    -i dotbd_metal_trade --test-enable --test-tags /dotbd_metal_trade --http-port=8181 \
    --logfile=/tmp/tiger2_test.log --stop-after-init
  grep -E "tests.result|ERROR|FAIL" /tmp/tiger2_test.log
  ```
- Demo server: `http://127.0.0.1:8182`, login admin / admin, db filter `^tiger2_(demo|walk|showcase)$`:
  `tiger2_showcase` = Load Demo Data result (HOW_TO_USE Appendix D; delivery dates relative to 2026-09-16);
  `tiger2_demo` = module installed, nothing else (follow HOW_TO_USE from Part 1);
  `tiger2_walk` = the guide's finished story (built by `tools/walkthrough.py`). Started detached with `setsid nohup`,
  log `tiger_project_two/demo_server.log`; stops on reboot. Stop it by the PID listening on 8182, never `pkill -f`.
- Guide check: rebuild `tiger2_walk` from `tiger2_base`, install the module, then
  `../venv/bin/python -m odoo shell ... -d tiger2_walk --no-http < tools/walkthrough.py` → must end `WALKTHROUGH OK`.
- Enterprise/SMS databases show `confirm.stock.sms` on the first customer delivery validation — scripts must answer it.
