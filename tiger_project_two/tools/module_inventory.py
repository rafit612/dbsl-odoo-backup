#!/usr/bin/env python3
"""Classify every Odoo 19 (Enterprise build) module for the metal trade project.

Writes odoo19_module_inventory.csv and 02_ODOO_MODULE_INVENTORY.md next to this folder.
Requirement IDs refer to 01_REQUIREMENTS_AND_FIT_GAP.md.
"""
import ast
import csv
import os
from collections import defaultdict
from pathlib import Path

ADDONS = Path("/home/odoo-dbsl/Downloads/odoo/odoo_19.0+e.20260626/odoo-19.0+e.20260626/odoo/addons")
OUT_DIR = Path(__file__).resolve().parent.parent

# module: (verdict, action, role in this project, requirement IDs)
CURATED = {
    # ---- platform
    "base": ("CORE", "Use", "Framework, companies, users, partners", "all"),
    "web": ("CORE", "Use", "Web client; kiosk screens are client actions on it", "KSK"),
    "mail": ("CORE", "Use", "Chatter and tracking on LC, processing orders, returns", "all"),
    "contacts": ("CORE", "Use", "Customers, LC vendors (beneficiaries), banks; customer search by phone", "DUE-05"),
    "base_import": ("CORE", "Use", "Import products, opening stock per LC lot", "QTY-01"),
    "uom": ("CORE", "Configure", "kg as stock/sales unit; Coil and Piece count units", "QTY-01"),
    "product": ("CORE", "Customise", "Count unit and nominal kg per coil/piece on the product", "QTY-01/02"),
    # ---- sales
    "sale": ("CORE", "Customise", "Quotation/order engine", "SAL-*"),
    "sale_management": ("CORE", "Customise", "Quotations: count + kg per line, stock-by-warehouse hint, due banner", "QTY-03, SAL-01..06"),
    "sale_stock": ("CORE", "Customise", "Delivery orders, delivery_status, returns linked to the order", "DLV-*, RET-*"),
    "sale_margin": ("REC", "Use", "Line margin from product cost (kg cost incl. landed LC cost)", "LC-06"),
    "sale_stock_margin": ("REC", "Use", "Margin uses real delivered cost", "LC-06"),
    # ---- purchase / import
    "purchase": ("CORE", "Customise", "Purchase quotation to the foreign vendor; LC reference and coil count per line", "LC-01/02"),
    "purchase_stock": ("CORE", "Customise", "Receipts create LC lots (lot name = LC number)", "LC-03"),
    "stock_landed_costs": ("CORE", "Customise", "LC margin, bank charges, duty, C&F, freight added to lot cost; linked to the LC", "LC-04"),
    "purchase_requisition": ("OPT", "Configure", "Alternative vendor quotations before opening the LC", "—"),
    "account_3way_match": ("OPT", "Configure", "Vendor bill only for received quantity (Enterprise)", "—"),
    "currency_rate_live": ("OPT", "Configure", "USD/EUR rates for foreign purchase orders (Enterprise)", "LC-01"),
    # ---- inventory
    "stock": ("CORE", "Customise", "Warehouses/stores, lots, reservation, backorders, returns, count ledger", "QTY-*, DLV-*"),
    "stock_account": ("CORE", "Customise", "Perpetual kg valuation; processing order moves carry cost from mother coil to cut coils/pieces", "PRC-04, LC-06"),
    "stock_picking_batch": ("OPT", "Configure", "Batch picking for a delivery vehicle", "—"),
    "stock_barcode": ("OPT", "Configure", "Scan lot labels in the store (Enterprise)", "—"),
    "stock_accountant": ("REC", "Use", "Stock valuation reports inside Accounting (Enterprise)", "LC-06"),
    # ---- manufacturing (evaluated for coil cutting)
    "mrp": ("OPT", "Evaluate", "Could cut coils with BOM + by-products, but needs a BOM per output mix and ignores count/LC; replaced by a light Processing Order (see 03 AD-3)", "PRC-01"),
    "mrp_account": ("OPT", "Evaluate", "Only relevant if MRP is chosen", "PRC-04"),
    "quality_control": ("OPT", "Configure", "Receipt inspection of imported coils (Enterprise)", "—"),
    # ---- accounting
    "account": ("CORE", "Customise", "Invoices, payments, receivable balance; previous due on invoice", "DUE-01..04"),
    "accountant": ("REC", "Use", "Full accounting app (Enterprise)", "DUE"),
    "account_accountant": ("REC", "Use", "Reconciliation, lock dates (Enterprise)", "DUE"),
    "account_reports": ("REC", "Use", "Aged receivable, partner ledger (Enterprise)", "DUE-03"),
    "account_followup": ("REC", "Use", "Payment follow-up and customer statement (Enterprise); module does not depend on it", "DUE-03"),
    "analytic": ("OPT", "Configure", "Optional analytic account per LC for expense reporting", "LC-06"),
    "spreadsheet_dashboard_sale": ("OPT", "Use", "Sales dashboard", "—"),
    "spreadsheet_dashboard_stock": ("OPT", "Use", "Inventory dashboard (Enterprise)", "—"),
    "l10n_bd": ("OPT", "Configure", "Client company localisation (chart, VAT). The module itself is country-neutral", "Localisation"),
}

