# Tiger SS source analysis

Source tab: **New Version (2)**, matching the supplied screenshot. The separate New Version tab has extra unnamed stock lines; it is not imported.

| Measure | Source total |
| --- | ---: |
| Real customers | 430 |
| Real vendors | 0 |
| Distinct products | 101 |
| Stock lots/location batches | 391 |
| Stock quantity (kg) | 1,135,264.70 |
| Stock value (BDT) | 254,914,891.00 |
| Customer receivables (BDT) | 91,244,018.54 |
| Vendor payables (BDT) | 0 |

## Categories and source discrepancies

Root categories are **SS Sheet** and **Aluminium**. Cat-02 through Cat-06 form successive children under Cat-01; blank levels are omitted. Each product is assigned to the final category. Names are preserved after whitespace cleanup. Conflicting batch categories use the first named row and appear as review warnings; no thickness values are guessed.

The current vendor sheet contains only an example explicitly marked Delete this row, so no real vendor is imported. Real vendor rows added later are supported, including positive and negative payable balances.

- Customer List row 5: excluded template example Mostofa Traders (Example).
- Vendor List row 5: excluded template example Jahangir Metal (Example).
- Both Mirror 1.20-4F-201-SS Sheet row 65: conflicting category SS Sheet / Both Mirror / 4F / 201 / 1.8 mm; using first named row category SS Sheet / Both Mirror / 4F / 201 / 1.2 mm.
- Mirror 0.75-4F-201-SS Sheet row 198: conflicting category SS Sheet / Mirror / 4F / 201 / 0.75 mm; using first named row category SS Sheet / Mirror / 4F / 201 / 0.7 mm.
- Mirror 0.75-4F-201-SS Sheet row 199: conflicting category SS Sheet / Mirror / 4F / 201 / 0.75 mm; using first named row category SS Sheet / Mirror / 4F / 201 / 0.7 mm.
- Mirror 1.50-4F-304-SS Sheet: name thickness differs from Cat-05 (1.15 mm); source category retained.
- Matt 0.07-4F-304-SS Sheet: name thickness differs from Cat-05 (0.7 mm); source category retained.
- Mirror 0.06-3F-201-SS Sheet: name thickness differs from Cat-05 (0.6 mm); source category retained.
- Mirror 0.09-5F-201-SS Sheet: name thickness differs from Cat-05 (0.9 mm); source category retained.
- Checker 0.08-4F-201-SS Sheet: name thickness differs from Cat-05 (0.8 mm); source category retained.
- Golden 0.04-4F-201-SS Sheet: name thickness differs from Cat-05 (0.4 mm); source category retained.
- Golden 0.05-4F-201-SS Sheet: name thickness differs from Cat-05 (0.5 mm); source category retained.
- Golden 0.06-4F-201-SS Sheet: name thickness differs from Cat-05 (0.6 mm); source category retained.
- Golden 0.07-4F-201-SS Sheet: name thickness differs from Cat-05 (0.7 mm); source category retained.
- Hair Line 0.05-4F-201-SS Sheet: name thickness differs from Cat-05 (0.5 mm); source category retained.
- Hair Line 0.06-4F-201-SS Sheet: name thickness differs from Cat-05 (0.6 mm); source category retained.
- Hair Line 0.07-4F-201-SS Sheet: name thickness differs from Cat-05 (0.7 mm); source category retained.
- Hair Line 0.08-4F-201-SS Sheet: name thickness differs from Cat-05 (0.8 mm); source category retained.
- Hair Line 0.09-4F-201-SS Sheet: name thickness differs from Cat-05 (0.9 mm); source category retained.
- Hair Line 1.05-4F-201-SS Sheet: name thickness differs from Cat-05 (1.5 mm); source category retained.
- Mirror 0.03-4F-201-SS Sheet: name thickness differs from Cat-05 (0.3 mm); source category retained.
- Mirror 0.04-4F-201-SS Sheet: name thickness differs from Cat-05 (0.4 mm); source category retained.
- Mirror 0.05-4F-201-SS Sheet: name thickness differs from Cat-05 (0.5 mm); source category retained.
- Mirror 0.06-4F-201-SS Sheet: name thickness differs from Cat-05 (0.6 mm); source category retained.
- Mirror 0.07-4F-201-SS Sheet: name thickness differs from Cat-05 (0.7 mm); source category retained.
- Mirror 0.75-4F-201-SS Sheet: name thickness differs from Cat-05 (0.7 mm); source category retained.
- Mirror 0.08-4F-201-SS Sheet: name thickness differs from Cat-05 (0.8 mm); source category retained.
- Mirror 0.09-4F-201-SS Sheet: name thickness differs from Cat-05 (0.9 mm); source category retained.
- Matt 0.05-4F-201-SS Sheet: name thickness differs from Cat-05 (0.5 mm); source category retained.
- Matt 0.07-4F-201-SS Sheet: name thickness differs from Cat-05 (0.7 mm); source category retained.
- Matt 0.08-4F-201-SS Sheet: name thickness differs from Cat-05 (0.8 mm); source category retained.

