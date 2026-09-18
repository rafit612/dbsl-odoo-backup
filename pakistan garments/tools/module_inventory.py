#!/usr/bin/env python3
"""Classify every Odoo 19 module for the garment planning project.

Writes odoo19_module_inventory.csv and 09_ODOO_MODULE_INVENTORY.md next to this folder.
"""
import ast
import csv
import os
from collections import defaultdict
from pathlib import Path

ADDONS = Path("/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626/odoo/addons")
OUT_DIR = Path(__file__).resolve().parent.parent

# module: (verdict, action, function in this project, requirement IDs)
# verdict: CORE = install, REC = recommended (mostly Enterprise), OPT = optional add-on
CURATED = {
    # ---- core platform
    "base": ("CORE", "Use", "Framework, companies, users, partners", "all"),
    "web": ("CORE", "Use", "Web client", "all"),
    "mail": ("CORE", "Use", "Chatter, activities, tracking on every plan and approval", "PLN-04/05"),
    "contacts": ("CORE", "Configure", "Buyers, yarn suppliers, knitters, dye mills, accessory vendors", "MST-01"),
    "base_import": ("CORE", "Use", "Excel/CSV import of master data and consumptions", "MST-01"),
    "resource": ("CORE", "Configure", "Working calendar and public holidays for T&A dates", "TNA-04"),
    "hr": ("CORE", "Use", "Departments and responsible employees on T&A tasks", "TNA-03"),
    # ---- sales
    "product": ("CORE", "Customise", "Garment/yarn/fabric/accessory products, Colour × Size variants; item type, yarn count/content fields", "SO-01, MST-01"),
    "uom": ("CORE", "Configure", "Pieces, Dozens, kg, cones, cartons", "SO-02, YRN-02"),
    "sale": ("CORE", "Customise", "Sales order engine", "SO-01..07"),
    "sale_management": ("CORE", "Customise", "Quotations/orders; export fields, dozens, plan button", "SO-01..07"),
    "sale_stock": ("CORE", "Use", "Delivery orders from sales orders, MTO procurement", "DEL-01"),
    "product_matrix": ("CORE", "Use", "Grid engine for variant entry", "SO-01"),
    "sale_product_matrix": ("CORE", "Configure", "Colour × size grid entry on sales orders", "SO-01"),
    "sale_mrp": ("CORE", "Use", "MO ↔ sales order line link (sale_line_id, mrp_production_ids)", "SO-06, MO-01"),
    "sale_project": ("CORE", "Configure", "Service product 'Order Plan' creates the order project from a T&A project template on confirmation", "TNA-01/02, SO-05"),
    "sale_purchase_stock": ("CORE", "Use", "Links MTO purchase orders (accessories) back to the sales order", "PLN-06"),
    "sale_margin": ("CORE", "Use", "Order margin on sales order", "ANA"),
    # ---- purchase
    "purchase": ("CORE", "Customise", "Yarn, accessory, knitting and dyeing purchase orders; plan references", "YRN-05, DYE-06"),
    "purchase_stock": ("CORE", "Use", "Receipts, vendor lead times, reordering for stock accessories", "YRN-05"),
    "purchase_mrp": ("CORE", "Use", "PO ↔ MO links", "PLN-06"),
    "purchase_product_matrix": ("CORE", "Configure", "Colour × size grid on purchase orders (labels, dyed fabric by colour)", "BOM-01"),
    "purchase_requisition": ("REC", "Configure", "Blanket orders / price agreements with yarn suppliers and dye mills; alternative RFQs", "YRN-05"),
    "account_3way_match": ("CORE", "Configure", "Vendor bills released only for quantities received (yarn, fabric)", "CTL"),
    # ---- inventory
    "stock": ("CORE", "Customise", "Warehouses, routes, lots, reservation, scrap; delivery guard", "DEL-01/02, CUT-04"),
    "stock_account": ("CORE", "Configure", "Perpetual valuation of yarn, grey, dyed fabric, WIP, FG", "BOM-05"),
    "stock_landed_costs": ("CORE", "Configure", "Freight, customs, clearing added to imported yarn/accessory cost", "ANA, BOM-05"),
    "mrp_landed_costs": ("CORE", "Use", "Landed costs on manufacturing orders", "BOM-05"),
    "stock_picking_batch": ("REC", "Configure", "Group deliveries per export shipment/container", "SO-04, DEL-01"),
    # ---- manufacturing
    "mrp": ("CORE", "Customise", "BOMs (multi-level, variant lines), MOs, work centres cutting/sewing/QC/packing, BoM Overview", "YRN-06, BOM-01..05, MO-01..03"),
    "mrp_account": ("CORE", "Configure", "Real MO cost, work-centre hourly cost, WIP, analytic lines", "BOM-05"),
    "mrp_subcontracting": ("CORE", "Configure", "Knitting and dyeing subcontract BOMs, resupply of yarn/grey fabric", "YRN-07/08, DYE-06/07"),
    "mrp_subcontracting_purchase": ("CORE", "Use", "Subcontract PO → receipt → subcontract MO", "YRN-07, DYE-06"),
    "mrp_subcontracting_account": ("CORE", "Use", "Valuation of stock at subcontractor and subcontract cost", "BOM-05"),
    "mrp_subcontracting_landed_costs": ("CORE", "Use", "Landed costs on subcontract receipts", "BOM-05"),
    "mrp_subcontracting_dropshipping": ("OPT", "Configure", "Yarn supplier delivers directly to knitter (no own receipt)", "YRN-07 (confirm Q4)"),
    "mrp_account_enterprise": ("CORE", "Use", "Production cost analysis report per MO (mrp.report)", "RPT-7"),
    "mrp_subcontracting_account_enterprise": ("CORE", "Use", "Subcontract cost in cost analysis", "RPT-7"),
    "mrp_workorder": ("REC", "Configure", "Shop-floor work orders (tablet) for cutting, sewing, QC, packing", "MO-02"),
    "mrp_workorder_hr_account": ("REC", "Use", "Employee labour cost of work orders into analytic", "BOM-05"),
    "mrp_plm": ("OPT", "Configure", "Engineering change orders for BOM changes after release", "PLN-05"),
    "quality": ("CORE", "Use", "Quality base", "MO-02"),
    "quality_control": ("CORE", "Configure", "Inspection points on yarn/fabric receipts (4-point) and final AQL", "MO-02, G-11"),
    "quality_mrp": ("CORE", "Configure", "Quality checks on garment MOs", "MO-02"),
    "mrp_subcontracting_quality": ("CORE", "Configure", "Quality checks on knitter / dye-mill receipts", "YRN-08, DYE-07"),
    # ---- project / T&A hub
    "project": ("CORE", "Customise", "Order project and T&A tasks; T&A fields on tasks", "TNA-01..05"),
    "project_account": ("CORE", "Use", "Project profitability panel", "ANA"),
    "project_mrp": ("CORE", "Customise", "MO.project_id: garment, fabric and subcontract MOs attached to the order project", "PLN-06, TNA"),
    "project_mrp_account": ("CORE", "Use", "MO costs in project profitability", "ANA"),
    "project_purchase": ("CORE", "Customise", "PO.project_id: yarn, dyeing, accessory POs attached to the order project", "PLN-06, ANA"),
    "project_stock": ("CORE", "Customise", "Picking.project_id: receipts, resupply, deliveries attached to the order project", "PLN-06"),
    "project_stock_account": ("CORE", "Configure", "Analytic entries for stock pickings of the project", "ANA"),
    "project_enterprise": ("CORE", "Use", "Task Gantt (planned_date_begin) for T&A", "TNA-05"),
    "web_gantt": ("CORE", "Use", "Gantt view engine", "TNA-05"),
    # ---- accounting
    "account": ("CORE", "Configure", "Invoices, vendor bills, payments, multi-currency (sales vs company currency)", "ANA"),
    "analytic": ("CORE", "Configure", "Analytic plan 'Export Orders', account per order", "SO-05, ANA"),
    "l10n_pk": ("OPT", "Configure", "Example of the client-country localisation (chart of accounts, taxes, withholding). Install the l10n_<country> matching the client company; Pakistan = l10n_pk", "Localisation"),
    "account_accountant": ("CORE", "Configure", "Full accounting (reconciliation, lock dates)", "ANA"),
    "accountant": ("CORE", "Use", "Accounting app", "ANA"),
    "account_reports": ("CORE", "Use", "P&L, balance sheet, analytic reports", "ANA"),
    "l10n_pk_reports": ("OPT", "Use", "Country report layouts (example: Pakistan); install the l10n_<country>_reports of the client company", "Localisation"),
    "currency_rate_live": ("CORE", "Configure", "Automatic exchange rates between sales currency and company currency", "ANA"),
    "account_budget": ("OPT", "Configure", "Cost budget per export order vs actual", "ANA"),
    # ---- dashboards / documents / optional
    "spreadsheet_dashboard": ("CORE", "Use", "Dashboards framework", "PLN-03"),
    "spreadsheet_dashboard_mrp_account": ("CORE", "Use", "Manufacturing cost dashboard", "RPT"),
    "spreadsheet_dashboard_stock": ("CORE", "Use", "Inventory dashboard", "RPT"),
    "spreadsheet_dashboard_purchase_stock": ("CORE", "Use", "Purchase dashboard", "RPT"),
    "documents": ("OPT", "Configure", "Tech packs, lab dip photos, buyer approvals as files", "DYE-05"),
    "documents_project": ("OPT", "Use", "Order project folders", "DYE-05"),
    "stock_barcode": ("OPT", "Configure", "Barcode scanning in store", "—"),
    "stock_barcode_mrp": ("OPT", "Use", "Barcode on MOs", "—"),
    "stock_barcode_mrp_subcontracting": ("OPT", "Use", "Barcode on subcontract receipts", "—"),
    "crm": ("OPT", "Configure", "Buyer inquiries before the sales order", "—"),
    "sale_crm": ("OPT", "Use", "Opportunity → quotation", "—"),
    "base_automation": ("OPT", "Configure", "No-code alerts (e.g. T&A delay notifications)", "TNA-05"),
    "maintenance": ("OPT", "Configure", "Knitting/sewing machine maintenance (outside quoted scope)", "—"),
    "mrp_maintenance": ("OPT", "Use", "Machine maintenance on work centres (outside quoted scope)", "—"),
}

