# CLAUDE.md — Garments Planning & Production (Odoo 19, international module)

Presales + design workspace. **Client = partner/middleman**: a software company owner,
reselling to an end client (garment manufacturer). End client was promised 2 months;
we commit a **4-week build + 4 weeks acceptance support**. Two deliverables: a Solution Document
without prices (white-label, forwardable) and a Partner Quotation.
**The module is an international version**: no country, currency or tax is hard-coded;
localisation (`l10n_<country>`) is configuration chosen per client. Mention a country
only where the client's own document does (it currently does not). Client specs: `Garments Manufactring Planning Module.docx` (first) and
`Detail Garmnets Development Project.docx` (second, 84 points, 16 September 2026; full text in
`CLIENT_83_POINTS.md`, point-by-point status in `CLIENT_83_POINTS_STATUS.md`).
Module to build: **one module, `dotbd_garment_planning`** — every garment feature lives in it
(user decision 2026-09-14). No bridge or companion modules.

## Read in this order

1. [01_CLIENT_REQUIREMENT_FLOW.md](01_CLIENT_REQUIREMENT_FLOW.md) — requirement IDs, flow, worked scenario
2. [02_MODULE_MAPPING.md](02_MODULE_MAPPING.md) — standard / customise / new, per requirement
3. [03_GAP_AUDIT_AND_QUESTIONS.md](03_GAP_AUDIT_AND_QUESTIONS.md) — open questions, assumptions
4. [04_PLAN.md](04_PLAN.md) — phases, risks · [05_TODO.md](05_TODO.md) — state
5. [06_ARCHITECTURE.md](06_ARCHITECTURE.md) — decisions AD-1…AD-12
6. [07_IMPLEMENTATION.md](07_IMPLEMENTATION.md) — models, fields, methods, tests
7. [08_QUOTATION.md](08_QUOTATION.md) — contract baseline
8. [09_ODOO_MODULE_INVENTORY.md](09_ODOO_MODULE_INVENTORY.md) — all 1,451 Odoo modules classified (regenerate: `python3 tools/module_inventory.py`)
9. [10_ERP_INTEGRATION_MAP.md](10_ERP_INTEGRATION_MAP.md) — how modules link (L1…L20)
   · [11_INSTALL_AND_SETUP.md](11_INSTALL_AND_SETUP.md) — what installing the module installs, switches on and grants
10. Skill: [.claude/skills/odoo19-garment-planning/SKILL.md](.claude/skills/odoo19-garment-planning/SKILL.md)
11. Client deliverable: `client_delivery/build_proposal.py` → `.docx`

## Non-negotiables

1. **Planning layer over standard documents.** Yarn buying = `purchase.order`,
   knitting/dyeing = standard subcontracting, T&A = `project.task`, garments =
   `mrp.production`, dispatch = `stock.picking`. Never store a quantity a
   standard document already holds — compute it from that document.
2. **Verify against Odoo's own standard modules, not `custom_addons`.**
   Source: `/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626/odoo/addons`.
   The modules in `custom_addons/` are unrelated projects (user instruction,
   2026-09-14). Cite `file:line` when claiming an Odoo behaviour.
3. **One module, Odoo 19 Enterprise target** (client confirmed 2026-09-14). `depends` includes
   `project_enterprise`, `quality_mrp`, `mrp_account_enterprise` because they replace custom work;
   any further `OEEL-1` dependency needs a reason recorded in 06 AD-12. Odoo Online still cannot host it.
9. **The order project is the hub.** Every PO, subcontract PO, transfer and MO the plan
   creates must get the order `project_id` and `garment_plan_id` through one helper
   (`_garment_link_document`). A document without them breaks profitability and traceability
   silently — see 10_ERP_INTEGRATION_MAP.md.
10. **International.** No country/currency/tax in code or client text unless the client's
   own document names it.
11. **Installing the module must produce a working setup** (11_INSTALL_AND_SETUP.md): every new
   required app goes into `depends` (re-run the closure check), every required setting into the
   idempotent `_garment_apply_setup()`, every new model into the role groups' ACLs.
4. **Garment MOs are held in draft by overriding
   `stock.rule._should_auto_confirm_procurement_mo`** (`mrp/models/stock_rule.py:35`),
   not by removing the MTO route — the MTO link (`move_dest_ids`, `sale_line_id`,
   `reference_ids`) is what makes delivery reservation standard.
