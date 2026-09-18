# ChatGPT implementation checklist

- [x] Inspect client demonstration and current module data structure.
- [x] Write implementation plan and UI specification.
- [x] Write project development skill.
- [x] Implement secure dashboard data and drill-down domains.
- [x] Build OWL dashboard with filters, grouping, charts and refresh.
- [x] Improve garment navigation, form styling and stage labels.
- [x] Extend reporting graphs, date filters and grouping.
- [x] Add management PDF with summaries and printable graphics.
- [x] Validate module upgrade, calculations, security and browser rendering.
- [x] Record evidence, deployment instructions and any remaining limitations.

## Evidence (18 September 2026)

| Check | Command | Result |
|---|---|---|
| Upgrade + full suite | `tools/run.sh garment_dev -u dotbd_garment_planning --test-enable --test-tags /dotbd_garment_planning` | **152 tests, 0 failed** |
| Fresh install + full suite | `createdb -T garment_base garment_fresh2` then `tools/run.sh garment_fresh2 -i …` | see version history in 12_DEPLOYMENT_AND_HANDOVER.md |
| Dashboard against real data | `tools/shell.sh garment_live < tools/check_dashboard.py` on the from-scratch demo order | 600 ordered / 600 produced / 600 delivered, 12 rolls approved + 1 rejected, 1 shipment done, USD 3,900 order value and 3,900 posted — every figure reconciles with the demonstration run |
| Browser rendering | `tests/test_ui.py` (`test_management_dashboard`, `test_management_pdf`, and the existing screens) | passing inside the suite above |

## Corrections made while finishing

- **Estimated margin.** With no cost on the products, `sale.order.margin` equals the order value, so the
  dashboard was showing 3,900.00 as "margin" next to 3,900.00 of revenue. The row now carries a `costed`
  flag and the screen says *"No cost on the products, so this is the order value, not a margin"*
  (`test_margin_says_when_no_cost_is_known`).
- **Demonstration guide.** Part 4 ended at the reports and never showed the new dashboard. Added
  **Step 28 — The management dashboard**, click by click, with the figures this order actually produces.

- **Dark mode.** Every colour in the dashboard stylesheet was a light-mode literal, so Odoo Enterprise's dark
  scheme left white cards on dark chrome and Chart.js's default dark-grey labels unreadable. The stylesheet is
  now tokens only, `dashboard.dark.scss` redefines them in `web.assets_web_dark`, and the charts read their
  colours from the tokens (`test_both_colour_schemes_compile_and_use_tokens`, plus browser captures in
  `client_delivery/dashboard_light.png` and `dashboard_dark.png`).

## Known limitations (state these to the client)

- The dashboard reads saved Odoo records. It is not machine telemetry: "live" means the moment a document
  was posted, not a sensor on a knitting machine.
- Monthly intake groups pieces by the plan's creation month — it is order intake, not pieces made that month.
- Inventory is company-wide current stock and does not follow the order filters, because stock is shared.
- Commercial figures need the Garments Costing role; currencies are never summed together.
- Correlation is shown only for three or more orders with variation, and it is not a productivity measure.