NOT_NEEDED = {
    "mrp_mps": "Master production schedule is for make-to-stock forecasting; these orders are buyer-driven make-to-order",
    "planning": "Shift planning of employees; T&A uses project tasks",
    "approvals": "Stage approvals are tied to plan data (states in the new module); purchase double validation is standard",
    "approvals_purchase": "Purchase double validation exists in standard purchase (po_double_validation)",
    "approvals_purchase_stock": "Not needed, see approvals_purchase",
    "stock_dropshipping": "Customer dropship not in scope",
    "repair": "No repair business",
    "mrp_repair": "No repair business",
    "product_expiry": "Garments have no expiry dates",
    "mrp_product_expiry": "Garments have no expiry dates",
    "hr_timesheet": "T&A tracks quantities and dates, not hours",
    "timesheet_grid": "T&A tracks quantities and dates, not hours",
    "sale_timesheet": "No time-based invoicing",
    "hr_payroll": "Payroll out of scope",
    "hr_attendance": "Attendance out of scope",
    "l10n_pk_hr_payroll": "Payroll out of scope",
    "l10n_pk_hr_payroll_account": "Payroll out of scope",
    "sign": "Contract e-signature not in scope",
    "knowledge": "SOP wiki not in scope",
    "web_studio": "Studio customisations are not used; logic lives in the one new module",
    "account_asset": "Fixed assets are finance scope, not garment planning",
    "account_followup": "Customer follow-ups are finance scope",
    "sale_pdf_quote_builder": "Quotation PDF builder not needed",
    "product_margin": "Margins come from project profitability",
}