NOT_NEEDED = {
    "mrp_workorder": "No shop-floor work orders: cutting is recorded as one processing order",
    "mrp_subcontracting": "No outside processing",
    "mrp_plm": "No engineering change orders",
    "product_expiry": "Metal has no expiry",
    "stock_dropshipping": "Drop-ship from another warehouse is an internal decision (DLV-04), not vendor dropship",
    "sale_product_matrix": "No colour × size grid",
    "purchase_product_matrix": "No colour × size grid",
    "repair": "No repair business",
    "project": "No project-based work",
    "sale_project": "No project-based work",
    "hr_timesheet": "No time-based billing",
    "sign": "Not in scope",
    "web_studio": "Logic lives in one module; Studio would split it",
    "account_asset": "Fixed assets are finance scope",
    "approvals": "Not requested",
    "sale_pdf_quote_builder": "Not requested",
    "product_margin": "Margin comes from LC profit and sale_margin",
    "planning": "No shift planning",
    "stock_delivery": "No carrier integration requested",
    "pos_sale": "No retail point of sale",
}

PREFIX_RULES = [
    ("test_", "Odoo internal test module"),
    ("theme_", "Website theme"),
    ("l10n_", "Country localisation — install only the one matching the client company"),
    ("pos_", "Point of Sale not used"),
    ("website", "Website / eCommerce not in scope"),
    ("payment_", "Online payment provider not in scope"),
    ("delivery_", "Shipping carrier connector not in scope"),
    ("whatsapp", "WhatsApp add-on not required"),
    ("voip", "VoIP add-on not required"),
    ("event", "Events not relevant"),
    ("mass_mailing", "Email marketing not relevant"),
    ("marketing_", "Marketing automation not relevant"),
    ("social", "Social media not relevant"),
    ("survey", "Surveys not relevant"),
    ("helpdesk", "Helpdesk not in scope"),
    ("industry_fsm", "Field service not relevant"),
    ("appointment", "Appointments not relevant"),
    ("sale_subscription", "Subscriptions not relevant"),
    ("sale_renting", "Rental not relevant"),
    ("sale_commission", "Sales commissions not in scope"),
    ("hr_", "HR / payroll out of scope (separate Tiger HR module exists)"),
    ("hr", "HR out of scope"),
    ("ai", "AI features not required"),
    ("esg", "ESG reporting not in scope"),
    ("iot", "IoT hardware not in scope"),
    ("fleet", "Vehicle fleet not relevant"),
    ("data_", "Data cleaning tool, not required"),
    ("cloud_storage", "Infrastructure choice"),
    ("auth_", "Authentication option, infrastructure choice"),
    ("documents", "Document management, not required"),
    ("spreadsheet", "Spreadsheet/dashboard for an app not in scope"),
    ("account_", "Accounting feature for other countries/regulations or finance options"),
    ("project", "Project bridge not in scope"),
    ("sale_", "Sales bridge for an app not in scope"),
    ("stock_barcode_", "Barcode bridge for an app not in scope"),
    ("quality", "Quality bridge not in scope"),
    ("mrp", "Manufacturing bridge not in scope"),
    ("purchase_", "Purchase bridge for an app not in scope"),
    ("stock_", "Inventory bridge for an app not in scope"),
    ("crm", "CRM not required"),
    ("sms", "SMS add-on not required"),
    ("partner", "Partner programs not relevant"),
    ("loyalty", "Loyalty programs not relevant"),
    ("google_", "Google integration, optional"),
    ("microsoft_", "Microsoft integration, optional"),
    ("mail_", "Mail bridge, technical"),
    ("im_", "Chat, technical"),
    ("knowledge", "Wiki not in scope"),
    ("planning", "Planning not in scope"),
    ("maintenance", "Maintenance not in scope"),
    ("timesheet", "Timesheets not in scope"),
    ("repair", "Repair not in scope"),
    ("rating", "Rating not required"),
    ("room", "Meeting rooms not relevant"),
    ("lunch", "Lunch not relevant"),
    ("website_", "Website not in scope"),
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
    installed = closure(mods, core | rec)
    changed = True
    while changed:
        changed = False
        for m, v in mods.items():
            if v["auto"] and not v["country_gated"] and m not in installed and v["depends"] and set(v["depends"]) <= installed:
                installed |= closure(mods, [m])
                changed = True

    rows = []
    for m, v in mods.items():
        if m in CURATED:
            verdict, action, role, reqs = CURATED[m]
            verdict = {"CORE": "1-Core (install)", "REC": "2-Recommended (Enterprise client)", "OPT": "3-Optional / evaluated"}[verdict]
        elif m in NOT_NEEDED:
            verdict, action, role, reqs = "5-Not needed", "—", NOT_NEEDED[m], "—"
        elif m in installed:
            verdict, action, role, reqs = "4-Installed automatically", "Use", "Technical dependency or auto-install bridge", "—"
        else:
            reason = next((r for p, r in PREFIX_RULES if m.startswith(p)), f"Not related to metal trading ({v['category'] or 'no category'})")
            verdict, action, role, reqs = "6-Not relevant", "—", reason, "—"
        rows.append({"module": m, "title": v["name"], "edition": v["edition"], "category": v["category"],
                     "summary": v["summary"], "verdict": verdict, "action": action,
                     "role_in_project": role, "requirements": reqs, "depends": " ".join(v["depends"])})

    with open(OUT_DIR / "odoo19_module_inventory.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["verdict"], r["module"])))

    by = defaultdict(list)
    for r in rows:
        by[r["verdict"]].append(r)

    lines = [
        "# 02 — Odoo 19 Module Inventory (checked for Tiger Stainless Steel)",
        "",
        f"Generated by `tools/module_inventory.py` from every `__manifest__.py` in `{ADDONS}` "
        "(Odoo 19.0 Enterprise build 2026-06-26). Full per-module data: `odoo19_module_inventory.csv`.",
        "",
        "## Totals", "", "| Verdict | Modules |", "|---|---|",
    ]
    for k in sorted(by):
        lines.append(f"| {k[2:]} | {len(by[k])} |")
    lines += [f"| **All modules** | **{len(rows)}** |", "",
              f"Community: {sum(r['edition'] == 'Community' for r in rows)} · Enterprise: {sum(r['edition'] == 'Enterprise' for r in rows)}. "
              f"Core + recommended + auto bridges = {len(installed)} modules.", "",
              "Action legend: **Use** = works as is · **Configure** = settings/master data only · "
              "**Customise** = inherited by the new module `dotbd_metal_trade` · **Evaluate** = considered and rejected or optional.", ""]

    for key, title in [("1-Core (install)", "1. Core modules — required by `dotbd_metal_trade`"),
                       ("2-Recommended (Enterprise client)", "2. Recommended for the Enterprise client (not required by the module)"),
                       ("3-Optional / evaluated", "3. Optional or evaluated")]:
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

    (OUT_DIR / "02_ODOO_MODULE_INVENTORY.md").write_text("\n".join(lines))
    print({k: len(v) for k, v in sorted(by.items())}, "total", len(rows))


if __name__ == "__main__":
    main()