- Mirror 0.75-4F-201-SS Sheet row 198: sales price 218.00 differs from first named row 220.00; first price retained.
- Mirror 0.75-4F-201-SS Sheet row 199: sales price 218.00 differs from first named row 220.00; first price retained.
- Matt 0.08-4F-201-SS Sheet row 327: sales price 218.00 differs from first named row 210.00; first price retained.
- Matt 0.08-4F-201-SS Sheet row 328: sales price 218.00 differs from first named row 210.00; first price retained.
- Matt 0.08-4F-201-SS Sheet row 329: sales price 218.00 differs from first named row 210.00; first price retained.

## Bank DOCX review

All six embedded images were inspected. The copy in custom_addons and the copy inside this module are byte-identical. Images 1/2 are National Bank account header/balance, 3/4 Shahjalal Islami Bank header/balance, and 5/6 UCB header/balance.

| Bank | Branch | Account | Holder |
| --- | --- | --- | --- |
| National Bank PLC | Bangshal Road | 1012006620658 | TIGER STAINLESS STEEL LIMITED |
| Shahjalal Islami Bank PLC | Bangshal | 4009 11100012256 | TIGER STAINLESS STEEL LIMITED |
| United Commercial Bank PLC | Bangshal | 0252112000000816 | TIGER CORPORATION |

Account details and the confirmed closing balance are imported (National/Shahjalal 296,134.01 / 40,957,777.63 BDT as of 2026-09-01; UCB 2,785,066.53 BDT as of 2026-08-31 — client-confirmed 2026-09-07). Bank journals and transaction/ledger history are not imported, only the one closing figure per account. UCB is explicitly in the name of TIGER CORPORATION; the client confirmed (2026-09-07) it is the same business and should be included under this company.

Balances post to fixed Chart of Accounts codes 100110 (National Bank), 100111 (Shahjalal Islami Bank), 100112 (UCB Bank), each type Bank/Cash, against a fixed Opening Balance Equity account (999901). Customer receivables post to a fixed shared account 100201 (Accounts Receivable), tagged per partner via `partner_id` on each line. Vendor payables still use each vendor's own `property_account_payable_id` - no fixed payable code was specified.

100201 was the one code given explicitly, and it was verified against the real numbering rather than assumed: loading the actual `l10n_bd` chart template (Bangladesh localization) shows 100201 IS its own "Account Receivable" (asset_receivable) account - an exact match, confirming the given code is correct for this localization. That same inspection showed codes 100101-100109 are ALL already used by l10n_bd's standard Bank/Cash block (Liquidity Transfer, Bank Suspense Account, Outstanding Receipts/Payments, Credit cards, Post Dated Cheques, and a single generic "Bank" at 100105) - so the three named bank accounts use 100110-100112, the next free codes in that same block, rather than the originally-guessed 100101-100103 which collided with real accounts (caught by `_get_or_create_account`'s type-mismatch check during testing, not guessed correctly the first time). 999901 was not found in the l10n_bd chart and is assumed free. If the real production database uses a different chart template (not l10n_bd), re-verify all fixed codes against it before importing.

The stock workbook is dated 31 July 2026. National/Shahjalal statement images end 1 September 2026; UCB ends 31 August 2026. Customer sheet says As of Go-Live Date without a precise date. The opening-entry date is editable and defaults to 1 September 2026.

## Refresh and undo

Fetch re-reads the two XLSX files and generates a frozen preview. The bundled data/opening_data.json is a reviewable baseline generated with scripts/build_data.py; it is not loaded automatically during installation. Import rejects changed source files/options until another Fetch.

Stable source numbers map contacts; product source names and batch identifiers map products. Edited Odoo names and phone numbers are preserved on repeated imports. New records get random unique 11-digit BD placeholders, including child contacts. Existing local and +880 phone formats are normalized when avoiding collisions.

Each import has a permanent history batch. Reset only clears the preview. Undo reverses unreconciled AR/AP, clears unused stock via inventory adjustments, archives newly created contacts/products, and archives unused bank-account records. Stock/accounting audit history is retained. Shared categories, locations, bank definitions and accounting configuration remain. Edited/used records and later dependent imports block Undo. Imports made by old versions lack ownership tracking and require manual review; a legacy combined opening entry blocks duplicate AR/AP.

## Rebuild the data file

Run `python3 scripts/build_data.py` from the module directory after receiving revised source files. If the DOCX changes, inspect all its images and update BANKS in source_data.py before rebuilding. Source-file hashes are included in the generated data for traceability.

Bank accounts archived by this module’s Undo are reactivated on re-import; unrelated archived accounts are preserved.