PREFIX_RULES = [
    ("test_", "Odoo internal test module"),
    ("theme_", "Website theme"),
    ("l10n_", "Country localisation — install only the one matching the client company's country"),
    ("pos_", "Point of Sale (retail/restaurant) not used"),
    ("website", "Website / eCommerce not in scope"),
    ("payment_", "Online payment provider not in scope"),
    ("delivery_", "Shipping carrier connector not in scope"),
    ("whatsapp", "WhatsApp messaging add-on not required"),
    ("voip", "Phone/VoIP add-on not required"),
    ("event", "Events not relevant"),
    ("mass_mailing", "Email marketing not relevant"),
    ("marketing_", "Marketing automation not relevant"),
    ("social", "Social media marketing not relevant"),
    ("survey", "Surveys not relevant"),
    ("helpdesk", "Helpdesk not in scope"),
    ("industry_fsm", "Field service not relevant"),
    ("appointment", "Appointments not relevant"),
    ("sale_subscription", "Subscriptions not relevant"),
    ("sale_renting", "Rental not relevant"),
    ("sale_commission", "Sales commissions not in scope"),
    ("hr_", "HR / payroll / recruitment out of scope"),
    ("ai", "AI features not required"),
    ("esg", "ESG reporting not in scope"),
    ("iot", "IoT hardware not in scope"),
    ("fleet", "Vehicle fleet not relevant"),
    ("data_merge", "Data cleaning tool, not required"),
    ("data_", "Data cleaning tool, not required"),
    ("cloud_storage", "Cloud attachment storage, infrastructure choice"),
    ("auth_", "Authentication option, infrastructure choice"),
    ("documents_", "Document management bridge for other apps"),
    ("spreadsheet_dashboard_", "Dashboard for an app not in scope"),
    ("account_avatax", "US tax service"),
    ("account_peppol", "European e-invoicing network"),
    ("account_bank_statement", "Bank statement import, finance setup"),
    ("project_", "Project bridge for an app not in scope"),
    ("sale_", "Sales bridge for an app not in scope"),
    ("stock_barcode_", "Barcode bridge for an app not in scope"),
    ("quality_", "Quality bridge for an app not in scope (IoT, repair, worksheets)"),
    ("mrp_", "Manufacturing bridge for an app not in scope"),
    ("purchase_", "Purchase bridge for an app not in scope"),
    ("stock_", "Inventory bridge for an app not in scope"),
    ("account_", "Accounting feature for other countries/regulations or finance options"),
    ("crm_", "CRM bridge not required"),
    ("sms", "SMS add-on not required"),
    ("partner", "Partner/membership programs not relevant"),
    ("loyalty", "Loyalty programs not relevant"),
    ("google_", "Google integration, optional infrastructure"),
    ("microsoft_", "Microsoft integration, optional infrastructure"),
]


