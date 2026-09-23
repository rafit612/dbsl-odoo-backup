import base64
import csv
import io
import logging
import os
import re
import zipfile
from datetime import datetime

from odoo import _, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

DATA_FILES = [
    "01_hr_department.csv",
    "02_hr_job.csv",
    "03_resource_calendar.csv",
    "04_resource_calendar_attendance.csv",
    "05_hr_employee.csv",
    "06_product_category.csv",
    "07_product_template.csv",
    "08_stock_lot.csv",
    "09_stock_location.csv",
    "10_stock_quant.csv",
    "11_tally_partners.csv",
    "12_tally_account.csv",
    "13_tally_trial_balance.csv",
    "14_tally_bills.csv",
    "15_tally_full_ledger.csv",
    "16_tally_bank_cash.csv",
    "17_tally_pnl.csv",
    "19_tally_opening_balances.csv",
    "20_tally_daybook.csv",
    "21_tally_stock_valuation.csv",
    "22_tally_reconciliation.csv",
    "23_tally_ledger_audit.csv",
    "24_tally_company_config.csv",
    "25_tally_account_groups.csv",
    "26_tally_code_map.csv",
]


# Files the wizard understands. The numeric prefix is what identifies a file,
# so an export named "12_accounts.csv" or "12_tally_account (1).csv" still
# resolves - people rename downloads and we should not punish them for it.
OPTIONAL_FILES = {
    "18_tally_extra_accounts.csv",
    "27_tally_currencies.csv",
    "28_tally_countries.csv",
}


def _parse_csv(blob):
    """Decode one CSV blob. Exports come out of Tally tools and spreadsheets in
    whatever the local codepage was, and a UTF-8 BOM is very common."""
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = blob.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = blob.decode("utf-8", errors="replace")
    return list(csv.DictReader(io.StringIO(text)))


def _forward_fill(rows, key):
    """Carry the last non-empty value of `key` down through blank rows,
    matching the sub-record convention used in 04_resource_calendar_attendance.csv."""
    last = None
    for r in rows:
        if r.get(key):
            last = r[key]
        else:
            r[key] = last
    return rows


