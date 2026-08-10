#!/usr/bin/env python3
"""
Tally pre-migration validation utility.

Reads the Tally JSON export bundle (Master/DayBook/GrpSum/TrialBal/PandL/
StkSum/Bills + the customer-due Excel) from the given folder and reproduces
the Tally Data Assessment Report checks automatically, so the accountant's
fixes in Tally can be re-verified by just re-running this script against a
fresh export.

This script only READS files and PRINTS a report. It does not write
anything to Tally or to Odoo, and it does not "fix" any figure - some of
these problems (which account something belongs in, what stock rate is
correct, whether a debtor balance is still live) are accounting decisions,
not something a script can decide.

Usage:
    python3 tally_validation.py [folder]

If no folder is given, the script's own directory is used.
"""
import json
import os
import re
import sys
from datetime import datetime

FAIL = "FAIL"
WARN = "WARN"
OK = "OK"


def load_json(path):
    # Tally JSON exports are UTF-16LE with a BOM.
    with open(path, encoding="utf-16") as f:
        return json.load(f)


def _norm(name):
    """Normalize a ledger/party name for comparison: collapse whitespace
    (including embedded \\r\\n like the 'Chandpur Iron' case - which some
    Excel exports store as the literal escape text "_x000D_" rather than
    a real carriage return) and case."""
    name = re.sub(r"_x000[dDaA]_", " ", name or "")
    return re.sub(r"\s+", " ", name).strip().lower()


def amt(d, key="dspcldramta"):
    if not d:
        return 0.0
    return abs(d.get(key, 0) or 0)


class Report:
    def __init__(self):
        self.sections = []  # (title, status, lines[])

    def add(self, title, status, lines):
        self.sections.append((title, status, lines))

    def render(self):
        out = []
        out.append("=" * 78)
        out.append("TALLY PRE-MIGRATION VALIDATION REPORT")
        out.append("Generated: %s" % datetime.now().strftime("%Y-%m-%d %H:%M"))
        out.append("=" * 78)
        counts = {FAIL: 0, WARN: 0, OK: 0}
        for title, status, lines in self.sections:
            counts[status] += 1
            out.append("")
            out.append("[%s] %s" % (status, title))
            for l in lines:
                out.append("    " + l)
        out.append("")
        out.append("=" * 78)
        out.append("SUMMARY: %d OK, %d WARN, %d FAIL" % (counts[OK], counts[WARN], counts[FAIL]))
        if counts[FAIL]:
            out.append("RESULT: NOT READY FOR MIGRATION - resolve FAIL items in Tally and re-run.")
        elif counts[WARN]:
            out.append("RESULT: REVIEW WARNINGS - migration may proceed with caution once reviewed.")
        else:
            out.append("RESULT: CLEAN - no issues detected by this utility.")
        out.append("=" * 78)
        return "\n".join(out)


def check_master(folder, rpt):
    path = os.path.join(folder, "Master.json")
    if not os.path.exists(path):
        rpt.add("Master.json", FAIL, ["File not found."])
        return None
    data = load_json(path)
    tm = data.get("tallymessage", [])
    ledgers = [x for x in tm if x.get("metadata", {}).get("type") == "Ledger"]
    groups = [x for x in tm if x.get("metadata", {}).get("type") == "Group"]
    vouchers = [x for x in tm if x.get("metadata", {}).get("type") == "Voucher"]
    opening = [l for l in ledgers if l.get("openingbalance")]
    closing = [l for l in ledgers if l.get("closingbalance")]

    lines = [
        "Ledgers: %d, Groups: %d, Vouchers: %d" % (len(ledgers), len(groups), len(vouchers)),
        "Ledgers with an opening balance: %d / %d" % (len(opening), len(ledgers)),
        "Ledgers with a closing balance: %d / %d" % (len(closing), len(ledgers)),
    ]
    status = OK
    if len(vouchers) == 0:
        status = FAIL
        lines.append("No vouchers in this export - re-export from Tally with vouchers included.")
    if len(closing) == 0:
        status = FAIL if status == OK else status
        lines.append("No ledger carries a closing balance.")

    # duplicate ledger name check
    names = [l.get("metadata", {}).get("name", "").strip() for l in ledgers]
    dupes = {}
    for n in names:
        key = n.lower()
        dupes[key] = dupes.get(key, 0) + 1
    dup_names = [k for k, c in dupes.items() if c > 1]
    if dup_names:
        status = WARN if status == OK else status
        lines.append("Duplicate/near-duplicate ledger names: %s" % ", ".join(dup_names[:10]))
    else:
        lines.append("No duplicate ledger names.")

    # embedded newline / control char in names
    dirty = [n for n in names if re.search(r"[\r\n\t]", n)]
    if dirty:
        status = WARN if status == OK else status
        lines.append("Ledger name(s) with embedded line breaks: %s" % ", ".join(repr(d) for d in dirty))

    rpt.add("Master.json - masters export completeness", status, lines)
    return {"ledgers": ledgers, "groups": groups, "vouchers": vouchers}


