# 11 — Install & Setup: one module installs and configures everything

Client requirement references (section and page of the client's file `Garments Manufactring Planning Module.docx`) are mapped in `01_CLIENT_REQUIREMENT_FLOW.md` §0 and per feature in `addons/dotbd_garment_planning/FEATURES.md` §16.

**Goal (user requirement, 2026-09-14):** the client installs **one module, `dotbd_garment_planning`**,
and gets a working garment ERP: every required Odoo app installed, the right settings switched on,
starting data created, and users given the right access. Nothing to pick by hand in Apps or Settings.

Edition: **Odoo 19 Enterprise**. Hosting: Odoo.sh or own server (Odoo Online cannot run custom modules).
International: the client's country localisation is the only thing installed before our module.

Evidence paths are in `odoo_19.0+e.20260626/odoo-19.0+e.20260626/odoo/addons/…`, checked 2026-09-14.

---

## 1. Install sequence

```mermaid
flowchart LR
    A["New Odoo 19 Enterprise DB"] --> B["Company country + l10n_&lt;country&gt;<br/>(chart of accounts, taxes)"]
    B --> C["Install dotbd_garment_planning"]
    C --> D["Odoo installs all dependencies<br/>58 core apps + technical links"]
    D --> E["Module data files<br/>groups, attributes, work centres,<br/>T&A template, sequences"]
    E --> F["post_init_hook<br/>settings, MTO route, locations,<br/>resupply, quality points per warehouse"]
    F --> G["Ready: Garments menu,<br/>admin = Planning Manager"]
```

Command (on-premise / Odoo.sh shell):
```bash
python -m odoo -c odoo.conf -d <db> -i dotbd_garment_planning --stop-after-init
```

## 2. Apps installed automatically (manifest `depends`)

One explicit list; Odoo resolves the rest. Checked with a closure script: this list covers **all 58
core modules** of [09_ODOO_MODULE_INVENTORY.md](09_ODOO_MODULE_INVENTORY.md) with no gaps.

```python
'depends': [
    # Sales
    'sale_management', 'sale_product_matrix', 'sale_mrp', 'sale_project', 'sale_margin',
    # Purchase
    'purchase_stock', 'purchase_mrp', 'purchase_product_matrix', 'account_3way_match',
    # Inventory & costs
    'stock_landed_costs', 'mrp_landed_costs',
    # Manufacturing & subcontracting
    'mrp_subcontracting_purchase', 'mrp_subcontracting_account', 'mrp_subcontracting_landed_costs',
    'mrp_account_enterprise',
    # Project hub & T&A
    'project_enterprise', 'project_mrp_account', 'project_purchase', 'project_stock_account',
    # Quality
    'quality_mrp', 'mrp_subcontracting_quality',
    # Accounting
    'accountant', 'account_reports', 'currency_rate_live',
    # People, contacts, dashboards
    'hr', 'contacts',
    'spreadsheet_dashboard_mrp_account', 'spreadsheet_dashboard_stock', 'spreadsheet_dashboard_purchase_stock',
],
'post_init_hook': 'post_init_hook',
```

**Not in `depends`, switched on where Odoo already offers them** (standard `module_*` fields on the Purchase,
Inventory and Manufacturing settings pages, `base/models/res_config.py:350`): purchase agreements,
batch transfers, PLM, quality worksheets. Supplier → knitter dropship (`mrp_subcontracting_dropshipping`) and
the shop-floor tablet (`mrp_workorder`) are installed from Apps if wanted. (As built: not repeated on the
Garments settings page, to avoid two copies of the same switch.)

## 3. Settings switched on at install

`post_init_hook` creates a `res.config.settings` record and calls `execute()`, exactly as if an admin
ticked the boxes (implied groups are added to all internal users).

| Setting field | Evidence | Why the garment flow needs it |
|---|---|---|
| `group_product_variant` | `product` settings | Colour × Size variants |
| `group_uom` | `uom` settings | Pieces, Dozens, kg, cones, cartons |
| `group_stock_production_lot` | `stock/models/res_config_settings.py:13` | Yarn / dye lots |
| `group_lot_on_delivery_slip` | `stock/models/res_config_settings.py:17` | Lots on dispatch documents |
| `group_stock_multi_locations` | `stock/models/res_config_settings.py:46` | Quarantine / Rejected locations |
| `group_stock_adv_location` | `stock/models/res_config_settings.py:23` | Multi-step routes (MTO, subcontract resupply) |
| `group_mrp_routings` | `mrp/models/res_config_settings.py:17` | Work orders: Cutting, Sewing, QC, Packing |
| `group_analytic_accounting` | `analytic` settings | Order analytic accounts, profitability |

Also in the hook:

| Action | Evidence | Why |
|---|---|---|
| Activate route **Replenish on Order (MTO)** | archived by default: `stock/data/stock_data.xml:42-46` (`active=False`) | Garment MOs per sales order line (L4) |
| Resupply subcontractor on every warehouse (`subcontracting_to_resupply`) | `mrp_subcontracting/models/stock_warehouse.py:11`; route `mrp_subcontracting_data.xml:7` only on `warehouse0` | Yarn and grey fabric sent to knitters / dye mills |
| Create **Rejected** internal location per warehouse | — | Dyeing/knitting rejections, quality failures |
| Create quality points per warehouse: yarn receipt, knitter receipt, dye-mill receipt, cutting, embroidery, printing, sewing, final garment and packing — nine in all | `quality.point` `picking_type_ids`, `product_ids`, `failure_location_ids` (`quality/models/quality.py:45-70`) | Standard inspections (L18); client blueprint point 53 |
| Create the **stage locations** per warehouse: Cutting, Embroidery / Printing, Sewing, Finishing, Packing, Leftover, Waste (field `garment_stage_code` on `stock.location`) | — | Cut panels, work in progress and leftover fabric are real stock in their own place (points 51, 78) |
| Receipt Quality Control = 3 steps (company option, default 1 step): set `reception_steps='three_steps'` on every warehouse; receipt points on `qc_type_id` (else `in_type_id`), moved by `garment_setup_code` | `stock/models/stock_warehouse.py:196-201` (write → `_update_location_reception`, routes), push Input→QC→Stock `:779` | Standard Receive, Quality Control, then Store for clients with an inspection area |
| Store company defaults (colour/size attributes, T&A template, loss formula) | `res.company` garment fields | Settings page ready |

The hook body is one idempotent method, `res.company._garment_apply_setup()`, also exposed as a
**"Re-apply garment setup"** button in Settings (new company or new warehouse later).

```python
def post_init_hook(env):
    env['res.config.settings'].create({
        'group_product_variant': True, 'group_uom': True,
        'group_stock_production_lot': True, 'group_lot_on_delivery_slip': True,
        'group_stock_multi_locations': True, 'group_stock_adv_location': True,
        'group_mrp_routings': True, 'group_analytic_accounting': True,
    }).execute()
    env.ref('stock.route_warehouse0_mto').active = True
    env['res.company'].search([])._garment_apply_setup()
```

## 4. Starting data (data files, `noupdate="1"`)

| Data | Records |
|---|---|
| Product attributes | Colour, Size (variants created always) |
| Product categories | Garments, Yarn, Grey Fabric, Dyed Fabric, Accessories, Packing |
| Work centres | Cutting, Sewing, Quality Check, Packing (hourly cost 0, client fills) |
| T&A project template | 13 tasks: yarn procurement, knitting, grey inspection, dyeing, fabric inspection, cutting, sewing, embroidery, printing, finishing, packing, final inspection, dispatch |
| Fabric types | Single Jersey, Pique, Rib, Fleece |
| Attribute Style | no-variant attribute for style references (spec §38) |
| Unit Dozens | standard `uom.product_uom_dozen` activated by setup |
| Import templates | 8 xlsx files offered in the Import dialog (User Guide §2.2) |
| Activity type | "T&A Delay" |
| Loss formula | Default: knitting 0%, dyeing 0%, cutting 0% (client sets real values) |
| Sequences | GP/, GFP/, GDP/, GCP/, GFB/ |
| Scheduled action | Daily T&A delay activities |
| Activity type | "T&A delay" |

No products, prices, taxes or currencies are created — those are client data (international module).

## 5. User access (`res.users`)

Privilege **"Garments Planning"** (`res.groups.privilege`, category Manufacturing — Odoo 19 pattern,
same as `mrp/security/mrp_security.xml:5-15`). Each garment role **implies the standard app groups**, so
assigning one role gives the person working access in every app the process touches.

| Group (xml id) | Implies (verified xml ids) | Can do |
|---|---|---|
| Garment User `group_garment_user` | `sales_team.group_sale_salesman`, `purchase.group_purchase_user`, `stock.group_stock_user`, `mrp.group_mrp_user`, `project.group_project_user`, `quality.group_quality_user` | Read all plans and reports; enter orders; update T&A actuals and cutting actuals |
| Planner `group_garment_planner` | Garment User | Create / edit stage plans in Draft, submit, generate RFQ / subcontract PO drafts |
| Planning Manager `group_garment_manager` | Planner + `mrp.group_mrp_manager`, `purchase.group_purchase_manager`, `stock.group_stock_manager`, `project.group_project_manager`, `quality.group_quality_manager` | Approve, release MOs, re-plan, revise, edit locked fields, Garments settings |
| Garment Costing `group_garment_costing` | Garment User + `account.group_account_readonly` | BOM cost report, MO cost analysis, order profitability |
| Delivery Override `group_garment_delivery_override` | `stock.group_stock_user` | Validate deliveries above produced quantity |
| Per-stage roles (client blueprint point 69): Yarn Procurement User, Fabric / Dyeing / Cutting / Embroidery / Production / Quality / Packing Manager, Garments Administrator | Garment User or Planner (Administrator: Planning Manager) | The same working access, named after the desk that uses it, so a factory can hand out one role per department |

Group xml ids verified in: `sales_team/security/sales_team_security.xml`, `purchase/security/purchase_security.xml`,
`stock/security/stock_security.xml`, `mrp/security/mrp_security.xml`, `project/security/project_security.xml`,
`quality/security/quality.xml:10,18`, `account/security/account_security.xml`.

- **Administrator** becomes Planning Manager + Garment Costing through `user_ids` on our group records
  (`base.user_admin` is `noupdate`, so never write the user record itself).
- **Model access** (`ir.model.access.csv`): User = read; Planner = read/write/create on stage models;
  Manager = full incl. unlink; Costing = read on report models.
- **Record rules**: multi-company (`company_id in company_ids`) on every garment model; sudo only inside
  procurement hooks.

## 6. Settings → Garments (`res.config.settings` section)

Company-dependent (`related='company_id.…'`, `readonly=False`). **No field may start with `default_`**
(reserved by Odoo; breaks the whole settings page).

| Field | Purpose |
|---|---|
| `garment_colour_attribute_id`, `garment_size_attribute_id` | Which attributes mean colour and size |
| `garment_tna_template_id` | Project template copied for every garment order |
| `garment_export_analytic_prefix` | Prefix of export order analytic accounts (default EXPORT) |
| `garment_loss_formula_id` | Default knitting / dyeing / cutting loss |
| `garment_rejected_location_id` | Where rejected goods go |
| `garment_auto_rfq_on_approval` | Create RFQs automatically when Stage 1 is approved (spec §8 "configurable option") |
| `garment_delivery_control` | Block / warn when delivering above produced quantity |
| `garment_bag_capacity_kg` | Default yarn bag size |
| Button | "Re-apply garment setup" → `_garment_apply_setup()` |

## 7. Upgrade and uninstall

- **Upgrade** (`-u dotbd_garment_planning`): data files are `noupdate`, client edits survive; the idempotent setup runs again (AD-22); bump the
  manifest version whenever a stored field is added (Odoo.sh `UndefinedColumn`). Stop the Odoo service before
  a one-off `-u`, start it after.
- **Uninstall** removes garment models, fields and menus. Standard documents (SO, PO, MO, pickings,
  projects, invoices) and the installed apps stay.

## 8. Verification after install (`tests/test_install.py` + manual)

Automated and green on a fresh Enterprise DB (2026-09-14): items 1–6 in `tests/test_install.py`, screens in `tests/test_ui.py`.

- [ ] Garments menu visible for admin; admin in Planning Manager and Garment Costing
- [ ] New user with only "Garment User" can open Sales, Purchase, Inventory, Manufacturing, Project, Quality
- [ ] Variants, UoM, lots, multi-step routes, work orders, analytic accounting enabled
- [ ] Route "Replenish on Order (MTO)" active; resupply subcontractor enabled on each warehouse
- [ ] Rejected location, the 7 stage locations and the 9 quality points exist per warehouse
- [ ] Colour/Size attributes, 4 work centres, T&A template (13 tasks), fabric types, sequences exist
- [ ] Settings → Garments opens without error; "Re-apply garment setup" runs twice without duplicates
- [ ] Fresh DB: localisation first, then `-i dotbd_garment_planning` — no traceback
