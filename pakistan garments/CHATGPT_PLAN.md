# Garments management experience — implementation plan

Requested 18 September 2026. Target: Odoo 19 Enterprise, one existing module.

## Client outcome
A factory owner should see what needs attention, what is moving, what can ship,
what stock exists, where quality is failing and the commercial exposure in one screen.
A planner should open the relevant records directly and understand the next action.

## Delivery sequence
1. Audit demonstration guides, existing models, security, views and report definitions.
2. Build a native OWL management dashboard using current ORM data and bundled Chart.js.
3. Add clear date, customer, style, season, manager, state and stage filters; grouping.
4. Simplify navigation and consistently style garment forms, lists and stage cards.
5. Extend graph/pivot exploration, date filters and grouping on analysis screens.
6. Add a printable management summary and improve shared PDF typography.
7. Validate on an isolated database, exercise dashboard/security/report calculations and browser rendering.

## Data contract
Dashboard filters select an order cohort by order creation or promised delivery date.
Production and shipment totals describe that cohort's current lifecycle; they are not
historical daily output. Monthly chart compares order cohorts by creation month.
WIP is ordered less produced, floored per order; ready-to-ship is produced less delivered.
Current stock uses internal-location quants, separated by product UoM. It is explicitly
company-wide and independent of the order cohort. Rejections count cases, not mixed units.
Commercial order amounts exclude tax and remain separated by currency. Invoice amounts
use posted customer invoices/refunds linked through sales lines; costs retain existing
costing access. No sudo or invented efficiency/OEE/line throughput.

## Acceptance
All six areas visible; chart values reconcile with drill-downs; empty/error/loading states;
filters preserved on refresh; no silent truncation; no currency/UoM mixing; normal ACLs and
company rules respected; narrow/mobile layouts usable; printable summary states its scope.

## References
[UI specification](CHATGPT_UI_PLANNING.md), [live checklist](CHATGPT_TODO.md),
[project skill](chatgpt/skills/garment-ui/SKILL.md), client_delivery/Demonstration_Guide.md,
client_delivery/Demonstration_Live_Build.md and CLIENT_83_POINTS.md.