def check_daybook(folder, rpt):
    path = os.path.join(folder, "DayBook.json")
    if not os.path.exists(path):
        rpt.add("DayBook.json", FAIL, ["File not found."])
        return
    data = load_json(path)
    tm = data.get("tallymessage", [])
    vouchers = [x for x in tm if x.get("metadata", {}).get("type") == "Voucher"]
    dates = sorted(set(v.get("date") for v in vouchers if v.get("date")))
    vtypes = sorted(set(v.get("vouchertypename", "?") for v in vouchers))
    with_ledger_entries = [v for v in vouchers if v.get("alllist") or v.get("ledgerentries.list")]

    lines = [
        "Vouchers: %d" % len(vouchers),
        "Date range: %s" % (", ".join(dates) if dates else "(none)"),
        "Voucher types present: %s" % (", ".join(vtypes) if vtypes else "(none)"),
    ]
    status = OK
    if len(vouchers) == 0:
        status = FAIL
        lines.append("No transactions at all in this export.")
    elif len(dates) <= 1:
        status = WARN
        lines.append("All vouchers fall on a single day - this does not look like a full period export.")
    if vouchers and not any("Sales" in t or "Purchase" in t or "Receipt" in t or "Payment" in t for t in vtypes):
        status = FAIL
        lines.append("No Sales/Purchase/Receipt/Payment vouchers found - only stock/journal movements.")

    rpt.add("DayBook.json - transaction history", status, lines)


def check_grpsum(folder, rpt, master_groups):
    path = os.path.join(folder, "GrpSum.json")
    if not os.path.exists(path):
        rpt.add("GrpSum.json", FAIL, ["File not found."])
        return None
    data = load_json(path)
    rows = data.get("dspaccbody", {}).get("dspaccline", [])
    names = [r["dspaccname"]["dspdispname"] for r in rows]
    primary_group_names = {g.get("metadata", {}).get("name") for g in master_groups if g.get("parent") is None} if master_groups else set()

    lines = ["Groups present in Group Summary: %s" % ", ".join(names)]
    status = OK
    if primary_group_names and len(names) < len(primary_group_names):
        status = WARN
        missing = primary_group_names - set(names)
        lines.append("Primary groups missing from this report: %s" % ", ".join(sorted(missing)))

    bank = next((r for r in rows if r["dspaccname"]["dspdispname"] == "Bank Accounts"), None)
    if bank:
        bank_amt = amt(bank["dspaccinfo"][0].get("dspcldramt"))
        lines.append("Bank Accounts balance: Tk %s" % format(bank_amt, ",.2f"))

    rpt.add("GrpSum.json - group summary coverage", status, lines)
    return {"bank_balance": amt(bank["dspaccinfo"][0].get("dspcldramt")) if bank else None}


def check_trial_balance(folder, rpt, master_groups):
    path = os.path.join(folder, "TrialBal.json")
    if not os.path.exists(path):
        rpt.add("TrialBal.json", FAIL, ["File not found."])
        return None
    data = load_json(path)
    rows = data.get("dspaccbody", {}).get("dspaccline", [])

    tb = {}
    tot_dr = tot_cr = 0.0
    for r in rows:
        name = r["dspaccname"]["dspdispname"]
        info = r["dspaccinfo"][0]
        dr = amt(info.get("dspcldramt"), "dspcldramta")
        cr = amt(info.get("dspclcramt"), "dspclcramta")
        tb[name] = {"debit": dr, "credit": cr}
        tot_dr += dr
        tot_cr += cr
    diff = tot_dr - tot_cr

    lines = [
        "Total Debit:  Tk %s" % format(tot_dr, ",.2f"),
        "Total Credit: Tk %s" % format(tot_cr, ",.2f"),
        "Difference:   Tk %s" % format(diff, ",.2f"),
        "Groups in Trial Balance: %d" % len(rows),
    ]
    status = OK
    if abs(diff) > 1:  # more than a rounding paisa
        status = FAIL
        lines.append("Trial Balance does NOT balance. Odoo will reject an unbalanced opening entry.")

    primary_group_names = {g.get("metadata", {}).get("name") for g in master_groups if g.get("parent") is None} if master_groups else set()
    if primary_group_names:
        missing = primary_group_names - set(tb.keys())
        if missing:
            status = FAIL if status != FAIL else status
            lines.append("Primary groups missing from Trial Balance: %s" % ", ".join(sorted(missing)))
            if "Suspense A/c" in missing or any("suspense" in m.lower() for m in missing):
                lines.append("Suspense A/c is absent - check it first, it usually holds unmatched postings.")

    if "Capital Account" in tb and tb["Capital Account"]["debit"] > tb["Capital Account"]["credit"]:
        status = FAIL if status != FAIL else WARN if status == OK else status
        lines.append("Capital Account carries a NET DEBIT balance (Tk %s) - capital should be credit."
                      % format(tb["Capital Account"]["debit"] - tb["Capital Account"]["credit"], ",.2f"))

    rpt.add("TrialBal.json - trial balance", status, lines)
    return tb