5. **Formulas are configuration.** The client's numbers contradict each other
   (03 G-01). Loss % per stage lives in `garment.loss.formula`; never hard-code 2.50, 25 kg, 20 pcs.
6. **Round up physical units** (bags, cones, cartons) with `math.ceil` on a
   UoM-rounded value; compare quantities with `uom.compare()`, never `==` on floats.
7. **Scope = IDs in 01.** A feature not traceable to an ID is a change request —
   flag it before building (quotation is fixed-price).
8. **Update docs with the work:** TODO checkboxes, PLAN "Challenges", ARCHITECTURE decisions.

## Odoo 19 gotchas relevant here

- `procurement.group` is gone → `stock.reference` (`reference_ids` on moves/MOs)
- `<list>` not `<tree>`; `<chatter/>`
- `_sql_constraints` silently ignored → `models.Constraint` / `models.UniqueIndex`
- `res.groups.category_id` gone → `res.groups.privilege` + `privilege_id`; `groups_id` → `group_ids`
- Search view `<group>` rejects `expand`/`string`
- View inheritance cannot use `@string` as xpath selector
- `@api.onchange` never fires for records created from code → put logic in `create()`/compute
- New stored field ⇒ bump manifest version (Odoo.sh `UndefinedColumn`)
- QWeb report `template_id` + `report_dotbd_garment_planning_` prefix must fit 63 chars
- OWL templates have no JS globals (`String`, `Math`…)

## Environment

- Enterprise source: `/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626`
- Venv: `/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/venv`, config `../odoo.conf`
- No `odoo-bin`: run `../venv/bin/python -m odoo -c ../odoo.conf ...` from the source root
- **Module source: `addons/dotbd_garment_planning/`** (this folder). Status 2026-09-18: **v19.0.3.18.0**, both client documents implemented (*Garments Manufactring Planning Module.docx* 42 sections and *Detail Garmnets Development Project.docx* 84 points — status sheet `CLIENT_83_POINTS_STATUS.md`), 146 tests green on an upgrade and on a fresh install. Demonstration: `client_delivery/Demonstration_Guide.md` (build-it-live script, verified numbers) and `tools/demo_from_scratch.py`; runners `tools/run.sh` / `tools/shell.sh`.
  Deployment/UAT: [12_DEPLOYMENT_AND_HANDOVER.md](12_DEPLOYMENT_AND_HANDOVER.md). User guide: `client_delivery/User_Guide.md` (docx: `python3 tools/md_to_docx.py`).
- PostgreSQL for this workspace listens on socket `/tmp`, **port 5433** (odoo.conf says 5432): pass `--db_port=5433`.
  `odoo.conf` has `dbfilter=^odoo19ee$` and a logfile: pass `--db-filter=<db>` and `--logfile=<file>`.
- `garment_base` = fresh DB with only the dependency apps (~2 min to rebuild). Fresh-install check:
  `createdb -h /tmp -p 5433 -U odoo -T garment_base garment_test` then
  `../venv/bin/python -m odoo -c ../odoo.conf -d garment_test --db_port=5433 --db-filter=garment_test --addons-path="/home/odoo-dbsl/Downloads/odoo/pakistan garments/addons,./odoo/addons" -i dotbd_garment_planning --test-enable --test-tags /dotbd_garment_planning --http-port=8170 --logfile=/tmp/garment_test.log --stop-after-init`
  (19.0 `--without-demo` is a boolean; demo is off by default). Result line: `grep "tests.result" <logfile>`.
- Browser tests (`tests/test_ui.py`) need `websocket-client` in the venv; without it Odoo **skips** them silently.
- `createdb -T garment_base` copies the database but **not the filestore**: copy `<data-dir>/filestore/garment_base` to the new DB name or asset bundles 404 and wkhtmltopdf hangs.
- Real PDF rendering needs a running HTTP server (HttpCase or a started server with `web.base.url` pointing at it).
- Demo data: wizard *Garments → Configuration → Load Demo Data* (`models/garment_demo.py`), or `odoo shell ... < tools/load_demo_scenario.py`. Module docs: `addons/dotbd_garment_planning/FEATURES.md`, `HOW_TO_USE.md`.
- If the systemd Odoo service is running on that DB, stop it before a one-off `-u`, start it after.