def load():
    mods = {}
    for name in sorted(os.listdir(ADDONS)):
        mf = ADDONS / name / "__manifest__.py"
        if mf.is_file():
            d = ast.literal_eval(mf.read_text())
            mods[name] = {
                "name": d.get("name", ""),
                "category": d.get("category", ""),
                "summary": " ".join((d.get("summary") or d.get("name", "")).split()),
                "edition": "Enterprise" if d.get("license") == "OEEL-1" else "Community",
                "depends": d.get("depends", []),
                "auto": bool(d.get("auto_install")),
                # country-gated modules (l10n) only auto-install for a matching company country
                "country_gated": bool(d.get("countries")) or name.startswith("l10n_"),
            }
    return mods


def closure(mods, names):
    seen, stack = set(), list(names)
    while stack:
        m = stack.pop()
        if m in seen or m not in mods:
            continue
        seen.add(m)
        stack.extend(mods[m]["depends"])
    return seen


def main():
    mods = load()
    missing = [m for m in list(CURATED) + list(NOT_NEEDED) if m not in mods]
    if missing:
        raise SystemExit(f"curated modules not found in source: {missing}")

    core = {m for m, v in CURATED.items() if v[0] == "CORE"}
    rec = {m for m, v in CURATED.items() if v[0] == "REC"}
    installed_ce = closure(mods, core)
    installed_all = closure(mods, core | rec)
    # auto_install bridges fire when all their dependencies are installed (repeat until stable)
    changed = True
    while changed:
        changed = False
        for m, v in mods.items():
            if v["auto"] and not v["country_gated"] and m not in installed_all and v["depends"] and set(v["depends"]) <= installed_all:
                installed_all |= closure(mods, [m])
                changed = True

    rows = []
    for m, v in mods.items():
        if m in CURATED:
            verdict, action, function, reqs = CURATED[m]
            verdict = {"CORE": "1-Core (install)", "REC": "2-Recommended", "OPT": "3-Optional"}[verdict]
        elif m in NOT_NEEDED:
            verdict, action, function, reqs = "5-Not needed", "—", NOT_NEEDED[m], "—"
        elif m in installed_all:
            verdict, action, function, reqs = "4-Installed automatically", "Use", "Technical dependency or auto-install bridge of the modules above", "—"
        else:
            reason = next((r for p, r in PREFIX_RULES if m.startswith(p)), f"Not related to garment planning ({v['category'] or 'no category'})")
            verdict, action, function, reqs = "6-Not relevant", "—", reason, "—"
        rows.append({"module": m, "title": v["name"], "edition": v["edition"], "category": v["category"],
                     "summary": v["summary"], "verdict": verdict, "action": action,
                     "role_in_project": function, "requirements": reqs,
                     "depends": " ".join(v["depends"])})

    with open(OUT_DIR / "odoo19_module_inventory.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["verdict"], r["module"])))

    by = defaultdict(list)
    for r in rows:
        by[r["verdict"]].append(r)

    lines = [
        "# 09 — Odoo 19 Module Inventory & Cross-check",
        "",
        f"Generated by `tools/module_inventory.py` from every `__manifest__.py` in `{ADDONS}` "
        "(Odoo 19.0 Enterprise build 2026-06-26). Full per-module data: `odoo19_module_inventory.csv`.",
        "",
        "## Totals",
        "",
        "| Verdict | Modules |",
        "|---|---|",
    ]
    for k in sorted(by):
        lines.append(f"| {k[2:]} | {len(by[k])} |")
    lines += [f"| **All modules** | **{len(rows)}** |", "",
              f"Community: {sum(r['edition'] == 'Community' for r in rows)} · Enterprise: {sum(r['edition'] == 'Enterprise' for r in rows)}. "
              f"Core set pulls in {len(installed_ce)} modules with dependencies; core + recommended + auto bridges = {len(installed_all)}.",
              "",
              "Action legend: **Use** = works as is · **Configure** = settings/master data only · "
              "**Customise** = inherited by the one new module `dotbd_garment_planning`.", ""]

    for key, title in [("1-Core (install)", "1. Core modules — install"), ("2-Recommended", "2. Recommended"), ("3-Optional", "3. Optional add-ons")]:
        lines += [f"## {title}", "", "| Module | Edition | Action | Role in this project | Requirement IDs |", "|---|---|---|---|---|"]
        for r in sorted(by[key], key=lambda r: (r["action"] != "Customise", r["module"])):
            lines.append(f"| `{r['module']}` | {r['edition']} | {r['action']} | {r['role_in_project']} | {r['requirements']} |")
        lines.append("")

    lines += ["## 4. Installed automatically (dependencies and bridges)", "",
              ", ".join(f"`{r['module']}`" for r in sorted(by["4-Installed automatically"], key=lambda r: r["module"])), ""]
    lines += ["## 5. Checked and not needed", "", "| Module | Why not |", "|---|---|"]
    lines += [f"| `{r['module']}` | {r['role_in_project']} |" for r in sorted(by["5-Not needed"], key=lambda r: r["module"])]
    lines.append("")

    lines += ["## 6. Not relevant to this project", ""]
    groups = defaultdict(list)
    for r in by["6-Not relevant"]:
        groups[r["role_in_project"]].append(r["module"])
    for reason in sorted(groups, key=lambda g: -len(groups[g])):
        names = sorted(groups[reason])
        lines += [f"**{reason}** ({len(names)}): " + ", ".join(names), ""]

    (OUT_DIR / "09_ODOO_MODULE_INVENTORY.md").write_text("\n".join(lines))
    print({k: len(v) for k, v in sorted(by.items())}, "total", len(rows))
    unmatched = sorted(groups.keys() - {r for _, r in PREFIX_RULES})
    for u in unmatched:
        print("DEFAULT:", u, groups[u])


if __name__ == "__main__":
    main()