def check_pnl(folder, rpt, tb):
    path = os.path.join(folder, "PandL.json")
    if not os.path.exists(path):
        rpt.add("PandL.json", FAIL, ["File not found."])
        return None
    data = load_json(path)
    b = data.get("plbody", {})
    try:
        sales = b["pltradingsales"]["pldetail"][0]["plamt"][0]["bsmainamt"]
    except (KeyError, IndexError):
        sales = None
    cos = b.get("pltradingcost", {}).get("pldetail", [{}])[0].get("plcostofsales", {})
    purchase = None
    closing_stock = None
    try:
        purchase = abs(cos["plpurchase"]["plamt"][0]["plsubamt"])
        closing_stock = abs(cos["plclstock"]["plamt"][0]["plsubamt"])
    except (KeyError, IndexError):
        pass

    lines = []
    status = OK
    if sales is not None:
        lines.append("P&L Sales: Tk %s" % format(sales, ",.2f"))
    if purchase is not None:
        lines.append("P&L Purchases: Tk %s" % format(purchase, ",.2f"))
    if closing_stock is not None:
        lines.append("P&L Closing Stock: Tk %s" % format(closing_stock, ",.2f"))

    if tb and sales is not None:
        tb_sales = tb.get("Sales Accounts", {}).get("credit", 0)
        if tb_sales and abs(sales - tb_sales) / max(tb_sales, 1) > 0.05:
            status = FAIL
            ratio = sales / tb_sales if tb_sales else float("inf")
            lines.append("Trial Balance Sales (Tk %s) vs P&L Sales (Tk %s) differ by %.1fx - "
                          "these reports appear to cover different periods."
                          % (format(tb_sales, ",.2f"), format(sales, ",.2f"), ratio))

    rpt.add("PandL.json - profit & loss vs trial balance", status, lines)
    return {"closing_stock": closing_stock}


def check_stock(folder, rpt, pnl_closing_stock):
    path = os.path.join(folder, "StkSum.json")
    if not os.path.exists(path):
        rpt.add("StkSum.json", FAIL, ["File not found."])
        return
    data = load_json(path)
    rows = data.get("dspaccbody", {}).get("dspaccline", data.get("dspstkinfo", []))
    if not rows:
        # fallback: locate the first list of dicts anywhere in the structure
        def find_list(o):
            if isinstance(o, dict):
                for v in o.values():
                    if isinstance(v, list) and v and isinstance(v[0], dict) and "dspaccname" in v[0]:
                        return v
                    r = find_list(v)
                    if r:
                        return r
            return None
        rows = find_list(data) or []

    total_value = 0.0
    at_placeholder_rate = 0
    negative_qty = []
    for r in rows:
        name = r["dspaccname"]["dspdispname"]
        info = r.get("dspstkinfo", [{}])[0].get("dspstkcl", {})
        rate = info.get("dspclrate")
        val = info.get("dspclamta", 0) or 0
        qty_str = info.get("dspclqty", "")
        total_value += abs(val)
        if rate in ("1.00", "1"):
            at_placeholder_rate += 1
        m = re.match(r"(-?[\d.]+)", qty_str or "")
        if m and float(m.group(1)) < 0:
            negative_qty.append((name, qty_str))

    lines = [
        "Stock items: %d" % len(rows),
        "Items valued at exactly Tk 1.00/unit (placeholder rate): %d" % at_placeholder_rate,
        "Total stock value: Tk %s" % format(total_value, ",.2f"),
        "Items with negative quantity: %d" % len(negative_qty),
    ]
    status = OK
    if at_placeholder_rate:
        status = FAIL
        lines.append("Stock is not properly valued - cost of goods sold will be meaningless until fixed.")
    if negative_qty:
        status = FAIL
        lines.append("Negative stock: %s" % ", ".join("%s (%s)" % nq for nq in negative_qty[:10]))
    if pnl_closing_stock is not None and abs(total_value - pnl_closing_stock) > 1:
        status = WARN if status == OK else status
        lines.append("Stock Summary total (Tk %s) does not match P&L Closing Stock (Tk %s), gap Tk %s"
                      % (format(total_value, ",.2f"), format(pnl_closing_stock, ",.2f"),
                         format(abs(total_value - pnl_closing_stock), ",.2f")))

    rpt.add("StkSum.json - stock valuation", status, lines)


