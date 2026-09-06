# Odoo verification — 6 September 2026

Odoo 19 Enterprise, isolated database `tigerss_revision_verify_final`.
No existing business database was imported into or reset.

Passed:

- Module installation, Python/XML syntax and generated JSON matching the current sources.
- Full real-source import: 430 customers, 101 products, 391 lots, 1,135,264.70 kg.
- All product category paths match Cat-01 through the last populated category.
- Weighted product costs match within Odoo's configured price precision.
- All new main/child contacts have unique BD-format placeholder phone numbers.
- Posted customer receivables: BDT 91,244,018.54; entry balances; no bank-balance lines.
- Three bank-account details, with no bank journal or bank closing-balance import.
- Positive and negative vendor payables verified with synthetic records in a separate rolled-back cursor.
- Repeat Fetch/Import preserves existing stock, product names and edited contact phones.
- Product source-name changes resolve through unchanged source batch identifiers.
- Real commit and Odoo automatic partner-rank callbacks complete successfully.
- Reset clears preview only; Undo reverses AR/AP, clears unused stock and archives created records.
- Re-import after Undo succeeds, including reactivation of bank accounts archived by Undo.
- Undo blocks edited records and reserved inventory.
- Non-superuser administrator can fetch/import/undo and load the compiled form view.
- Changed selection or changed source files require another Fetch.

Source review is still required: no real vendors are provided; example rows are excluded.
There are 26 name/thickness discrepancies, category conflicts on two products,
and sales-price conflicts on two products. See SOURCE_ANALYSIS.md. The preview
requires acknowledgement and preserves the reported source values.

Undo applies to imports tracked by this version. Older imports without ownership
tracking require manual review. Shared categories, locations, bank definitions
and accounting configuration are retained; journal and stock audit history remains.

Tests run through actual Odoo ORM actions, with form-view compilation. Browser
interaction was not tested. The test database is retained for review.

Reproduce on a new disposable BDT database using Odoo shell with
`tests/verify_in_odoo.py`; do not run this on a live database. The first test
requires an empty import history and commits test records. The additional
`tests/verify_boundaries_in_odoo.py` checks the retained final test database and
rolls back its temporary changes.