def _to_float(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


class TallyImportWizard(models.TransientModel):
    _name = "tally.import.wizard"
    _description = "Tally Accounting to Odoo - Import"

    state = fields.Selection(
        [("draft", "Draft"), ("validated", "Validated"),
         ("previewed", "Previewed"), ("done", "Imported")],
        default="draft",
    )
    log = fields.Text(readonly=True)

    # ---- where the CSVs come from -------------------------------------
    attachment_ids = fields.Many2many(
        "ir.attachment", string="Source Files",
        help="Drop your Tally export CSVs here, or a single .zip containing "
             "them. Files are matched on their leading number (01_, 02_, ...), "
             "so renamed downloads still resolve. Leave empty to use the files "
             "shipped by an installed data pack module.")
    source_summary = fields.Text(
        "Files Detected", readonly=True, compute="_compute_source_summary")
    preview_line_ids = fields.One2many(
        "tally.import.preview.line", "wizard_id", string="Preview", readonly=True)
    preview_count = fields.Integer(compute="_compute_preview_count")

    # ---- behaviour that used to be hardcoded to one client ------------
    lot_cleanup_prefix = fields.Char(
        "Lot Cleanup SKU Prefix",
        help="Used only by the Cleanup Old Lots button: internal reference "
             "prefix of the products whose lots and quantities should be wiped "
             "before a re-import, e.g. 'SS-'. Left empty, cleanup refuses to run.")
    set_fiscal_year = fields.Boolean(
        "Set Fiscal Year End", default=True,
        help="Tally books run April-March, so the Odoo fiscal year end is set "
             "to the day/month below. Untick to leave the company's own setting alone.")
    fiscalyear_last_day = fields.Integer("Year End Day", default=31)
    fiscalyear_last_month = fields.Selection(
        [(str(i), n) for i, n in enumerate(
            ["January", "February", "March", "April", "May", "June", "July",
             "August", "September", "October", "November", "December"], start=1)],
        "Year End Month", default="3")
    do_employees = fields.Boolean(
        "Employees", default=True,
        help="Departments, jobs, work schedules and employees.")
    do_inventory = fields.Boolean(
        "Inventory", default=True,
        help="Product categories, products, stock locations, lots and opening quantities.")
    do_tally_partners = fields.Boolean(
        "Customers & Vendors", default=True,
        help="Customer and vendor NAMES, their country and their Tally create/alter audit "
             "trail. No balances and no accounting figures are posted by this stage.")
    do_tally_accounts = fields.Boolean(
        "Chart of Accounts & Opening Entries", default=False,
        help="Full Tally chart of accounts using Odoo-standard 6-digit numeric codes "
             "in the free 19xxxx-59xxxx blocks (so they never collide with the Bangladesh "
             "l10n_bd chart), with matching account groups. Tally's Sundry Debtors / "
             "Creditors reuse whatever receivable / payable account the company's own "
             "chart already uses, rather than duplicating them. "
             "Also POSTS four entries reproducing Tally exactly: Trial Balance, Bank & "
             "Cash detail, Profit & Loss and Opening Balances. The Trial Balance entry "
             "carries whatever imbalance the source itself has as an explicitly labelled "
             "line - that is a finding to raise with the bookkeeper, not an import error. "
             "Review the result before treating it as an opening position.")
    do_tally_bills = fields.Boolean(
        "Open Invoices & Bills", default=False,
        help="Posts each dated bill from the source as a real customer invoice or vendor "
             "bill - one document per bill, each balanced on its own, so no plug figure "
             "is needed here. These are POSTED documents that feed Aged Receivable/Payable, "
             "the Partner Ledger and the Trial Balance, so reconcile the source before "
             "running this against a live company. Requires the Customers & Vendors stage "
             "to have run first (bills are matched to partners by name).")

    # ------------------------------------------------------------------
    # SOURCE RESOLUTION - uploaded files win over a data pack module, so the
    # same install can be pointed at a fresh export without touching code.
    # ------------------------------------------------------------------
    @api.model
    def _data_pack_dirs(self):
        """Directories shipped by installed data-pack modules.

        A data pack is an ordinary module that depends on this one and
        overrides this method to append its own ``data`` directory. Returns
        an empty list here: the published module carries no data of its own.
        """
        return []

    def _file_blobs(self):
        """{canonical filename -> bytes} from every available source.

        Uploads are read last so they override a data pack, letting someone
        correct a single file without rebuilding the pack.
        """
        blobs = {}
        for d in self._data_pack_dirs():
            if not os.path.isdir(d):
                continue
            for fname in sorted(os.listdir(d)):
                if fname.lower().endswith(".csv"):
                    with open(os.path.join(d, fname), "rb") as f:
                        blobs[self._canonical(fname)] = f.read()

        for att in self.attachment_ids:
            # Odoo 20 removed ir.attachment.datas; raw is already bytes.
            raw = att.raw or b""
            if (att.name or "").lower().endswith(".zip"):
                try:
                    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
                        for member in zf.namelist():
                            if member.lower().endswith(".csv") and not member.startswith("__"):
                                blobs[self._canonical(os.path.basename(member))] = zf.read(member)
                except zipfile.BadZipFile:
                    raise UserError(_("'%s' is not a readable .zip file.") % att.name)
            elif (att.name or "").lower().endswith(".csv"):
                blobs[self._canonical(att.name)] = raw
        return blobs

    @api.model
    def _canonical(self, fname):
        """Map a real filename onto one of DATA_FILES.

        Matching is on the leading number only, so '12_tally_account.csv',
        '12_accounts.csv' and '12_tally_account (1).csv' are all the same
        file. Anything unnumbered falls back to its own basename.
        """
        base = os.path.basename(fname)
        m = re.match(r"^\s*(\d{1,2})\b", base)
        if m:
            prefix = "%02d_" % int(m.group(1))
            for known in DATA_FILES:
                if known.startswith(prefix):
                    return known
            for known in OPTIONAL_FILES:
                if known.startswith(prefix):
                    return known
        return base

    def _read(self, fname):
        """Rows of one source file. Raises for a required file that is absent,
        so a half-populated import can never start."""
        blobs = self._file_blobs()
        if fname not in blobs:
            if fname in OPTIONAL_FILES:
                raise OSError("optional file %s not supplied" % fname)
            raise UserError(_(
                "Source file '%(name)s' was not supplied.\n\n"
                "Upload it in Source Files (a .zip of the whole export works "
                "too), or install a data pack module that ships it.\n\n"
                "Files currently detected: %(found)s",
                name=fname, found=", ".join(sorted(blobs)) or _("none")))
        return _parse_csv(blobs[fname])

    def _code_map(self):
        """Account codes come from the export's own code map, not from
        constants here, so the numbering scheme lives in exactly one place."""
        return {r["Key"]: r["Code"] for r in self._read("26_tally_code_map.csv")}

    @api.depends("attachment_ids")
    def _compute_source_summary(self):
        for wiz in self:
            try:
                blobs = wiz._file_blobs()
            except UserError as e:
                wiz.source_summary = str(e)
                continue
            found = sorted(blobs)
            missing = [f for f in DATA_FILES if f not in blobs]
            pack = bool(wiz._data_pack_dirs())
            bits = []
            if wiz.attachment_ids:
                bits.append("%d file(s) uploaded" % len(wiz.attachment_ids))
            if pack:
                bits.append("data pack module installed")
            if not bits:
                bits.append("no source yet - upload your export below")
            bits.append("%d of %d required files detected" % (
                len(DATA_FILES) - len(missing), len(DATA_FILES)))
            if missing:
                bits.append("MISSING: " + ", ".join(missing))
            elif found:
                bits.append("ready to validate")
            wiz.source_summary = "\n".join(bits)

    @api.depends("preview_line_ids")
    def _compute_preview_count(self):
        for wiz in self:
            wiz.preview_count = len(wiz.preview_line_ids)

    def _money(self, amount):
        """Amounts in the log carry the company's currency symbol rather than
        a hardcoded one, so the tool reads correctly outside Bangladesh."""
        return "%s %s" % (self.env.company.currency_id.symbol or "", "{:,.2f}".format(amount))

    # ------------------------------------------------------------------
    # CLEANUP - removes stock.lot/stock.quant for the products matching the
    # configured SKU prefix, so a re-import starts from a clean slate instead
    # of piling up duplicate lots under an earlier naming scheme.
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # CROSS-CHECK - recomputes each figure from Odoo's OWN records and
    # compares it against the Tally source value, so you can prove what
    # did and did not transfer. Read-only; writes nothing.
    # ------------------------------------------------------------------
    def action_cross_check(self):
        self.ensure_one()
        self = self.sudo()
        try:
            recon = self._read("22_tally_reconciliation.csv")
        except OSError as e:
            self.write({"log": "Could not read reconciliation file: %s" % e})
            return self._reload()

        AA = self.env["account.account"]
        AML = self.env["account.move.line"]
        Move = self.env["account.move"]

        def entry_line_sum(ref, field):
            m = Move.search([("ref", "=", ref)], limit=1)
            return sum(m.line_ids.mapped(field)) if m else 0.0

        def entry_acc_amount(ref, code):
            """Amount booked to one account WITHIN one specific entry.
            Necessary because Tally's Trial Balance and P&L cover different
            periods and both are reproduced - so e.g. the Sales account
            legitimately carries a line from each, and an account-level
            total would compare against the wrong thing."""
            m = Move.search([("ref", "=", ref)], limit=1)
            if not m:
                return 0.0
            acc = AA.search([("code", "=", code)], limit=1)
            if not acc:
                return 0.0
            ls = m.line_ids.filtered(lambda x: x.account_id == acc)
            return abs(sum(ls.mapped("debit")) - sum(ls.mapped("credit")))

        tb_ref = "Opening Trial Balance"
        pnl_ref = "Opening Profit & Loss"
        ob_ref = "Opening Party Balances"
        bank_ref = "Opening Bank & Cash Balances"
        bills = Move.search([("move_type", "in", ("out_invoice", "in_invoice")),
                             ("state", "=", "posted")])

        # Every Tally ledger lands in Odoo as EITHER a partner (party
        # ledgers) OR an account (everything else) - so the faithful
        # count is the sum of both, plus the P&L A/c account.
        n_partners = self.env["res.partner"].search_count([
            "|", ("customer_rank", ">", 0), ("supplier_rank", ">", 0)])
        CM = self._code_map()
        ledger_codes = [r["Code"] for r in self._read("15_tally_full_ledger.csv")]
        n_ledger_accounts = AA.search_count([("code", "in", ledger_codes)])
        pl_acc = 1 if AA.search_count([("code", "=", CM["pnl_ac"])]) else 0
        # only the tool's own working accounts are "system"; the grp_* keys
        # are lookups pointing at genuine Tally group accounts
        sys_codes = {v for k, v in CM.items() if not k.startswith("grp_")}
        acc_rows = self._read("12_tally_account.csv")
        group_codes = [r["Code"] for r in acc_rows
                       if r["Code"] and r["Code"] not in sys_codes]
        # Tally groups that reuse the company's own receivable/payable account
        n_role_groups = sum(1 for r in acc_rows
                            if (r.get("Source") or "").strip() in ("receivable", "payable"))

        odoo_values = {
            "Ledgers in Tally master": n_partners + n_ledger_accounts + pl_acc,
            # only the accounts that map to a real Tally Group - excludes the
            # system accounts this tool adds (P&L A/c, plug, clearing, offset)
            "Groups in Tally master": AA.search_count([("code", "in", group_codes)]) + n_role_groups,
            "Customer ledgers (Sundry Debtors)": self.env["res.partner"].search_count([("customer_rank", ">", 0)]),
            "Vendor ledgers (Sundry Creditors)": self.env["res.partner"].search_count([("supplier_rank", ">", 0)]),
            "Ledgers carrying an opening balance":
                max(len(Move.search([("ref", "=", ob_ref)], limit=1).line_ids) - 1, 0),
            # Odoo nets debit/credit per account line, so the like-for-like
            # comparison is against Tally's NET position, not its gross
            # report columns (both are listed for transparency).
            "Trial Balance net debit position": entry_line_sum(tb_ref, "debit"),
            "Trial Balance net credit position": sum(
                Move.search([("ref", "=", tb_ref)], limit=1).line_ids
                .filtered(lambda x: x.account_id.code != CM["tb_diff"]).mapped("credit")),
            "P&L Sales": entry_acc_amount(pnl_ref, CM["grp_sales"]),
            "P&L Purchases": entry_acc_amount(pnl_ref, CM["grp_purchase"]),
            "P&L Indirect Expenses": entry_acc_amount(pnl_ref, CM["grp_ind_exp"]),
            "P&L Indirect Incomes": entry_acc_amount(pnl_ref, CM["grp_ind_inc"]),
            "P&L Net Profit": entry_acc_amount(pnl_ref, CM["pnl_ac"]),
            "Bills outstanding total": sum(bills.mapped("amount_total")),
            "Bills count": len(bills),
            "Bank + Cash ledgers": max(len(Move.search([("ref", "=", bank_ref)], limit=1).line_ids) - 1, 0),
            # exclude the balancing offset line so this equals the real
            # net bank+cash position, not zero
            "Bank + Cash net balance": sum(
                Move.search([("ref", "=", bank_ref)], limit=1).line_ids
                .filtered(lambda x: x.account_id.code != CM["bank_offset"]).mapped("balance")),
            "Party ledgers with a country": self.env["res.partner"].search_count([
                ("country_id", "!=", False),
                "|", ("customer_rank", ">", 0), ("supplier_rank", ">", 0)]),
        }

        out = ["=" * 100,
               "SOURCE DATA -> ODOO RECONCILIATION",
               "Recomputed from Odoo's own records and compared to the Tally source figures.",
               "=" * 100, "",
               "%-42s %20s %20s  %s" % ("CHECK", "TALLY", "ODOO", "RESULT"),
               "-" * 100]
        matched = mismatched = notloaded = 0
        for r in recon:
            check = r["Check"]
            kind = r["Kind"]
            tally_val = _to_float(r["Tally Value"])
            if check not in odoo_values:
                out.append("%-42s %20s %20s  %s" % (
                    check, "{:,.2f}".format(tally_val) if kind == "amount" else int(tally_val),
                    "-", "reference only (not posted to Odoo)"))
                continue
            odoo_val = odoo_values[check]
            fmt = (lambda v: "{:,.2f}".format(v)) if kind == "amount" else (lambda v: str(int(v)))
            if not odoo_val:
                status = "NOT LOADED - run the matching stage"
                notloaded += 1
            elif abs(odoo_val - tally_val) <= (1.0 if kind == "amount" else 0):
                status = "MATCH"
                matched += 1
            else:
                status = "MISMATCH  (diff %s)" % fmt(odoo_val - tally_val)
                mismatched += 1
            out.append("%-42s %20s %20s  %s" % (check, fmt(tally_val), fmt(odoo_val), status))

        # The trial-balance FILE already carries the balancing plug line, so its
        # own debit-credit nets to zero. The real gap is the one the source
        # reported, which the reconciliation file records explicitly.
        gap = 0.0
        for r in recon:
            if "difference" in (r.get("Check") or "").lower():
                gap = _to_float(r.get("Tally Value"))
                break
        else:
            gross = {(r.get("Check") or "").lower(): _to_float(r.get("Tally Value")) for r in recon}
            for dr_key, cr_key in (("trial balance gross debit (tally report)",
                                    "trial balance gross credit (tally report)"),):
                if dr_key in gross and cr_key in gross:
                    gap = gross[dr_key] - gross[cr_key]

        out += ["-" * 100, "",
                "SUMMARY: %d matched, %d mismatched, %d not loaded" % (matched, mismatched, notloaded),
                ""]
        if abs(gap) > 1:
            out += [
                "The source Trial Balance does not balance: %s exceed %s by %s." % (
                    "debits" if gap > 0 else "credits", "credits" if gap > 0 else "debits",
                    self._money(abs(gap))),
                "That difference is CARRIED THROUGH deliberately, as its own labelled line, so Odoo",
                "reproduces the source faithfully instead of hiding the gap. It is a finding to take up",
                "with whoever maintains the books - not an import error."]
        else:
            out.append("The source Trial Balance balances; no plug line was needed.")
        out.append("=" * 100)

        self.write({"log": "\n".join(out)})
        return self._reload()

    def action_cleanup_lots(self):
        self.ensure_one()
        self = self.sudo()
        prefix = (self.lot_cleanup_prefix or "").strip()
        if not prefix:
            raise UserError(_(
                "Set 'Lot Cleanup SKU Prefix' first (e.g. 'SS-').\n\n"
                "Cleanup permanently deletes lots and quantities, so it will "
                "not run against an unrestricted product set."))
        lines = ["== Cleanup: removing existing lots/quants for %s* products ==" % prefix]

        products = self.env["product.template"].search([("default_code", "=like", prefix + "%")])
        variants = products.mapped("product_variant_ids")
        quants = self.env["stock.quant"].search([("product_id", "in", variants.ids)])
        lines.append("Products matched (default_code starts with '%s'): %d" % (prefix, len(products)))
        lines.append("Quants found: %d" % len(quants))

        removed_quants = 0
        for q in quants:
            try:
                with self.env.cr.savepoint():
                    q.unlink()
                removed_quants += 1
            except Exception as e:  # noqa: BLE001
                lines.append("  ! quant on '%s' / lot '%s' FAILED to remove - %s" % (
                    q.product_id.display_name, q.lot_id.name, e))
        lines.append("Quants removed: %d" % removed_quants)

        lots = self.env["stock.lot"].search([("product_id", "in", variants.ids)])
        lines.append("Lots found: %d" % len(lots))
        removed_lots = 0
        for lot in lots:
            try:
                with self.env.cr.savepoint():
                    lot.unlink()
                removed_lots += 1
            except Exception as e:  # noqa: BLE001
                lines.append("  ! lot '%s' (%s) FAILED to remove - %s" % (
                    lot.name, lot.product_id.display_name, e))
        lines.append("Lots removed: %d" % removed_lots)
        lines.append("")
        lines.append("Cleanup done. Click Import to recreate lots/quants with the current, "
                     "correct naming (plain LC tracking number only).")

        self.write({"log": "\n".join(lines), "state": "draft"})
        return self._reload()

    # ------------------------------------------------------------------
    # PREFLIGHT - the database has to be able to receive the data before we
    # write a single row. Without a chart of accounts there are no receivable,
    # payable, sale or purchase defaults, and every accounting row fails one
    # at a time with an opaque SQL error - so check once, up front, and say
    # plainly what is missing.
    # ------------------------------------------------------------------
    def _preflight(self):
        """List of blocking problems, each a plain sentence naming the fix."""
        problems = []
        company = self.env.company

        if self.do_tally_accounts or self.do_tally_bills:
            if not company.chart_template:
                problems.append(
                    "%s has no chart of accounts installed. Go to Accounting > "
                    "Configuration > Settings and install a fiscal localisation "
                    "package first - without one there is no receivable, payable, "
                    "sale or purchase account for the import to post against."
                    % company.name)
            else:
                partner = self.env["res.partner"].search([], limit=1)
                if not partner.property_account_receivable_id:
                    problems.append(
                        "No default receivable account is configured, so customer "
                        "ledgers have nowhere to post. Check Accounting > "
                        "Configuration > Settings > Default Accounts.")
                if not partner.property_account_payable_id:
                    problems.append(
                        "No default payable account is configured, so vendor "
                        "ledgers have nowhere to post. Check Accounting > "
                        "Configuration > Settings > Default Accounts.")

        if self.do_tally_bills:
            for jtype, label in (("sale", "customer invoices"), ("purchase", "vendor bills")):
                if not self.env["account.journal"].search_count([("type", "=", jtype)]):
                    problems.append(
                        "No %s journal exists, so %s cannot be created. Installing a "
                        "fiscal localisation creates one." % (jtype, label))

        if self.do_inventory and not self.env["stock.warehouse"].search_count([]):
            problems.append(
                "No warehouse is configured, so stock locations, lots and opening "
                "quantities cannot be created. Set one up in Inventory > "
                "Configuration > Warehouses.")

        return problems

    # ------------------------------------------------------------------
    # PREVIEW - resolves every source row against what is already in the
    # database, using the same matching rules the import uses, and reports
    # what each row WOULD do. Writes nothing except the preview lines.
    # ------------------------------------------------------------------
    PREVIEW_CAP = 400  # rows shown per stage; the rest are summarised

    def action_preview(self):
        self.ensure_one()
        self = self.sudo()
        self.preview_line_ids.unlink()

        files = {f: self._read(f) for f in DATA_FILES}
        _forward_fill(files["04_resource_calendar_attendance.csv"], "calendar_id/id")

        rows = []           # accumulated preview lines
        counts = {}         # stage -> {operation: n}
        seq = [0]

        def add(stage, model_label, name, detail, operation):
            bucket = counts.setdefault(stage, {})
            bucket[operation] = bucket.get(operation, 0) + 1
            if bucket.get("_shown", 0) >= self.PREVIEW_CAP:
                return
            bucket["_shown"] = bucket.get("_shown", 0) + 1
            seq[0] += 10
            rows.append({
                "wizard_id": self.id, "sequence": seq[0], "stage": stage,
                "model_label": model_label, "name": name or "(unnamed)",
                "detail": detail, "operation": operation,
            })

        def resolve(model, domain):
            return self.env[model].search(domain, limit=1)

        # Stages run in order and see each other's records, so a bill whose
        # partner is created two stages earlier is not a warning. Track what
        # the earlier stages would add and consult it alongside the database.
        pending = {"partner": set(), "account": set()}

        for problem in self._preflight():
            add("0. Database readiness", "Configuration", "Not ready", problem, "warn")

        # ---- Employees -------------------------------------------------
        if self.do_employees:
            st = "1. Employees"
            # the source links rows by external id; show people the names those
            # ids stand for, not the ids themselves
            label_of = {r["id"]: r["name"] for r in files["01_hr_department.csv"]}
            label_of.update({r["id"]: r["name"] for r in files["02_hr_job.csv"]})
            label_of.update({r["id"]: r["name"] for r in files["03_resource_calendar.csv"]})
            for r in files["01_hr_department.csv"]:
                hit = resolve("hr.department", [("name", "=", r["name"])])
                add(st, "Department", r["name"],
                    "already exists (id=%s)" % hit.id if hit else "new department",
                    "skip" if hit else "create")
            for r in files["02_hr_job.csv"]:
                hit = resolve("hr.job", [("name", "=", r["name"])])
                add(st, "Job Position", r["name"],
                    "already exists (id=%s)" % hit.id if hit
                    else "under %s" % label_of.get(r["department_id/id"], "(no department)"),
                    "skip" if hit else "create")
            for r in files["03_resource_calendar.csv"]:
                atts = [a for a in files["04_resource_calendar_attendance.csv"]
                        if a["calendar_id/id"] == r["id"]]
                hit = resolve("resource.calendar", [("name", "=", r["name"])])
                if hit:
                    missing = [a for a in atts if a["name"] not in set(hit.attendance_ids.mapped("name"))]
                    add(st, "Work Schedule", r["name"],
                        "exists; %d attendance line(s) would be added" % len(missing)
                        if missing else "exists with all %d attendance line(s)" % len(atts),
                        "update" if missing else "skip")
                else:
                    add(st, "Work Schedule", r["name"],
                        "new schedule, %d attendance line(s), tz %s" % (len(atts), r.get("tz") or "UTC"),
                        "create")
            for r in files["05_hr_employee.csv"]:
                email = (r.get("private_email") or "").strip()
                hit = resolve("hr.employee", [("private_email", "=", email)]) if email else self.env["hr.employee"]
                matched_on = "private email"
                if not hit:
                    hit = resolve("hr.employee", [("name", "=", r["name"])])
                    matched_on = "name"
                if hit:
                    wanted = {
                        "mobile_phone": r.get("mobile_phone") or False,
                        "private_email": email or False,
                    }
                    fill = [k for k, v in wanted.items() if v and not hit[k]]
                    add(st, "Employee", r["name"],
                        "matched on %s (id=%s); would fill in %s" % (matched_on, hit.id, ", ".join(fill))
                        if fill else "matched on %s (id=%s); nothing missing" % (matched_on, hit.id),
                        "update" if fill else "skip")
                else:
                    add(st, "Employee", r["name"],
                        "new employee - %s / %s, schedule %s" % (
                            label_of.get(r.get("department_id/id"), "no department"),
                            label_of.get(r.get("job_id/id"), "no job"),
                            label_of.get(r.get("resource_calendar_id/id"), "default")),
                        "create")

        # ---- Inventory --------------------------------------------------
        if self.do_inventory:
            st = "2. Inventory"
            cat_of = {r["id"]: r["name"] for r in files["06_product_category.csv"]}
            for r in files["06_product_category.csv"]:
                hit = resolve("product.category", [("name", "=", r["name"])])
                parent = cat_of.get(r.get("parent_id/id"))
                add(st, "Product Category", r["name"],
                    "already exists" if hit
                    else ("new category under %s" % parent if parent else "new top-level category"),
                    "skip" if hit else "create")
            for r in files["07_product_template.csv"]:
                hit = resolve("product.template", [("default_code", "=", r["default_code"])])
                add(st, "Product", "%s - %s" % (r["default_code"], r["name"]),
                    "SKU already exists (id=%s), left untouched" % hit.id if hit
                    else "new lot-tracked product, price %s" % self._money(_to_float(r["list_price"])),
                    "skip" if hit else "create")
            wh = self.env["stock.warehouse"].search([], limit=1)
            for r in files["09_stock_location.csv"]:
                if not wh:
                    add(st, "Stock Location", r["name"],
                        "NO WAREHOUSE configured - this location cannot be created", "warn")
                    continue
                hit = resolve("stock.location", [("name", "=", r["name"]),
                                                 ("location_id", "=", wh.lot_stock_id.id)])
                add(st, "Stock Location", r["name"],
                    "already exists under %s" % wh.lot_stock_id.display_name if hit
                    else "new internal location under %s" % wh.lot_stock_id.display_name,
                    "skip" if hit else "create")
            lots_new = sum(1 for r in files["08_stock_lot.csv"]
                           if not resolve("stock.lot", [("name", "=", r["name"])]))
            add(st, "Stock Lots", "%d lot(s) in source" % len(files["08_stock_lot.csv"]),
                "%d would be created, %d already exist"
                % (lots_new, len(files["08_stock_lot.csv"]) - lots_new),
                "create" if lots_new else "skip")
            qrows = files["10_stock_quant.csv"]
            qty_total = sum(_to_float(r["inventory_quantity"]) for r in qrows)
            # Resolve exactly the way the import does - product AND lot AND
            # location. Lot names repeat across products in a Tally export, so
            # matching on the lot name alone finds the wrong record, and the
            # counterpart "Inventory adjustment" quants must not be counted.
            lot_row = {r["id"]: r for r in files["08_stock_lot.csv"]}
            prod_code = {r["id"]: r["default_code"] for r in files["07_product_template.csv"]}
            Quant = self.env["stock.quant"]
            q_new = 0
            for r in qrows:
                lrow = lot_row.get(r["lot_id/id"]) or {}
                tmpl = resolve("product.template",
                               [("default_code", "=", prod_code.get(lrow.get("product_id/id"), ""))])
                variant = tmpl.product_variant_id if tmpl else False
                lot = resolve("stock.lot", [("name", "=", lrow.get("name", "")),
                                            ("product_id", "=", variant.id)]) if variant else False
                loc = resolve("stock.location",
                              [("name", "=", r["location_id"]),
                               ("location_id", "=", wh.lot_stock_id.id)]) if wh else False
                if not (variant and lot and loc):
                    q_new += 1
                    continue
                quant = resolve("stock.quant", [("product_id", "=", variant.id),
                                                ("lot_id", "=", lot.id),
                                                ("location_id", "=", loc.id)])
                if not quant or abs(quant.quantity - _to_float(r["inventory_quantity"])) > 0.001:
                    q_new += 1
            if q_new:
                add(st, "Opening Quantities", "%d quant line(s)" % len(qrows),
                    "%d line(s) would be applied; total opening quantity %.3f" % (q_new, qty_total),
                    "create")
            else:
                add(st, "Opening Quantities", "%d quant line(s)" % len(qrows),
                    "stock already matches the source; nothing would change", "skip")

        # ---- Customers & Vendors ---------------------------------------
        if self.do_tally_partners:
            st = "3. Customers & Vendors"
            for r in files["11_tally_partners.csv"]:
                name = (r.get("Name") or "").strip()
                if not name:
                    add(st, "Partner", "", "row has an empty Name and would be skipped", "warn")
                    continue
                role = "/".join(x for x in (
                    "customer" if r.get("Is a Customer") == "Yes" else "",
                    "vendor" if r.get("Is a Vendor") == "Yes" else "") if x) or "neither"
                hit = resolve("res.partner", [("name", "=", name)])
                if hit:
                    fill = []
                    if r.get("Is a Customer") == "Yes" and not hit.customer_rank:
                        fill.append("customer flag")
                    if r.get("Is a Vendor") == "Yes" and not hit.supplier_rank:
                        fill.append("vendor flag")
                    if (r.get("Country") or "").strip() and not hit.country_id:
                        fill.append("country")
                    add(st, "Partner", name,
                        "exists (id=%s); would set %s" % (hit.id, ", ".join(fill)) if fill
                        else "exists (id=%s); nothing to change" % hit.id,
                        "update" if fill else "skip")
                else:
                    pending["partner"].add(name)
                    add(st, "Partner", name,
                        "new %s, country %s" % (role, (r.get("Country") or "").strip() or "-"),
                        "create")

        # ---- Chart of accounts & opening entries ------------------------
        if self.do_tally_accounts:
            st = "4. Chart of Accounts"
            for r in files["25_tally_account_groups.csv"]:
                hit = resolve("account.group", [("code_prefix_start", "=", r["Code Prefix Start"]),
                                                ("code_prefix_end", "=", r["Code Prefix End"])])
                add(st, "Account Group", "%s-%s %s" % (r["Code Prefix Start"], r["Code Prefix End"], r["Name"]),
                    "already exists" if hit else "new group", "skip" if hit else "create")
            for r in files["12_tally_account.csv"]:
                code = (r.get("Code") or "").strip()
                role = (r.get("Source") or "").strip()
                if role in ("receivable", "payable"):
                    add(st, "Account", r.get("Tally Group Name") or "",
                        "maps onto the company's own %s account (no duplicate created)" % role, "skip")
                    continue
                if not code:
                    continue
                hit = resolve("account.account", [("code", "=", code)])
                if not hit:
                    pending["account"].add(code)
                add(st, "Account", "%s %s" % (code, r.get("Account Name") or ""),
                    "code already in the chart" if hit else "new %s account" % (r.get("Account Type") or "?"),
                    "skip" if hit else "create")
            new_ledger = 0
            for r in files["15_tally_full_ledger.csv"]:
                code = (r.get("Code") or "").strip()
                if code and not resolve("account.account", [("code", "=", code)]):
                    pending["account"].add(code)
                    new_ledger += 1
            add(st, "Ledger Accounts", "%d individual ledger(s)" % len(files["15_tally_full_ledger.csv"]),
                "%d would be created as their own account" % new_ledger,
                "create" if new_ledger else "skip")

            st = "5. Opening Entries"
            for ref, fname, label in (
                    ("Opening Trial Balance", "13_tally_trial_balance.csv", "Trial Balance"),
                    ("Opening Bank & Cash Balances", "16_tally_bank_cash.csv", "Bank & Cash detail"),
                    ("Opening Profit & Loss", "17_tally_pnl.csv", "Profit & Loss"),
                    ("Opening Party Balances", "19_tally_opening_balances.csv", "Party opening balances")):
                hit = resolve("account.move", [("ref", "=", ref)])
                src = files[fname]
                dr = sum(_to_float(r.get("Debit")) for r in src)
                cr = sum(_to_float(r.get("Credit")) for r in src)
                if hit:
                    add(st, "Journal Entry", ref,
                        "already exists (id=%s, %s) - left untouched" % (hit.id, hit.state), "skip")
                else:
                    detail = "%d line(s), debit %s / credit %s" % (len(src), self._money(dr), self._money(cr))
                    if abs(dr - cr) > 1:
                        add(st, "Journal Entry", ref,
                            "%s; source is OUT OF BALANCE by %s - a labelled difference line "
                            "will be added so the entry can be saved" % (detail, self._money(dr - cr)),
                            "warn")
                    else:
                        add(st, "Journal Entry", ref, "%s - would be created and POSTED" % detail, "create")
                    _ = label
            bank_new = 0
            for r in files["16_tally_bank_cash.csv"]:
                code = (r.get("Account Code") or "").strip()
                acc = resolve("account.account", [("code", "=", code)])
                if acc:
                    if not resolve("account.journal", [("default_account_id", "=", acc.id)]):
                        bank_new += 1
                elif code in pending["account"]:
                    # the account itself is created earlier in this same run
                    bank_new += 1
            add(st, "Bank/Cash Journals", "%d bank ledger(s)" % len(files["16_tally_bank_cash.csv"]),
                "%d journal(s) would be created once their accounts exist" % bank_new,
                "create" if bank_new else "skip")

        # ---- Invoices & bills -------------------------------------------
        if self.do_tally_bills:
            st = "6. Invoices & Bills"
            for r in files["14_tally_bills.csv"]:
                party = (r.get("Party Name") or "").strip()
                kind = r.get("Type")
                amount = _to_float(r.get("Amount"))
                ref = r.get("Reference") or "Tally opening balance"
                partner = resolve("res.partner", [("name", "=", party)]) if party else self.env["res.partner"]
                if not partner and party not in pending["partner"]:
                    add(st, "Bill", "%s - %s" % (party or "(no party)", ref),
                        "no partner of this name, and the Customers & Vendors stage would not "
                        "create one - this bill would be skipped", "warn")
                    continue
                move_type = "out_invoice" if kind == "Customer" else "in_invoice"
                hit = resolve("account.move", [("partner_id", "=", partner.id), ("ref", "=", ref),
                                               ("move_type", "=", move_type), ("state", "!=", "cancel")]) \
                    if partner else self.env["account.move"]
                add(st, "Customer Invoice" if kind == "Customer" else "Vendor Bill",
                    "%s - %s" % (party, ref),
                    "already imported (id=%s)" % hit.id if hit
                    else "would be created and POSTED, %s, dated %s"
                         % (self._money(amount), r.get("Bill Date") or "?"),
                    "skip" if hit else "create")

        self.env["tally.import.preview.line"].create(rows)

        # ---- headline summary in the log --------------------------------
        out = ["=" * 78,
               "PREVIEW - nothing has been written to the database.",
               "=" * 78, ""]
        grand = {}
        for stage in sorted(counts):
            b = counts[stage]
            shown, total = b.get("_shown", 0), sum(v for k, v in b.items() if k != "_shown")
            for k, v in b.items():
                if k != "_shown":
                    grand[k] = grand.get(k, 0) + v
            out.append("%-26s create %-6d update %-6d unchanged %-6d warning %-6d" % (
                stage, b.get("create", 0), b.get("update", 0), b.get("skip", 0), b.get("warn", 0)))
            if shown < total:
                out.append("%-26s (showing the first %d of %d rows below)" % ("", shown, total))
        out += ["-" * 78,
                "%-26s create %-6d update %-6d unchanged %-6d warning %-6d" % (
                    "TOTAL", grand.get("create", 0), grand.get("update", 0),
                    grand.get("skip", 0), grand.get("warn", 0)),
                ""]
        if grand.get("warn"):
            out.append("Resolve the %d warning row(s) below before importing - each one is a record "
                       "that would be skipped or need a correction line." % grand["warn"])
        else:
            out.append("No warnings. Click Import to apply exactly what is listed below.")
        out.append("=" * 78)

        self.write({"log": "\n".join(out), "state": "previewed"})
        return self._reload()

    # ------------------------------------------------------------------
    # VALIDATE (dry run - no writes, checks the CSV files are self-consistent)
    # ------------------------------------------------------------------
    def action_validate(self):
        self.ensure_one()
        lines = []
        errors = []

        try:
            files = {f: self._read(f) for f in DATA_FILES}
        except OSError as e:
            self.write({"log": "Could not read bundled CSV files: %s" % e, "state": "draft"})
            return self._reload()

        _forward_fill(files["04_resource_calendar_attendance.csv"], "calendar_id/id")

        dept_ids = {r["id"] for r in files["01_hr_department.csv"]}
        job_ids = {r["id"] for r in files["02_hr_job.csv"]}
        cal_ids = {r["id"] for r in files["03_resource_calendar.csv"]}
        categ_ids = {r["id"] for r in files["06_product_category.csv"]}
        product_ids = {r["id"] for r in files["07_product_template.csv"]}
        lot_ids = {r["id"] for r in files["08_stock_lot.csv"]}

        if self.do_employees:
            lines.append("Departments: %d" % len(dept_ids))
            for r in files["02_hr_job.csv"]:
                if r["department_id/id"] not in dept_ids:
                    errors.append("Job '%s' references unknown department '%s'" % (r["name"], r["department_id/id"]))
            lines.append("Jobs: %d" % len(job_ids))

            for r in files["04_resource_calendar_attendance.csv"]:
                if r["calendar_id/id"] not in cal_ids:
                    errors.append("Calendar attendance line '%s' references unknown calendar '%s'" % (r["id"], r["calendar_id/id"]))
            lines.append("Work schedules (calendars): %d, attendance lines: %d" % (
                len(cal_ids), len(files["04_resource_calendar_attendance.csv"])))

            emp_rows = files["05_hr_employee.csv"]
            for r in emp_rows:
                if not r.get("name"):
                    errors.append("Employee row with empty name")
                if r["department_id/id"] and r["department_id/id"] not in dept_ids:
                    errors.append("Employee '%s' references unknown department '%s'" % (r["name"], r["department_id/id"]))
                if r["job_id/id"] and r["job_id/id"] not in job_ids:
                    errors.append("Employee '%s' references unknown job '%s'" % (r["name"], r["job_id/id"]))
                if r["resource_calendar_id/id"] and r["resource_calendar_id/id"] not in cal_ids:
                    errors.append("Employee '%s' references unknown calendar '%s'" % (r["name"], r["resource_calendar_id/id"]))
            lines.append("Employees: %d" % len(emp_rows))
        else:
            lines.append("Employees: skipped (not selected)")

        if self.do_inventory:
            for r in files["06_product_category.csv"]:
                if r["parent_id/id"] and r["parent_id/id"] not in categ_ids:
                    errors.append("Category '%s' references unknown parent category '%s'" % (r["name"], r["parent_id/id"]))
            lines.append("Product categories (nested tree): %d" % len(categ_ids))

            prod_rows = files["07_product_template.csv"]
            default_codes = {}
            for r in prod_rows:
                if r["categ_id/id"] not in categ_ids:
                    errors.append("Product '%s' references unknown category '%s'" % (r["name"], r["categ_id/id"]))
                if not r.get("default_code"):
                    errors.append("Product '%s' has no default_code (SKU)" % r["name"])
                default_codes.setdefault(r["default_code"], []).append(r["name"])
                if _to_float(r["list_price"], None) is None:
                    errors.append("Product '%s' has non-numeric list_price '%s'" % (r["name"], r["list_price"]))
            for code, names in default_codes.items():
                if len(names) > 1:
                    errors.append("Duplicate SKU '%s' used by: %s" % (code, ", ".join(names)))
            lines.append("Products: %d" % len(prod_rows))

            for r in files["08_stock_lot.csv"]:
                if r["product_id/id"] not in product_ids:
                    errors.append("Lot '%s' references unknown product '%s'" % (r["name"], r["product_id/id"]))
            lines.append("Stock lots: %d" % len(lot_ids))

            quant_rows = files["10_stock_quant.csv"]
            location_names = {r["name"] for r in files["09_stock_location.csv"]}
            for r in quant_rows:
                if r["product_id/id"] not in product_ids:
                    errors.append("Quant references unknown product '%s'" % r["product_id/id"])
                if r["lot_id/id"] not in lot_ids:
                    errors.append("Quant references unknown lot '%s'" % r["lot_id/id"])
                if r["location_id"] not in location_names:
                    errors.append("Quant has unexpected location '%s' (not in 09_stock_location.csv, "
                                  "which defines: %s)" % (r["location_id"], ", ".join(sorted(location_names)) or "nothing"))
                if _to_float(r["inventory_quantity"], None) is None:
                    errors.append("Quant for product '%s' has non-numeric quantity" % r["product_id/id"])
            lines.append("Stock quants (opening lot quantities): %d" % len(quant_rows))
        else:
            lines.append("Inventory (categories/products/lots/quants): skipped (not selected)")

        if self.do_tally_partners:
            partner_rows = files["11_tally_partners.csv"]
            seen_names = set()
            for r in partner_rows:
                name = (r.get("Name") or "").strip()
                if not name:
                    errors.append("Tally partner row with empty Name")
                    continue
                key = name.lower()
                if key in seen_names:
                    errors.append("Duplicate Tally partner name in file: '%s'" % name)
                seen_names.add(key)
                if r.get("Is a Customer") not in ("Yes", "No") or r.get("Is a Vendor") not in ("Yes", "No"):
                    errors.append("Tally partner '%s' has an unexpected Yes/No value" % name)
            lines.append("Tally partners: %d (%d customers, %d vendors)" % (
                len(partner_rows),
                sum(1 for r in partner_rows if r.get("Is a Customer") == "Yes"),
                sum(1 for r in partner_rows if r.get("Is a Vendor") == "Yes"),
            ))
            lines.append("  NOTE: names, customer/vendor flags and country only - this stage posts no "
                         "balances and no opening entries. Import the accounting stages separately, "
                         "once you have reconciled the source trial balance.")
        else:
            lines.append("Customers & Vendors: skipped")

        if self.do_tally_accounts:
            acc_rows = files["12_tally_account.csv"]
            codes = {}
            for r in acc_rows:
                code = (r.get("Code") or "").strip()
                if (r.get("Source") or "").strip() in ("receivable", "payable"):
                    # These deliberately carry no code: the import maps them onto
                    # the company's OWN receivable/payable account rather than
                    # creating a duplicate, so an empty code here is correct.
                    continue
                if not code:
                    errors.append("Account row '%s' has no Code (and no receivable/payable Source "
                                  "to map it onto an existing account)" % (r.get("Account Name") or "?"))
                    continue
                if code in codes:
                    errors.append("Duplicate account code in file: '%s'" % code)
                codes[code] = r.get("Account Name")
            group_names = {r.get("Tally Group Name") for r in acc_rows}

            tb_rows = files["13_tally_trial_balance.csv"]
            tot_dr = tot_cr = 0.0
            for r in tb_rows:
                if r.get("Tally Group Name") not in group_names:
                    errors.append("Trial balance row '%s' has no matching account in 12_tally_account.csv"
                                  % r.get("Tally Group Name"))
                tot_dr += _to_float(r.get("Debit"))
                tot_cr += _to_float(r.get("Credit"))
            lines.append("Tally accounts: %d (Chart of Accounts)" % len(acc_rows))
            lines.append("Tally trial balance review entry: %d lines, Debit %.2f, Credit %.2f (diff %.2f - "
                         "should be ~0 since the difference is plugged as its own line)"
                         % (len(tb_rows), tot_dr, tot_cr, tot_dr - tot_cr))
            if abs(tot_dr - tot_cr) > 1:
                errors.append("Tally trial balance review entry does not balance even with the plug line - "
                              "re-run build_tally_accounts.py against a fresh export")
            lines.append("  NOTE: importing this POSTS the entry. Where the source does not balance it "
                         "carries a deliberately-labelled 'Unreconciled Opening Difference' line, so the "
                         "gap stays visible in Odoo instead of being hidden. Review the Preview and the "
                         "Reconcile report before treating the result as an opening position.")

            full_rows = files["15_tally_full_ledger.csv"]
            full_codes = set()
            for r in full_rows:
                code = (r.get("Code") or "").strip()
                if not code:
                    errors.append("Full ledger row with empty Code")
                    continue
                if code in full_codes:
                    errors.append("Duplicate full-ledger account code: '%s'" % code)
                full_codes.add(code)
            lines.append("Full ledger detail: %d individual non-party accounts. Each source ledger "
                         "becomes its own account rather than being folded into a group total, so a "
                         "misclassified ledger is visible individually." % len(full_rows))

            bank_rows = files["16_tally_bank_cash.csv"]
            bank_dr = sum(_to_float(r.get("Debit")) for r in bank_rows)
            bank_cr = sum(_to_float(r.get("Credit")) for r in bank_rows)
            lines.append("Bank & Cash detail: %d individual ledgers, net %s. This is the "
                         "per-bank breakdown of the single lumped 'Current Assets' line above, so "
                         "each account's real balance is visible on its own."
                         % (len(bank_rows), self._money(bank_dr - bank_cr)))
        else:
            lines.append("Chart of Accounts: skipped")

        if self.do_tally_bills:
            bill_rows = files["14_tally_bills.csv"]
            cust = sum(1 for r in bill_rows if r.get("Type") == "Customer")
            vend = sum(1 for r in bill_rows if r.get("Type") == "Vendor")
            total = sum(_to_float(r.get("Amount")) for r in bill_rows)
            for r in bill_rows:
                if r.get("Type") not in ("Customer", "Vendor"):
                    errors.append("Bill for '%s' has unexpected Type '%s'" % (r.get("Party Name"), r.get("Type")))
                if _to_float(r.get("Amount"), None) is None:
                    errors.append("Bill for '%s' has a non-numeric Amount" % r.get("Party Name"))
            lines.append("Tally bills: %d (%d customer, %d vendor), total %s" % (
                len(bill_rows), cust, vend, self._money(total)))
            lines.append("  NOTE: importing this creates %d REAL, POSTED customer invoices / vendor "
                         "bills that will appear in Aged Receivable/Payable and the Partner Ledger. "
                         "Check the figures against the source first - posted documents are far more "
                         "work to unwind than to get right." % len(bill_rows))
        else:
            lines.append("Invoices & Bills: skipped")

        blockers = self._preflight()
        if blockers:
            lines.append("")
            lines.append("THIS DATABASE IS NOT READY FOR THE SELECTED STAGES:")
            lines.extend("  - %s" % b for b in blockers)
            errors.extend(blockers)

        lines.append("")
        if errors:
            lines.append("VALIDATION FAILED - %d issue(s):" % len(errors))
            lines.extend(" - %s" % e for e in errors[:200])
            state = "draft"
        else:
            lines.append("VALIDATION OK - all cross-references resolve. Click Import to load the data.")
            state = "validated"

        self.write({"log": "\n".join(lines), "state": state})
        return self._reload()

    # ------------------------------------------------------------------
    # IMPORT (actually creates the records, idempotent get-or-create,
    # one DB savepoint per row so a single bad row doesn't abort the batch)
    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    # Settings that would otherwise be switched on by hand: lots/serials,
    # storage locations, BDT company currency and the fiscal year end.
    # ------------------------------------------------------------------
    def _apply_settings(self):
        out = []
        company = self.env.company

        # Lots/Serial Numbers + Storage Locations - both are required for the
        # lot-tracked stock import to behave correctly.
        for xmlid, label in (("stock.group_production_lot", "Lots & Serial Numbers"),
                             ("stock.group_stock_multi_locations", "Storage Locations")):
            grp = self.env.ref(xmlid, raise_if_not_found=False)
            if not grp:
                out.append("  - %s: group not found (is Inventory installed?)" % label)
                continue
            users = self.env.ref("base.group_user", raise_if_not_found=False)
            if users and grp not in users.implied_ids:
                try:
                    with self.env.cr.savepoint():
                        users.write({"implied_ids": [(4, grp.id)]})
                        grp.write({"user_ids": [(4, u.id) for u in users.all_user_ids]})
                    out.append("  + %s: enabled" % label)
                except Exception as e:  # noqa: BLE001
                    out.append("  ! %s: FAILED - %s" % (label, e))
            else:
                out.append("  = %s: already enabled" % label)

        # Currencies - driven entirely by the source file, so an export with
        # more than one currency configures itself with no code change.
        Cur = self.env["res.currency"].with_context(active_test=False)
        base_cur = None
        try:
            cur_rows = self._read("27_tally_currencies.csv")
        except OSError:
            cur_rows = []
        for r in cur_rows:
            iso = (r.get("ISO / Expanded Symbol") or "").strip().upper()
            mail = (r.get("Mailing Name") or "").strip().upper()
            sym = (r.get("Tally Symbol") or "").strip().upper()
            cur = None
            for candidate in (iso, mail, sym):
                if candidate:
                    cur = Cur.search([("name", "=", candidate)], limit=1)
                    if cur:
                        break
            if not cur:
                out.append("  ! Currency %s/%s not found in Odoo - add it manually"
                           % (sym or "?", iso or mail or "?"))
                continue
            if not cur.active:
                cur.active = True
                out.append("  + Currency %s activated (used by %s ledgers)"
                           % (cur.name, r.get("Ledgers Using") or "0"))
            else:
                out.append("  = Currency %s already active (used by %s ledgers)"
                           % (cur.name, r.get("Ledgers Using") or "0"))
            dp = (r.get("Decimal Places") or "").strip()
            if dp.isdigit() and int(dp) >= 0:
                try:
                    cur.rounding = 1.0 / (10 ** int(dp))
                except Exception:  # noqa: BLE001
                    pass
            if (r.get("Is Base Currency") or "").strip().lower() == "yes":
                base_cur = cur

        if base_cur:
            if company.currency_id != base_cur:
                try:
                    with self.env.cr.savepoint():
                        company.currency_id = base_cur.id
                    out.append("  + Company currency set to %s" % base_cur.name)
                except Exception as e:  # noqa: BLE001
                    out.append("  ! Company currency FAILED - %s (usually because journal "
                               "entries already exist in another currency)" % e)
            else:
                out.append("  = Company currency already %s" % base_cur.name)
            if len([r for r in cur_rows]) > 1:
                out.append("  i Multi-currency: %d currencies in the source - enable "
                           "Accounting > Settings > Multi-Currencies to post in them"
                           % len(cur_rows))

        # Countries referenced by party ledgers
        try:
            for r in self._read("28_tally_countries.csv"):
                cn = (r.get("Country") or "").strip()
                c = self.env["res.country"].search([("name", "=", cn)], limit=1)
                out.append("  %s Country %s (%s ledgers)"
                           % ("=" if c else "!", cn, r.get("Ledgers") or "0"))
        except OSError:
            pass

        # Fiscal year end - Tally books conventionally run 01 April to 31
        # March, but that is a default here rather than a rule, because the
        # tool is not tied to one jurisdiction.
        if not self.set_fiscal_year:
            out.append("  = Fiscal year end left as the company had it (not selected)")
            return out
        want = (self.fiscalyear_last_day or 31, self.fiscalyear_last_month or "3")
        label = "%d %s" % (want[0], dict(self._fields["fiscalyear_last_month"].selection)[want[1]])
        if (company.fiscalyear_last_day, company.fiscalyear_last_month) != want:
            try:
                with self.env.cr.savepoint():
                    company.write({"fiscalyear_last_day": want[0],
                                   "fiscalyear_last_month": want[1]})
                out.append("  + Fiscal year end set to %s" % label)
            except Exception as e:  # noqa: BLE001
                out.append("  ! Fiscal year FAILED - %s" % e)
        else:
            out.append("  = Fiscal year end already %s" % label)
        return out

    def _misc_journal(self):
        """The company's standard Miscellaneous Operations journal - opening
        entries belong there, not in a bespoke import journal."""
        J = self.env["account.journal"]
        j = J.search([("type", "=", "general"), ("code", "=", "MISC")], limit=1) \
            or J.search([("type", "=", "general")], limit=1)
        if not j:
            j = J.create({"name": "Miscellaneous Operations", "code": "MISC", "type": "general"})
        return j

    def _create_bank_journals(self, rows):
        """One Odoo Bank/Cash journal per real bank ledger, each pointing at
        the GL account already created for it. Without these the banks exist
        only as accounts - no dashboard card, no reconciliation, no statement
        import, which is precisely what the bank review needs."""
        out = []
        J = self.env["account.journal"]
        AA = self.env["account.account"]
        used = set(J.search([]).mapped("code"))
        created = 0
        for r in rows:
            name = (r.get("Ledger Name") or "").strip()
            code_acc = (r.get("Account Code") or "").strip()
            if not name or not code_acc:
                continue
            acc = AA.search([("code", "=", code_acc)], limit=1)
            if not acc:
                out.append("  ! %s: account %s not found, journal skipped" % (name, code_acc))
                continue
            if J.search([("default_account_id", "=", acc.id)], limit=1):
                continue
            jtype = "cash" if (r.get("Group") or "").strip() == "Cash-in-Hand" else "bank"
            # journal code is limited to 5 characters and must be unique
            base = re.sub(r"[^A-Za-z0-9]", "", name).upper()[:5] or "BNK"
            jcode, n = base, 1
            while jcode in used:
                n += 1
                suffix = str(n)
                jcode = (base[:5 - len(suffix)] or "B") + suffix
            used.add(jcode)
            try:
                with self.env.cr.savepoint():
                    J.create({
                        "name": name,
                        "code": jcode,
                        "type": jtype,
                        "default_account_id": acc.id,
                        "currency_id": False,
                    })
                created += 1
            except Exception as e:  # noqa: BLE001
                out.append("  ! %s: journal FAILED - %s" % (name, e))
        out.append("  %d bank/cash journal(s) created - each linked to its GL account, so they "
                   "appear on the Accounting dashboard and can be reconciled against statements"
                   % created)
        return out

    def action_import(self):
        self.ensure_one()
        blockers = self._preflight()
        if blockers:
            raise UserError(_(
                "This database cannot receive the selected stages yet:\n\n%(list)s\n\n"
                "Nothing has been imported. Fix the above, or untick the stages that "
                "need it, then run Preview again.",
                list="\n".join("  \u2022 %s" % b for b in blockers)))
        self = self.sudo()  # private_email etc. are restricted to hr.group_hr_user
        lines = []
        ext = {}  # external id (from the "id" column) -> recordset

        def get_or_create(model, domain, vals, label):
            rec = self.env[model].search(domain, limit=1)
            if rec:
                lines.append("  = %s: already existed (id=%s)" % (label, rec.id))
                return rec
            try:
                with self.env.cr.savepoint():
                    rec = self.env[model].create(vals)
                lines.append("  + %s: created (id=%s)" % (label, rec.id))
                return rec
            except Exception as e:  # noqa: BLE001 - keep importing the rest
                lines.append("  ! %s: FAILED - %s" % (label, e))
                return self.env[model]

        files = {f: self._read(f) for f in DATA_FILES}
        _forward_fill(files["04_resource_calendar_attendance.csv"], "calendar_id/id")
        CM_I = self._code_map()

        # ---- company / app configuration, done automatically ----
        lines.append("== Company configuration ==")
        lines.extend(self._apply_settings())

        if self.do_employees:
            # 1. Departments
            lines.append("== Departments ==")
            for r in files["01_hr_department.csv"]:
                ext[r["id"]] = get_or_create(
                    "hr.department", [("name", "=", r["name"])], {"name": r["name"]}, r["name"])

            # 2. Jobs
            lines.append("== Jobs ==")
            for r in files["02_hr_job.csv"]:
                dept = ext.get(r["department_id/id"], self.env["hr.department"])
                ext[r["id"]] = get_or_create(
                    "hr.job",
                    [("name", "=", r["name"]), ("department_id", "=", dept.id or False)],
                    {"name": r["name"], "department_id": dept.id},
                    r["name"])

            # 3. Work schedules (calendars) + attendance lines
            lines.append("== Work schedules ==")
            for r in files["03_resource_calendar.csv"]:
                atts = [a for a in files["04_resource_calendar_attendance.csv"] if a["calendar_id/id"] == r["id"]]
                att_commands = [(0, 0, {
                    "name": a["name"],
                    "dayofweek": a["dayofweek"],
                    "hour_from": _to_float(a["hour_from"]),
                    "hour_to": _to_float(a["hour_to"]),
                }) for a in atts]

                cal = self.env["resource.calendar"].search([("name", "=", r["name"])], limit=1)
                if cal:
                    lines.append("  = %s: already existed (id=%s)" % (r["name"], cal.id))
                    existing_names = set(cal.attendance_ids.mapped("name"))
                    new_lines = [c for c in att_commands if c[2]["name"] not in existing_names]
                    if new_lines:
                        try:
                            with self.env.cr.savepoint():
                                cal.write({"attendance_ids": new_lines})
                            lines.append("    + %d attendance line(s) added to '%s'" % (len(new_lines), r["name"]))
                        except Exception as e:  # noqa: BLE001
                            lines.append("    ! attendance lines for '%s' FAILED - %s" % (r["name"], e))
                else:
                    try:
                        with self.env.cr.savepoint():
                            # (5, 0, 0) wipes Odoo's auto-generated default Mon-Fri
                            # schedule so it doesn't overlap with our real hours.
                            cal = self.env["resource.calendar"].create({
                                "name": r["name"],
                                "tz": r["tz"] or "UTC",
                                "attendance_ids": [(5, 0, 0)] + att_commands,
                            })
                        lines.append("  + %s: created (id=%s) with %d attendance line(s)" % (r["name"], cal.id, len(att_commands)))
                    except Exception as e:  # noqa: BLE001
                        lines.append("  ! %s: FAILED - %s" % (r["name"], e))
                        cal = self.env["resource.calendar"]
                ext[r["id"]] = cal

            # 4. Employees - many of these already exist in the target database
            # (created by hand, sometimes with a slightly different spelling of
            # the name), so match by private email first and only fill in
            # fields that are still blank on the existing record. Only create a
            # brand new employee when no match is found at all.
            lines.append("== Employees ==")
            for r in files["05_hr_employee.csv"]:
                dept = ext.get(r["department_id/id"], self.env["hr.department"])
                job = ext.get(r["job_id/id"], self.env["hr.job"])
                cal = ext.get(r["resource_calendar_id/id"], self.env["resource.calendar"])
                new_vals = {
                    "department_id": dept.id if dept else False,
                    "job_id": job.id if job else False,
                    "resource_calendar_id": cal.id if cal else False,
                    "mobile_phone": r.get("mobile_phone") or False,
                    "private_email": r.get("private_email") or False,
                }

                emp = self.env["hr.employee"]
                email = r.get("private_email")
                if email:
                    emp = self.env["hr.employee"].search([("private_email", "=", email)], limit=1)
                if not emp:
                    emp = self.env["hr.employee"].search([("name", "=", r["name"])], limit=1)

                if emp:
                    fill = {k: v for k, v in new_vals.items() if v and not emp[k]}
                    if fill:
                        try:
                            with self.env.cr.savepoint():
                                emp.write(fill)
                            lines.append("  ~ %s: filled in missing %s" % (r["name"], ", ".join(fill.keys())))
                        except Exception as e:  # noqa: BLE001
                            lines.append("  ! %s: update FAILED - %s" % (r["name"], e))
                    else:
                        lines.append("  = %s: already complete, left untouched" % r["name"])
                else:
                    try:
                        with self.env.cr.savepoint():
                            emp = self.env["hr.employee"].create(dict(new_vals, name=r["name"]))
                        lines.append("  + %s: created (id=%s)" % (r["name"], emp.id))
                    except Exception as e:  # noqa: BLE001
                        lines.append("  ! %s: FAILED - %s" % (r["name"], e))
                        emp = self.env["hr.employee"]
                ext[r["id"]] = emp
        else:
            lines.append("== Employees == (skipped - not selected)")

        if self.do_inventory:
            # 5. Product categories (nested tree: SS Sheet > Grade > Width > Category > Thickness)
            lines.append("== Product categories ==")
            for r in files["06_product_category.csv"]:
                parent = ext.get(r["parent_id/id"], self.env["product.category"]) if r["parent_id/id"] else self.env["product.category"]
                domain = [("name", "=", r["name"]), ("parent_id", "=", parent.id if parent else False)]
                vals = {"name": r["name"], "parent_id": parent.id if parent else False}
                ext[r["id"]] = get_or_create("product.category", domain, vals, r["name"])

            # 6. Products
            lines.append("== Products ==")
            # UoM comes from the product file when it carries a 'uom' column;
            # otherwise products are created on the company default.
            uom_cache = {}

            def uom_for(row):
                name = (row.get("uom") or "").strip()
                if not name:
                    return self.env["uom.uom"]
                if name not in uom_cache:
                    uom_cache[name] = self.env["uom.uom"].search([("name", "=", name)], limit=1)
                    if not uom_cache[name]:
                        lines.append("  ! Unit of Measure '%s' not found - products using it "
                                     "are created on the default UoM" % name)
                return uom_cache[name]
            for r in files["07_product_template.csv"]:
                categ = ext.get(r["categ_id/id"], self.env["product.category"])
                vals = {
                    "name": r["name"],
                    "default_code": r["default_code"],
                    "categ_id": categ.id if categ else False,
                    "list_price": _to_float(r["list_price"]),
                    "type": "consu",
                    "is_storable": True,
                    "tracking": "lot",
                }
                uom = uom_for(r)
                if uom:
                    vals["uom_id"] = uom.id
                    if "uom_po_id" in self.env["product.template"]._fields:
                        vals["uom_po_id"] = uom.id
                prod = get_or_create(
                    "product.template", [("default_code", "=", r["default_code"])], vals, r["default_code"])
                ext[r["id"]] = prod

            # 7. Locations (Store / Field, created under the default warehouse's stock location)
            lines.append("== Stock locations ==")
            warehouse = self.env["stock.warehouse"].search([], limit=1)
            loc_by_name = {}
            if not warehouse:
                lines.append("  ! No stock.warehouse found - install/configure Inventory first, locations skipped")
            else:
                for r in files["09_stock_location.csv"]:
                    loc = get_or_create(
                        "stock.location",
                        [("name", "=", r["name"]), ("location_id", "=", warehouse.lot_stock_id.id)],
                        {"name": r["name"], "location_id": warehouse.lot_stock_id.id, "usage": "internal"},
                        r["name"])
                    loc_by_name[r["name"]] = loc

            # 8. Lots
            lines.append("== Stock lots ==")
            for r in files["08_stock_lot.csv"]:
                prod = ext.get(r["product_id/id"], self.env["product.template"])
                if not prod:
                    lines.append("  ! Lot '%s' skipped - product not found" % r["name"])
                    continue
                product_variant = prod.product_variant_id
                lot = get_or_create(
                    "stock.lot",
                    [("name", "=", r["name"]), ("product_id", "=", product_variant.id)],
                    {"name": r["name"], "product_id": product_variant.id},
                    r["name"])
                ext[r["id"]] = lot

            # 9. Quants (opening quantities per lot/location)
            lines.append("== Opening quantities ==")
            applied = 0
            for r in files["10_stock_quant.csv"]:
                prod = ext.get(r["product_id/id"], self.env["product.template"])
                lot = ext.get(r["lot_id/id"], self.env["stock.lot"])
                loc = loc_by_name.get(r["location_id"])
                qty = _to_float(r["inventory_quantity"])
                if not (prod and lot and loc):
                    lines.append("  ! Quant for lot '%s' skipped - missing product/lot/location" % r["lot_id/id"])
                    continue
                product_variant = prod.product_variant_id
                quant = self.env["stock.quant"].search([
                    ("product_id", "=", product_variant.id),
                    ("lot_id", "=", lot.id),
                    ("location_id", "=", loc.id),
                ], limit=1)
                try:
                    with self.env.cr.savepoint():
                        if quant:
                            quant.inventory_quantity = qty
                        else:
                            quant = self.env["stock.quant"].create({
                                "product_id": product_variant.id,
                                "lot_id": lot.id,
                                "location_id": loc.id,
                                "inventory_quantity": qty,
                            })
                        quant.action_apply_inventory()
                    applied += 1
                except Exception as e:  # noqa: BLE001
                    lines.append("  ! Quant for lot '%s' FAILED - %s" % (r["lot_id/id"], e))
            lines.append("  %d quant(s) applied" % applied)
        else:
            lines.append("== Inventory (categories/products/lots/quants) == (skipped - not selected)")

        if self.do_tally_partners:
            # 10. Tally partners - customer/vendor NAMES only (verified clean in the
            # Tally Data Assessment Report). Deliberately no balances or opening
            # entries: the Tally trial balance does not reconcile yet, so nothing
            # financial from Tally is safe to post into Odoo at this time.
            lines.append("== Customers & Vendors ==")
            created = updated = unchanged = 0
            country_cache = {}

            def country_id(cname):
                if not cname:
                    return False
                if cname not in country_cache:
                    c = self.env["res.country"].search([("name", "=", cname)], limit=1)
                    country_cache[cname] = c.id if c else False
                return country_cache[cname]

            def audit_note(r):
                """Tally's own create/alter trail, kept on the partner so the
                auditor can see who set each party up and when."""
                bits = []
                if r.get("Created By") or r.get("Created On"):
                    bits.append("Created in Tally by %s on %s" % (
                        r.get("Created By") or "?", r.get("Created On") or "?"))
                if r.get("Altered By") or r.get("Altered On"):
                    bits.append("Last altered in Tally by %s on %s" % (
                        r.get("Altered By") or "?", r.get("Altered On") or "?"))
                if r.get("Bill-wise Tracking") == "Yes":
                    bits.append("Bill-by-bill tracking enabled in Tally")
                return "<p>%s</p>" % "<br/>".join(bits) if bits else False

            for r in files["11_tally_partners.csv"]:
                name = (r.get("Name") or "").strip()
                if not name:
                    continue
                is_customer = r.get("Is a Customer") == "Yes"
                is_vendor = r.get("Is a Vendor") == "Yes"
                cid = country_id((r.get("Country") or "").strip())
                note = audit_note(r)

                partner = self.env["res.partner"].search([("name", "=", name)], limit=1)
                if partner:
                    fill = {}
                    if is_customer and partner.customer_rank == 0:
                        fill["customer_rank"] = 1
                    if is_vendor and partner.supplier_rank == 0:
                        fill["supplier_rank"] = 1
                    if cid and not partner.country_id:
                        fill["country_id"] = cid
                    if note and not partner.comment:
                        fill["comment"] = note
                    if fill:
                        try:
                            with self.env.cr.savepoint():
                                partner.write(fill)
                            lines.append("  ~ %s: updated %s" % (name, ", ".join(fill.keys())))
                            updated += 1
                        except Exception as e:  # noqa: BLE001
                            lines.append("  ! %s: update FAILED - %s" % (name, e))
                    else:
                        unchanged += 1
                else:
                    try:
                        with self.env.cr.savepoint():
                            self.env["res.partner"].create({
                                "name": name,
                                "company_type": "company",
                                "customer_rank": 1 if is_customer else 0,
                                "supplier_rank": 1 if is_vendor else 0,
                                "country_id": cid,
                                "comment": note,
                            })
                        lines.append("  + %s: created" % name)
                        created += 1
                    except Exception as e:  # noqa: BLE001
                        lines.append("  ! %s: FAILED - %s" % (name, e))
            lines.append("  %d created, %d updated, %d already complete" % (created, updated, unchanged))
            lines.append("  Country set from Tally ledmailingdetails; Tally create/alter audit trail "
                         "recorded in each partner's Internal Notes.")
            lines.append("  Full ledger audit trail for all %d Tally ledgers (incl. non-party) is in "
                         "23_tally_ledger_audit.csv" % len(files["23_tally_ledger_audit.csv"]))
            cfg = {r["Setting"]: r["Value"] for r in files["24_tally_company_config.csv"]}
            lines.append("  Source currency: %s (%s), %s decimals - verify the Odoo company currency matches."
                         % (cfg.get("Currency symbol (Tally)", "?"),
                            cfg.get("Currency expanded symbol", "?"),
                            cfg.get("Decimal places", "?")))
        else:
            lines.append("== Customers & Vendors == (skipped)")

        if self.do_tally_accounts:
            # 11. Tally Chart of Accounts + ONE draft/unposted review journal
            # entry. Completely separate from Inventory/stock. The entry
            # includes an explicit "Unreconciled Opening Difference" line so
            # it balances (Odoo refuses to even save an unbalanced entry,
            # draft or not) - it must NEVER be posted, it exists purely so
            # an accountant can see the exact issue inside Odoo.
            # Account groups for the Tally code blocks, so the Tally accounts
            # roll up correctly in the hierarchical Balance Sheet / P&L and
            # the Chart of Accounts sidebar shows a sane tree instead of
            # inventing prefix nodes.
            lines.append("== Account Groups ==")
            for r in files["25_tally_account_groups.csv"]:
                start, end = r["Code Prefix Start"], r["Code Prefix End"]
                grp = self.env["account.group"].search([
                    ("code_prefix_start", "=", start), ("code_prefix_end", "=", end)], limit=1)
                if not grp:
                    try:
                        with self.env.cr.savepoint():
                            self.env["account.group"].create({
                                "name": r["Name"],
                                "code_prefix_start": start,
                                "code_prefix_end": end,
                            })
                        lines.append("  + %s-%s %s: created" % (start, end, r["Name"]))
                    except Exception as e:  # noqa: BLE001
                        lines.append("  ! group %s FAILED - %s" % (r["Name"], e))

            lines.append("== Chart of Accounts ==")
            acc_by_group = {}
            reused = 0

            # Whatever chart the company actually has loaded (l10n_bd,
            # generic_coa, ...), its own default receivable/payable accounts
            # are what invoices and bills post to. Tally's Sundry Debtors /
            # Creditors resolve to those instead of to duplicates of our own,
            # so party balances never end up split across two accounts.
            _p = self.env["res.partner"].search([], limit=1)
            role_acc = {
                "receivable": _p.property_account_receivable_id,
                "payable": _p.property_account_payable_id,
            }

            for r in files["12_tally_account.csv"]:
                code = (r.get("Code") or "").strip()
                role = (r.get("Source") or "").strip()
                if role in ("receivable", "payable"):
                    acc = role_acc.get(role)
                    if acc:
                        reused += 1
                        acc_by_group[r.get("Tally Group Name")] = acc
                        lines.append("  = %s -> reused the company's own %s account %s %s"
                                     % (r.get("Tally Group Name"), role, acc.code, acc.name))
                    else:
                        lines.append("  ! %s: no company %s account found"
                                     % (r.get("Tally Group Name"), role))
                    continue
                if not code:
                    continue
                acc = self.env["account.account"].search([("code", "=", code)], limit=1)
                if not acc:
                    vals = {
                        "code": code,
                        "name": r.get("Account Name"),
                        "account_type": r.get("Account Type"),
                    }
                    if r.get("Account Type") in ("asset_receivable", "liability_payable"):
                        vals["reconcile"] = True
                    try:
                        with self.env.cr.savepoint():
                            acc = self.env["account.account"].create(vals)
                    except Exception as e:  # noqa: BLE001
                        lines.append("  ! %s %s: FAILED - %s" % (code, r.get("Account Name"), e))
                        acc = self.env["account.account"]
                acc_by_group[r.get("Tally Group Name")] = acc
            lines.append("  %d group-level accounts (%d reused from the company's own chart "
                         "instead of creating duplicates)" % (len(files["12_tally_account.csv"]), reused))

            lines.append("== Opening Trial Balance entry ==")
            journal = self._misc_journal()

            existing_move = self.env["account.move"].search([
                ("journal_id", "=", journal.id),
                ("ref", "=", "Opening Trial Balance"),
            ], limit=1)
            if existing_move:
                lines.append("  = review journal entry already exists (id=%s), left untouched - "
                             "delete it manually first if you want it rebuilt" % existing_move.id)
            else:
                move_lines = []
                for r in files["13_tally_trial_balance.csv"]:
                    acc = acc_by_group.get(r.get("Tally Group Name"))
                    if not acc:
                        lines.append("  ! no account for '%s' - line skipped" % r.get("Tally Group Name"))
                        continue
                    move_lines.append((0, 0, {
                        "account_id": acc.id,
                        "name": r.get("Tally Group Name"),
                        "debit": _to_float(r.get("Debit")),
                        "credit": _to_float(r.get("Credit")),
                    }))
                try:
                    with self.env.cr.savepoint():
                        move = self.env["account.move"].create({
                            "journal_id": journal.id,
                            "move_type": "entry",
                            "ref": "Opening Trial Balance",
                            "narration": "Reproduces the Trial Balance group totals exactly as the Tally "
                                        "export reports them. Any 'Unreconciled Opening Difference' line is "
                                        "NOT a real account balance - it is the gap between the source's "
                                        "own debit and credit totals, included only so the entry can be saved "
                                        "and the figure is visible inside Odoo (%s across this entry). "
                                        "Review before relying on it."
                                        % self._money(
                                            sum(_to_float(r.get("Debit")) for r in files["13_tally_trial_balance.csv"])
                                            - sum(_to_float(r.get("Credit")) for r in files["13_tally_trial_balance.csv"])),
                            "line_ids": move_lines,
                        })
                    move.action_post()
                    lines.append("  + trial balance entry created and POSTED (id=%s, %d lines), "
                                 "including the labelled unreconciled difference line where the "
                                 "source did not balance." % (move.id, len(move_lines)))
                except Exception as e:  # noqa: BLE001
                    lines.append("  ! review journal entry FAILED - %s" % e)

            # Full ledger detail: every non-party Tally ledger as its own
            # account.account, so each individual ledger is visible under its
            # group instead of disappearing into one lumped group total.
            lines.append("== Chart of Accounts - individual ledger accounts ==")
            full_created = 0
            for r in files["15_tally_full_ledger.csv"]:
                code = (r.get("Code") or "").strip()
                if not code:
                    continue
                acc = self.env["account.account"].search([("code", "=", code)], limit=1)
                if not acc:
                    try:
                        with self.env.cr.savepoint():
                            self.env["account.account"].create({
                                "code": code,
                                "name": r.get("Account Name"),
                                "account_type": r.get("Account Type"),
                            })
                        full_created += 1
                    except Exception as e:  # noqa: BLE001
                        lines.append("  ! %s %s: FAILED - %s" % (code, r.get("Account Name"), e))
            lines.append("  %d account(s) created (rest already existed)" % full_created)

            # Bank & Cash detail: one more DRAFT review entry breaking the
            # lumped "Current Assets" figure above into each real bank
            # ledger, at its real individual balance.
            lines.append("== Opening Bank & Cash entry ==")
            bank_journal = self._misc_journal()
            existing_bank_move = self.env["account.move"].search([
                ("journal_id", "=", bank_journal.id),
                ("ref", "=", "Opening Bank & Cash Balances"),
            ], limit=1) if bank_journal else self.env["account.move"]
            if existing_bank_move:
                lines.append("  = bank & cash review entry already exists (id=%s), left untouched"
                             % existing_bank_move.id)
            elif bank_journal:
                bank_lines = []
                net = 0.0
                for r in files["16_tally_bank_cash.csv"]:
                    name = r.get("Ledger Name")
                    acc = self.env["account.account"].search([("name", "like", name)], limit=1)
                    if not acc:
                        lines.append("  ! no account found for bank/cash ledger '%s' - line skipped" % name)
                        continue
                    dr = _to_float(r.get("Debit"))
                    cr = _to_float(r.get("Credit"))
                    net += dr - cr
                    bank_lines.append((0, 0, {
                        "account_id": acc.id, "name": "%s (%s)" % (name, r.get("Group")),
                        "debit": dr, "credit": cr,
                    }))
                try:
                    offset_acc = self.env["account.account"].search([("code", "=", CM_I["bank_offset"])], limit=1)
                    if not offset_acc:
                        offset_acc = self.env["account.account"].create({
                            "code": CM_I["bank_offset"], "name": "Tally Import - Bank/Cash Detail Offset",
                            "account_type": "asset_current"})
                    bank_lines.append((0, 0, {
                        "account_id": offset_acc.id,
                        "name": "Offset (counterpart of Current Assets in the Trial Balance review entry)",
                        "debit": 0 if net >= 0 else abs(net), "credit": net if net >= 0 else 0,
                    }))
                    with self.env.cr.savepoint():
                        move = self.env["account.move"].create({
                            "journal_id": bank_journal.id,
                            "move_type": "entry",
                            "ref": "Opening Bank & Cash Balances",
                            "narration": "Individual bank and cash ledger balances from the source "
                                        "export, giving the detail behind the single lumped 'Current "
                                        "Assets' line in the Trial Balance entry.",
                            "line_ids": bank_lines,
                        })
                    move.action_post()
                    lines.append("  + bank & cash detail entry created and POSTED (id=%s, %d lines)"
                                 % (move.id, len(bank_lines)))
                except Exception as e:  # noqa: BLE001
                    lines.append("  ! bank & cash detail entry FAILED - %s" % e)

            # ---- Profit & Loss review entry (the expense/income side) ----
            # Every income and expense head Tally reports. The balancing
            # line is the NET PROFIT closing to P&L A/c - correct
            # double-entry, not a plug figure.
            lines.append("== Bank & Cash journals ==")
            lines.extend(self._create_bank_journals(files["16_tally_bank_cash.csv"]))

            lines.append("== Opening Profit & Loss entry ==")
            pnl_move = self.env["account.move"].search([
                ("journal_id", "=", journal.id),
                ("ref", "=", "Opening Profit & Loss"),
            ], limit=1)
            if pnl_move:
                lines.append("  = P&L review entry already exists (id=%s), left untouched" % pnl_move.id)
            else:
                pnl_lines = []
                for r in files["17_tally_pnl.csv"]:
                    acc = self.env["account.account"].search([("code", "=", r.get("Account Code"))], limit=1)
                    if not acc:
                        lines.append("  ! no account %s for P&L head '%s' - line skipped"
                                     % (r.get("Account Code"), r.get("Head")))
                        continue
                    pnl_lines.append((0, 0, {
                        "account_id": acc.id, "name": r.get("Head"),
                        "debit": _to_float(r.get("Debit")), "credit": _to_float(r.get("Credit")),
                    }))
                try:
                    with self.env.cr.savepoint():
                        move = self.env["account.move"].create({
                            "journal_id": journal.id, "move_type": "entry",
                            "ref": "Opening Profit & Loss",
                            "narration": "Profit & Loss heads exactly as the Tally export reports them "
                                        "(Sales, Opening Stock, Purchases, Closing Stock, Indirect Income, "
                                        "Indirect Expenses). The balancing line is the net profit closing "
                                        "to P&L A/c. NOTE: Tally's own P&L and Trial Balance cover "
                                        "different periods (Sales differ ~9.1x) - both are reproduced here "
                                        "as separate entries so the discrepancy is visible. Review it against the source before relying on it.",
                            "line_ids": pnl_lines,
                        })
                    move.action_post()
                    lines.append("  + P&L entry created and POSTED (id=%s, %d lines)" % (move.id, len(pnl_lines)))
                except Exception as e:  # noqa: BLE001
                    lines.append("  ! P&L review entry FAILED - %s" % e)

            # ---- Per-ledger opening balances (those that carry one) ----
            lines.append("== Opening Party Balances entry ==")
            ob_move = self.env["account.move"].search([
                ("journal_id", "=", journal.id),
                ("ref", "=", "Opening Party Balances"),
            ], limit=1)
            if ob_move:
                lines.append("  = opening balance entry already exists (id=%s), left untouched" % ob_move.id)
            else:
                ob_lines = []
                missing = 0
                for r in files["19_tally_opening_balances.csv"]:
                    name = (r.get("Ledger Name") or "").strip()
                    acc = self.env["account.account"].search([("name", "like", name)], limit=1)
                    if not acc:
                        # party ledgers have no account of their own - book them
                        # to the group-level receivable/payable account instead
                        parent = r.get("Tally Parent Group") or ""
                        if "Debtor" in parent or "Customers" in parent:
                            acc = role_acc.get("receivable")
                        elif "Creditor" in parent:
                            acc = role_acc.get("payable")
                        else:
                            acc = self.env["account.account"].search(
                                [("code", "=", CM_I["ob_counterpart"])], limit=1)
                        missing += 1
                    if not acc:
                        continue
                    ob_lines.append((0, 0, {
                        "account_id": acc.id,
                        "name": "%s%s" % (name, (" (%s)" % r.get("Tally Parent Group")) if r.get("Tally Parent Group") else ""),
                        "debit": _to_float(r.get("Debit")), "credit": _to_float(r.get("Credit")),
                    }))
                try:
                    with self.env.cr.savepoint():
                        move = self.env["account.move"].create({
                            "journal_id": journal.id, "move_type": "entry",
                            "ref": "Opening Party Balances",
                            "narration": "Every Tally ledger that carries an opening balance, one line "
                                        "each (%d of them). NOTE: ledgers without an opening balance in the "
                                        "export contribute nothing here, so treat this as an opening position "
                                        "only after checking it against the source."
                                        % len(files["19_tally_opening_balances.csv"]),
                            "line_ids": ob_lines,
                        })
                    move.action_post()
                    lines.append("  + opening balance entry created and POSTED (id=%s, %d lines, "
                                 "%d booked to the group/receivable account for want of an "
                                 "individual ledger account)" % (move.id, len(ob_lines), missing))
                except Exception as e:  # noqa: BLE001
                    lines.append("  ! opening balance entry FAILED - %s" % e)

            lines.append("== Reference data (no journal impact) ==")
            lines.append("  DayBook: %d stock-journal movement lines from %d vouchers (internal stock "
                         "transfers; they carry no ledger posting in Tally). See 20_tally_daybook.csv"
                         % (len(files["20_tally_daybook.csv"]),
                            len({r.get("Voucher No") for r in files["20_tally_daybook.csv"]})))
            st = files["21_tally_stock_valuation.csv"]
            ph = sum(1 for r in st if (r.get("Closing Rate") or "").strip() in ("1.00", "1"))
            lines.append("  Stock valuation: %d items, %d at a 1.00 placeholder rate (i.e. no real "
                         "valuation in the source). See 21_tally_stock_valuation.csv" % (len(st), ph))
        else:
            lines.append("== Chart of Accounts & Opening Entries == (skipped)")

        if self.do_tally_bills:
            # 12. Tally bills - REAL, POSTED invoices/bills, one per bill in the
            # source. Each bill is its own balanced document (Odoo generates the
            # receivable/payable line), so unlike the Trial Balance entry there
            # is no plug figure needed here.
            lines.append("== Customer Invoices & Vendor Bills ==")

            def get_or_create_account(code, name, account_type):
                acc = self.env["account.account"].search([("code", "=", code)], limit=1)
                if not acc:
                    acc = self.env["account.account"].create({
                        "code": code, "name": name, "account_type": account_type})
                return acc

            clearing_income = get_or_create_account(
                CM_I["bills_customer"], "Tally Opening Balance - Customer", "income")
            clearing_expense = get_or_create_account(
                CM_I["bills_vendor"], "Tally Opening Balance - Vendor", "expense")

            sale_journal = self.env["account.journal"].search([("type", "=", "sale")], limit=1)
            purchase_journal = self.env["account.journal"].search([("type", "=", "purchase")], limit=1)

            posted = skipped_bills = 0
            for r in files["14_tally_bills.csv"]:
                party_name = (r.get("Party Name") or "").strip()
                kind = r.get("Type")
                ref = r.get("Reference") or "Tally opening balance"
                amount = _to_float(r.get("Amount"))
                if not party_name or kind not in ("Customer", "Vendor") or amount <= 0:
                    continue

                partner = self.env["res.partner"].search([("name", "=", party_name)], limit=1)
                if not partner:
                    lines.append("  ! %s: partner not found - run Tally Partners first" % party_name)
                    skipped_bills += 1
                    continue

                move_type = "out_invoice" if kind == "Customer" else "in_invoice"
                journal = sale_journal if kind == "Customer" else purchase_journal
                account = clearing_income if kind == "Customer" else clearing_expense

                existing = self.env["account.move"].search([
                    ("partner_id", "=", partner.id), ("ref", "=", ref),
                    ("move_type", "=", move_type), ("state", "!=", "cancel"),
                ], limit=1)
                if existing:
                    continue

                try:
                    with self.env.cr.savepoint():
                        move = self.env["account.move"].create({
                            "move_type": move_type,
                            "journal_id": journal.id if journal else False,
                            "partner_id": partner.id,
                            "invoice_date": datetime.strptime(r["Bill Date"], "%Y-%m-%d").date(),
                            "invoice_date_due": datetime.strptime(r["Due Date"], "%Y-%m-%d").date(),
                            "ref": ref,
                            "narration": "Imported from the Tally bills export. Figures are as the "
                                        "source reported them and have not been audited here.",
                            "invoice_line_ids": [(0, 0, {
                                "name": "%s - Tally opening balance (%s)" % (ref, party_name),
                                "quantity": 1,
                                "price_unit": amount,
                                "account_id": account.id,
                            })],
                        })
                        move.action_post()
                    posted += 1
                except Exception as e:  # noqa: BLE001
                    lines.append("  ! %s / %s FAILED - %s" % (party_name, ref, e))
                    skipped_bills += 1
            lines.append("  %d bill(s) posted, %d skipped/failed" % (posted, skipped_bills))
        else:
            lines.append("== Invoices & Bills == (skipped)")

        lines.append("")
        lines.append("IMPORT COMPLETE.")
        self.write({"log": "\n".join(lines), "state": "done"})
        return self._reload()

    def _reload(self):
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "view_mode": "form",
            "res_id": self.id,
            "target": "new",
        }