def check_bank_plausibility(rpt, bank_balance, tb):
    if bank_balance is None or not tb:
        return
    sales = tb.get("Sales Accounts", {}).get("credit")
    lines = ["Bank balance: Tk %s" % format(bank_balance, ",.2f")]
    status = OK
    if sales:
        ratio = bank_balance / sales
        lines.append("Annual sales (Trial Balance): Tk %s" % format(sales, ",.2f"))
        lines.append("Bank balance is %.2fx annual sales." % ratio)
        if ratio > 1.5:
            status = FAIL
            lines.append("Implausible for a trading company - likely LC movements posted one-sided into "
                          "the bank ledgers. Reconcile every bank ledger against the real bank statement.")
    rpt.add("Bank balance plausibility", status, lines)


def check_misclassified_ledgers(rpt, master_ledgers):
    if not master_ledgers:
        return
    income_group = "Indirect Incomes"
    expense_group = "Indirect Expenses"
    income_ledgers = [l for l in master_ledgers if l.get("parent") == income_group]
    expense_ledgers = [l for l in master_ledgers if l.get("parent") == expense_group]

    expense_keywords = ("exp", "loan", "cnf", "return", "ltr")
    suspicious_income = [
        l.get("metadata", {}).get("name") for l in income_ledgers
        if any(k in l.get("metadata", {}).get("name", "").lower() for k in expense_keywords)
        and "discount received" not in l.get("metadata", {}).get("name", "").lower()
    ]
    income_keywords = ("purchase", "loan back")
    suspicious_expense = [
        l.get("metadata", {}).get("name") for l in expense_ledgers
        if any(k in l.get("metadata", {}).get("name", "").lower() for k in income_keywords)
    ]

    lines = [
        "Ledgers under '%s': %d" % (income_group, len(income_ledgers)),
        "Ledgers under '%s': %d" % (expense_group, len(expense_ledgers)),
    ]
    status = OK
    if suspicious_income:
        status = FAIL
        lines.append("Likely EXPENSE ledgers misfiled under Indirect Incomes (%d): %s%s" % (
            len(suspicious_income), ", ".join(suspicious_income[:8]),
            " ..." if len(suspicious_income) > 8 else ""))
    if suspicious_expense:
        status = FAIL
        lines.append("Likely INCOME ledgers misfiled under Indirect Expenses (%d): %s" % (
            len(suspicious_expense), ", ".join(suspicious_expense)))
    if status == OK:
        lines.append("No obviously misclassified ledger names detected by keyword heuristic "
                      "(this is a heuristic, not a substitute for accountant review).")

    rpt.add("Ledger classification (Indirect Income/Expense)", status, lines)


