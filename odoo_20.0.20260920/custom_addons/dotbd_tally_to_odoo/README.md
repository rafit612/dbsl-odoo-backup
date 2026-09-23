# Tally Accounting to Odoo

Migrate a Tally ERP 9 / TallyPrime export into Odoo 19, with a row-by-row
preview before anything is written.

**Technical name:** `dotbd_tally_to_odoo` · **Version:** 19.0.1.0.0 ·
**License:** LGPL-3 · **Depends:** `account`, `hr`, `stock`

This module ships **no data of its own**. Point it at your own export by
uploading files, or install a data-pack module that supplies them.

---

## Using it

**Accounting → Configuration → Import Tally Data**
(restricted to the Accounting Manager group).

| Button | What it does | Writes? |
| --- | --- | --- |
| Validate | Checks the files against each other — unresolved references, duplicate SKUs, a trial balance that does not balance | No |
| Preview | Resolves every source row against your database and lists it as Create / Update / Unchanged / Warning | No |
| Import | Applies exactly what the preview showed | Yes |
| Reconcile vs Source | Recomputes each figure from Odoo's own records and compares it back to the source | No |
| Cleanup Old Lots | Deletes lots and quants for products matching the configured SKU prefix, so a re-import starts clean | Yes |

Import is idempotent: re-running matches existing records and leaves them
alone. Each row is written in its own savepoint, so one bad row cannot abort
the batch.

### Before you start

The accounting stages need a database that can actually receive them. Validate,
Preview and Import all run a readiness check first and refuse to write anything
until it passes:

* a **chart of accounts** installed on the company (Accounting → Configuration →
  Settings → fiscal localisation) — without one there is no receivable, payable,
  sale or purchase account to post against;
* default **receivable and payable** accounts configured;
* a **sale** and a **purchase** journal, for the Invoices & Bills stage;
* a **warehouse**, for the Inventory stage.

Each missing item is reported as one plain sentence naming the fix, rather than
as a row-by-row failure once the import is already half done.

## Supplying the source files

Upload the CSVs in the **Source** tab, or a single `.zip` containing them.
Files are identified by their **leading number**, so `12_tally_account.csv`,
`12_accounts.csv` and `12_tally_account (1).csv` are all the same file.
Encoding is auto-detected (UTF-8 with or without BOM, cp1252, latin-1).

25 files are required; `18_tally_extra_accounts.csv`,
`27_tally_currencies.csv` and `28_tally_countries.csv` are optional. The
**Files Detected** box lists exactly what is missing.

| # | File | Feeds |
| --- | --- | --- |
| 01–05 | departments, jobs, calendars + attendance lines, employees | Employees stage |
| 06–10 | categories, products, lots, locations, quants | Inventory stage |
| 11 | partners | Customers & Vendors stage |
| 12–13, 15–17, 19, 25–26 | accounts, trial balance, full ledger, bank/cash, P&L, opening balances, account groups, code map | Chart of Accounts stage |
| 14 | bills | Invoices & Bills stage |
| 20–24 | daybook, stock valuation, reconciliation, ledger audit, company config | Reference / Reconcile |

## Writing a data pack

A data pack is an ordinary module that depends on this one and points the
wizard at a directory of CSVs, so nothing has to be uploaded:

```python
class TallyImportWizard(models.TransientModel):
    _inherit = "tally.import.wizard"

    @api.model
    def _data_pack_dirs(self):
        own = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
        return super()._data_pack_dirs() + [own]
```

Uploaded files override a data pack, so a single corrected file can be dropped
in without rebuilding the pack.

## On unbalanced sources

Tally exports frequently do not balance. Where the source trial balance does
not, the difference is imported as its own explicitly labelled line rather than
silently absorbed — the gap stays visible in Odoo as something to raise with
whoever maintains the books, instead of disappearing into a rounding account.

Read the Preview and the Reconcile report before treating an import as an
opening position.

---

Dot BD Solutions Limited · [dotbdsolutions.com](https://dotbdsolutions.com) ·
info@dotbdsolutions.com
