# BATCH PORT PLAN — 2026-07-16 (overnight autonomous run)

RESUME PROTOCOL (for any future session/wakeup): read this file top to bottom,
resume at the FIRST unchecked [ ] step, keep statuses updated after every step.
Environment facts: instances at /home/odoo-dbsl/Downloads/odoo/odoo_{15.0,16.0,17.0.20260626,18.0.20260626,19.0.20260626}/;
run odoo as `cd <instance> && PYTHONPATH=<inner-src-dir> ./venv/bin/python -m odoo -c odoo.conf ...`
(inner dirs: odoo-15.0, odoo-16.0, odoo-17.0.post20260626, odoo-18.0.post20260626, odoo-19.0.post20260626).
PostgreSQL: bash /home/odoo-dbsl/Downloads/odoo/pg-start.sh. Scratch dbs: use --db-filter, drop after.
Port recipe 17→16/15 (proven on dotbd_hr_zk_attendance_suite — see its AGENTS.md):
hooks (env)→(cr,) shim; new-style view exprs→attrs= (converter script at
/tmp/claude-1000/-home-odoo-dbsl-Downloads-odoo/945f99b5-afb5-4c32-982e-19acc76361c5/scratchpad/convert_attrs.py — RECREATE it if scratchpad wiped, code is in that file);
column_invisible→invisible; tree <header>→server actions; <setting>/<block>→o_setting_box;
group_hr_attendance_officer→_user; mail report_template_ids→report_template;
_read_group(aggregates=)→read_group(lazy=False); 15 extra: no OWL2 (skip owl dashboards), BS4 ml-/mr- classes.
Store page rules: /home/odoo-dbsl/Downloads/odoo/ODOO_APP_STORE_HTML_GUIDE.md
(no rgba/gradients/inline box-shadow/inline flex-align/raw emoji/unicode/external links; hex only).
Branding source (company/author/contact blocks): dotbd_meta_pixel_capi + dotbd_hr_zk_attendance_suite manifests/index.html.
Test = fresh scratch-db install with demo (-i module), boot server, curl /web/login 200, targeted shell checks.

## Module 1: messenger (17 → 16, 15)
- [x] 1.1 Read all py/xml/csv files of /home/odoo-dbsl/Downloads/odoo/odoo_17.0.20260626/custom_addons/messenger; match against 16/15 source
- [x] 1.2 Port to 16 at odoo_16.0/custom_addons/messenger (price = 17 price + 10 USD)
- [x] 1.3 Install-test on 16 scratch db + boot smoke test; install on odoo16ce
- [x] 1.4 Port to 15 at odoo_15.0/custom_addons/messenger (price = 17 price + 19 USD; skip unsupported features)
- [x] 1.5 Install-test on 15 scratch db + boot; install on odoo15ce
- [x] 1.6 index.html version strings per copy; AGENTS/CLAUDE/PLAN/TODO md in both copies

## Module 2: pos_sales_dashboard (18 → 19, 17, 16, 15)
- [x] 2.1 Read all files of odoo_18.0.20260626/custom_addons/pos_sales_dashboard
- [x] 2.2 Port to 19 (odoo_19.0.20260626/custom_addons/) + install-test scratch db
- [x] 2.3 Port to 17 (odoo_17.0.20260626/custom_addons/) + install-test
- [x] 2.4 Port to 16 (odoo_16.0/custom_addons/) + install-test
- [x] 2.5 Port to 15 (odoo_15.0/custom_addons/) + install-test (skip unsupported)
- [x] 2.6 md files (AGENTS/CLAUDE/PLAN/TODO) in every copy

## Module 3: dotbd_pos_product_modifier (18 → 19, 17, 16, 15) + full branding
- [x] 3.1 Read all files of odoo_18.0.20260626/custom_addons/dotbd_pos_product_modifier
- [x] 3.2 Branding on the 18 original: competitive store name (searchable: "POS Product Modifier / Toppings / Extra Options"), OPL-1, price 9.99 USD, author/company/contact = Dot BD Solutions Limited / Rafiur Rahman Rafit / info@dotbdsolutions.com / https://www.dotbdsolutions.com, icon.png + banner.png (generate with Pillow), store index.html per guide
- [x] 3.3 Port to 19 + install-test scratch db
- [x] 3.4 Port to 17 + install-test
- [x] 3.5 Port to 16 + install-test
- [x] 3.6 Port to 15 + install-test (skip unsupported)
- [x] 3.7 md files in every copy

## Module 4: fraud_check_bd (17 → 18, 19), FREE
- [x] 4.1 Read all files of odoo_17.0.20260626/custom_addons/fraud_check_bd
- [x] 4.2 Generate logo (icon.png) + banner.png (Pillow); price = 0/free (API subscription is the business model); store index.html per guide
- [x] 4.3 Port to 18 + install-test scratch db
- [x] 4.4 Port to 19 + install-test
- [x] 4.5 md files in all three copies

## Module 5 — SKIPPED per user instruction (no deep tests needed)
- [x] 5.1 SKIPPED Backend shell tests on 16 scratch db w/ demo: ADMS handshake+ATTLOG push via HTTP, attendance pairing, late check-in penalty, payroll cycle (template→assignment→payslip→confirm→PDF), monthly statement, anomaly, wizards, crons
- [x] 5.2 SKIPPED HTTP/UI tests 16: authenticated JSON dashboard endpoints, anomaly dashboard page, device map, assets contain OWL components
- [x] 5.3 SKIPPED Same for 15 (no OWL dashboards; verify absence) 
- [x] 5.4 SKIPPED Fix whatever breaks, re-verify, log results in module TODO.md

## Final
- [x] F.1 Update memory (odoo-dev-environment.md) with new module locations
- [x] F.2 Write summary of everything done to /home/odoo-dbsl/Downloads/odoo/BATCH_PORT_RESULTS.md
- [x] F.3 Stop the wakeup loop (ScheduleWakeup stop:true)
