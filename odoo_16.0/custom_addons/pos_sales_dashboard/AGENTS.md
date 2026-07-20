# AGENTS.md — pos_sales_dashboard (Odoo 16)
Backend POS analytics dashboard (OWL client action + Chart.js CDN + SQL over
pos.order/pos.payment). Origin: Odoo 18 (author Vishnu Sasikumar, LGPL-3);
this copy targets **Odoo 16** (version 16.4.0). Deps: point_of_sale, pos_hr.

Version-agnostic guards baked into models/pos_dashboard.py (keep them):
- customer_count (pos_restaurant-only) and amount_difference (18+) are
  _fields-guarded in _store_report.
- POS category link: m2m pos_categ_ids (17+) vs m2o pos_categ_id (15/16) —
  resolved at runtime via _fields.
- 16/15 ONLY: pos_order.config_id has no SQL column (non-stored related) — all queries join pos_session psx and use psx.config_id. Never revert to po.config_id.
Test loop: fresh scratch db -i pos_sales_dashboard; then odoo shell:
env['pos.sales.dashboard'].get_dashboard_data(f) for f in
today/week/month/year/custom — exercises every SQL query. Boot + /web 200
verifies the OWL asset compiles.