def check_bills_and_dues(folder, rpt, master_ledgers, tb):
    bills_path = os.path.join(folder, "Bills.json")
    if not os.path.exists(bills_path):
        rpt.add("Bills.json", WARN, ["File not found - skipping receivables ageing check."])
        return

    data = load_json(bills_path)
    bills = data.get("billbody", {}).get("billdetail", [])
    ledger_names = {_norm(l.get("metadata", {}).get("name", "")) for l in (master_ledgers or [])}

    buckets = {"0-90 days": 0.0, "91-365 days": 0.0, "1-3 years": 0.0, "over 3 years": 0.0}
    counts = {k: 0 for k in buckets}
    total = 0.0
    missing_parties = []
    for b in bills:
        fixed = b.get("billfixed", {})
        party = fixed.get("billparty", "").strip()
        cl = b.get("billcl", [0])
        val = abs(cl[0]) if cl else 0
        overdue = b.get("billoverdue")
        try:
            days = int(overdue)
        except (TypeError, ValueError):
            days = 0
        total += val
        if days <= 90:
            k = "0-90 days"
        elif days <= 365:
            k = "91-365 days"
        elif days <= 3 * 365:
            k = "1-3 years"
        else:
            k = "over 3 years"
        buckets[k] += val
        counts[k] += 1
        if ledger_names and _norm(party) not in ledger_names:
            missing_parties.append(party)

    lines = ["Total bills: %d, total outstanding: Tk %s" % (len(bills), format(total, ",.2f"))]
    for k in buckets:
        share = (buckets[k] / total * 100) if total else 0
        lines.append("  %-14s %4d bills  Tk %14s  (%.1f%%)" % (k, counts[k], format(buckets[k], ",.2f"), share))
    status = OK
    if buckets["over 3 years"] / total > 0.5 if total else False:
        status = WARN
        lines.append("Majority of receivables are aged over 3 years with no provision visible - "
                      "accountant should decide write-off vs provisioning.")
    if missing_parties:
        status = FAIL
        lines.append("Bill parties not found in Master ledgers: %s" % ", ".join(sorted(set(missing_parties))[:10]))

    if tb:
        current_assets_cr = tb.get("Current Assets", {}).get("credit", 0)
        current_liab_cr = tb.get("Current Liabilities", {}).get("credit", 0)
        if current_liab_cr and abs(total - current_liab_cr) / current_liab_cr > 0.02:
            status = WARN if status == OK else status
            lines.append("Bills total (Tk %s) vs Trial Balance Current Liabilities (Tk %s): gap Tk %s"
                          % (format(total, ",.2f"), format(current_liab_cr, ",.2f"),
                             format(abs(total - current_liab_cr), ",.2f")))

    rpt.add("Bills.json - receivables/payables ageing", status, lines)


def check_customer_due_excel(folder, rpt, master_ledgers):
    import glob
    candidates = glob.glob(os.path.join(folder, "*due*.xlsx")) + glob.glob(os.path.join(folder, "*Due*.xlsx"))
    if not candidates:
        rpt.add("Customer due Excel", WARN, ["No 'due' Excel file found in folder - skipping."])
        return
    try:
        import openpyxl
    except ImportError:
        rpt.add("Customer due Excel", WARN, ["openpyxl not installed - skipping this check."])
        return

    path = candidates[0]
    wb = openpyxl.load_workbook(path, data_only=True)
    ledger_names = {_norm(l.get("metadata", {}).get("name", "")) for l in (master_ledgers or [])}

    status = OK
    lines = []
    for sheet in wb.sheetnames:
        ws = wb[sheet]
        rows = list(ws.iter_rows(values_only=True))
        total_row = None
        data_rows = []
        after_total = []
        seen_total = False
        for r in rows[1:]:
            if not r or r[0] is None:
                continue
            label = str(r[0]).strip().lower()
            val = r[1]
            if label == "total":
                total_row = val
                seen_total = True
                continue
            if isinstance(val, (int, float)):
                if seen_total:
                    after_total.append((r[0], val))
                else:
                    data_rows.append((r[0], val))

        all_rows = data_rows + after_total
        real_total = sum(v for _, v in all_rows)
        lines.append("Sheet '%s': stated total Tk %s, sum of all rows Tk %s"
                      % (sheet, format(total_row or 0, ",.2f"), format(real_total, ",.2f")))
        if after_total:
            status = FAIL
            for name, val in after_total:
                lines.append("  -> '%s' (Tk %s) sits BELOW the total row and is excluded from it."
                              % (name, format(val, ",.2f")))
        if total_row and abs(real_total - total_row) > 1:
            status = FAIL if status != FAIL else status
            lines.append("  Stated total does not match the sum of rows - gap Tk %s"
                          % format(abs(real_total - total_row), ",.2f"))

        if ledger_names:
            unmatched = [n for n, _ in all_rows if _norm(str(n)) not in ledger_names]
            if unmatched:
                status = WARN if status == OK else status
                lines.append("  Names not found in Tally masters: %s" % ", ".join(str(u) for u in unmatched[:10]))

    rpt.add("Customer due Excel vs Tally masters", status, lines)


def main():
    folder = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
    rpt = Report()

    master = check_master(folder, rpt)
    check_daybook(folder, rpt)
    grpsum = check_grpsum(folder, rpt, master["groups"] if master else None)
    tb = check_trial_balance(folder, rpt, master["groups"] if master else None)
    pnl = check_pnl(folder, rpt, tb)
    check_stock(folder, rpt, pnl["closing_stock"] if pnl else None)
    check_bank_plausibility(rpt, grpsum["bank_balance"] if grpsum else None, tb)
    check_misclassified_ledgers(rpt, master["ledgers"] if master else None)
    check_bills_and_dues(folder, rpt, master["ledgers"] if master else None, tb)
    check_customer_due_excel(folder, rpt, master["ledgers"] if master else None)

    print(rpt.render())


if __name__ == "__main__":
    main()
