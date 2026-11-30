# 10 · Dashboard & UX

Module: `dotbd_wordpress_connector`, with assets in `web.assets_backend`.

## UX rules for the whole connector

From `ux-interface-design`:

1. **One obvious next action per state.** The shop status bar (01) drives the header
   buttons; the others stay hidden.
2. **Defaults over questions.** Free-to-use stock, company warehouse, COD =
   confirm only, everything else = invoice + paid, polling on, webhooks after go-live.
3. **Constraints over instructions.** Unmapped rows are red and block *Go live*; an
   `http://` webhook URL is refused at the field, not explained in a paragraph.
4. **Inline feedback.** Errors sit on the queue line / mapping row / picking, not in a
   top banner or only in the log.
5. **No helper text under every field.** One `help=` tooltip only where a
   term is ambiguous (e.g. *Free to use*).

## F-10.1 Dashboard (OWL client action)

**User sees:** *E-commerce → Dashboard* (the app's first menu). The layout, dense
with no hero:

```
[Shop ▾] [Today | 7 days | 30 days]
┌ Orders ┐ ┌ Revenue ┐ ┌ Unpaid COD ┐ ┌ Failed jobs ┐   ← clickable KPI tiles
┌ Orders per day (line, per shop) ─────────────┐ ┌ Needs attention ─────┐
│                                              │ │ ● 3 failed jobs  Retry│
└──────────────────────────────────────────────┘ │ ● webhook disabled ↻  │
                                                 │ ● 2 total mismatches  │
                                                 │ ● 5 unmapped rows     │
                                                 └───────────────────────┘
```

Each tile and each attention row opens the filtered list (`action.doAction`).

**Odoo 19 OWL pattern** (checked against `stock/static/src/client_actions/stock_traceability_report_backend.js`):

```js
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Layout } from "@web/search/layout";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

export class EcommerceDashboard extends Component {
    static template = "dotbd_wordpress_connector.Dashboard";
    static components = { Layout };
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ period: "7d", backendId: false, data: null });
        onWillStart(() => this.load());
    }
    async load() {
        this.state.data = await this.orm.call(
            "dotbd.ecommerce.backend", "get_dashboard_data",
            [this.state.backendId, this.state.period]);
    }
}
registry.category("actions").add("dotbd_ecommerce_dashboard", EcommerceDashboard);
```

Files:

```
static/src/dashboard/dashboard.js
static/src/dashboard/dashboard.xml     # t-name="dotbd_wordpress_connector.Dashboard"
static/src/dashboard/dashboard.scss
views/ecommerce_dashboard_action.xml   # ir.actions.client tag=dotbd_ecommerce_dashboard
```

Manifest: `'assets': {'web.assets_backend': ['dotbd_wordpress_connector/static/src/dashboard/**/*']}`.

Chart: use the `chart.js` bundle Odoo ships for graph views (lazy loaded with
`loadBundle`). Check the exact bundle name in 19 core before coding;
no CDN.

Icons: Odoo 19.0 still has FontAwesome, but 19.5 removed it (`<i class="oi" data-icon="…"/>`).
Use `oi` icons only, so the dashboard ports to 19.5 unchanged.

### Data contract (`get_dashboard_data`)

One call, one shape, aggregated in SQL through `_read_group`:

```json
{
  "period": "7d",
  "currency": {"symbol": "৳", "position": "before"},
  "kpis": {"orders": 128, "revenue": 245300.0, "unpaid_cod": 38200.0, "failed_jobs": 3},
  "series": [{"backend_id": 1, "name": "Main shop", "points": [["2026-09-07", 18], ...]}],
  "attention": [
    {"code": "FAILED_JOBS", "count": 3, "action": {"res_model": "dotbd.ecommerce.queue.line", "domain": [["state", "=", "failed"]]}},
    {"code": "WEBHOOK_DISABLED", "count": 1, "backend_id": 1},
    {"code": "TOTAL_MISMATCH", "count": 2},
    {"code": "UNMAPPED", "count": 5}
  ]
}
```

- Respects record rules (no `sudo`), so each user sees only their companies.
- Stable `code` values; labels are translated in the template, not sent by the server.
- Additive changes only (new keys optional), per the API skill.

## F-10.2 Lists and forms (XML, Odoo 19)

| Screen | Details |
|---|---|
| Shops list | `<list>` with status badge `widget="badge"` + `decoration-danger="state == 'draft'"` |
| Shop form | status bar, smart buttons (Orders, Products, Queue failed, Logs), notebook: Connection · Orders (status map) · Payments · Taxes · Shipping · Stock · Prices · Webhooks; `<chatter/>` |
| Queue | `<list>` grouped by state by default, buttons Retry / Skip per row, `decoration-danger="state == 'failed'"` |
| Mapping lists | `editable="bottom"`, red decoration on rows without target |
| Search views | bare `<group>` for group-bys (no `expand` in 19) |

## F-10.3 Apps Store page

`static/description/index.html` following `ODOO_APP_STORE_HTML_GUIDE.md`, with the
feature matrix from PLAN.md §2, screenshots of the dashboard, shop form and a
bKash/COD order.

## Tests

- `get_dashboard_data` for a company-B user excludes company-A orders.
- JS: a Hoot test (`static/tests/dashboard.test.js`) that renders with mocked `orm.call`
  and clicks a tile → `doAction` called with the right domain.
- Tour (optional): create shop → Test Connection (mocked) → status Connected.

## Skills used

`ux-interface-design` (rules above), `odoo-development` (client action, `_read_group`,
record rules), `api-and-interface-design` (dashboard JSON contract),
`javascript-pro` / `modern-javascript-patterns` for OWL code (no OWL-specific skill is
installed, so patterns are taken from Odoo 19 core source).
