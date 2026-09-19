# 01 · Foundation — shops, bindings, queue, logs, security

Module: `dotbd_ecommerce_connector` (core). Everything else builds on this file.

## F-01.1 Shop (backend) with a setup checklist

**User sees:** *E-commerce → Shops → New*. The form header shows a status bar
`Draft → Connected → Mapped → Live`. One primary button at a time:

| State | Primary button | Done when |
|---|---|---|
| Draft | Test Connection | `GET /wp-json/wc/v3/system_status` succeeds |
| Connected | Load Shop Settings | payment gateways, shipping methods, taxes and order statuses fetched into mapping tables |
| Mapped | Import Catalogue | every mapping row has an Odoo target (inline red rows otherwise) |
| Live | Register Webhooks | webhooks active; cron enabled |

**Odoo 19:**
- `dotbd.ecommerce.backend.state` gains `mapped`, `live` (selection; transitions only
  through `action_*` methods, which check the current state).
- Mapping tables are `One2many` lists on the form (see 04, 06, 07), editable inline.
- XML: `<header><field name="state" widget="statusbar"/>`, buttons with
  `invisible="state != 'draft'"` (Odoo 17+ syntax, no `attrs`).

## F-01.2 Bindings that actually enforce uniqueness

**Problem found 2026-09-13:** `models/ecommerce_binding.py` declares
`_sql_constraints`. Odoo 19 logs *"no longer supported"* and never creates the
constraint, so duplicate bindings are possible today.

**Fix (Odoo 19 pattern, as in `sale/models/sale_order.py:41`):**

```python
_external_uniq = models.Constraint(
    'unique(backend_id, model_name, external_id)',
    'This shop record is already bound on this backend.',
)
_odoo_uniq = models.Constraint(
    'unique(backend_id, model_name, res_id)',
    'This Odoo record is already bound on this backend.',
)
```

- Migration `migrations/19.0.1.1.0/pre-migrate.py`: delete duplicate bindings
  (keep the lowest id) before the constraint is created, or the upgrade fails.
- Bump manifest version in the same change (Odoo.sh schema sync).
- Add `company_id = related('backend_id.company_id', store=True)` and a global
  `ir.rule` as on the backend. Today bindings and logs of every company are
  visible to every connector user.

## F-01.3 Queue lines (per-record work unit)

**User sees:** *E-commerce → Queue*. List grouped by state (`pending`, `failed`,
`done`). Failed rows show the error inline, with **Retry** and **Skip** buttons.

**Odoo 19:**

| Field | Type | Note |
|---|---|---|
| `backend_id` | Many2one, required, cascade | |
| `company_id` | related, stored | record rule |
| `job_type` | Selection | `import_order`, `import_product`, `export_stock`, `export_status`, … |
| `resource_id` | Char | WooCommerce id |
| `idempotency_key` | Char, index | `"{job_type}:{resource_id}:{date_modified_gmt}"`; unique per backend |
| `payload` | Json | raw webhook/API body (untrusted until validated) |
| `state` | Selection | pending / running / done / failed / skipped |
| `attempts`, `error`, `date_done` | | |

- `models.Constraint('unique(backend_id, idempotency_key)')`: the database picks
  the winner when a webhook and the polling cron enqueue the same change.
  Insert inside a savepoint and treat a unique violation as "already queued".
- Worker cron `_cron_process_queue`: take up to N lines with
  `FOR UPDATE SKIP LOCKED`, one savepoint per line, and report with
  `self.env['ir.cron']._commit_progress(processed=..., remaining=...)`
  (Odoo 19 API, `base/models/ir_cron.py:846`).
- Backoff: `attempts` 1→3 retried by the cron; after 3 the line is `failed` and a
  `mail.activity` goes to the backend's responsible user.
- No OCA `queue_job` dependency, so it works on Odoo.sh and Odoo Online-like setups.

## F-01.4 Logs

Keep `dotbd.ecommerce.log` (one row per run) and link its queue lines
(`One2many`). Autovacuum: `@api.autovacuum` removes `done` queue lines older than
the backend's `queue_retention_days` (default 30).

## F-01.5 Security

| Item | Change |
|---|---|
| Credentials | `groups='dotbd_ecommerce_connector.group_ecommerce_manager'` **on the field definitions** of key, secret and token, not only in the view |
| Webhook secret | Char, manager-only, generated with `secrets.token_urlsafe(32)` |
| ACL | queue line, mapping tables: user read, manager full |
| Rules | global company rule on binding, log, queue line, mapping tables |
| `sudo()` | only in the webhook controller (public route), and only after the HMAC check; comment the reason |

## WooCommerce API

| Call | Why |
|---|---|
| `GET system_status` | connection test + WooCommerce/WordPress versions |
| `GET payment_gateways`, `shipping_methods`, `taxes`, `reports/orders/totals` | fill mapping tables |

Client (`tools/woocommerce_api.py`): add retry with backoff on 429/5xx and
`Retry-After`, and treat the response body as untrusted (validate shape before
use).

## Tests

- `test_binding_constraint`: second `bind()` with the same external id updates,
  and a raw `create` raises `IntegrityError`.
- `test_queue_idempotency`: enqueue the same key twice → one line.
- `test_queue_retry`: failing handler → attempts 3 → `failed` + activity.
- `test_company_rule`: user of company B cannot read company A bindings.

## Skills used

`odoo-development` (ORM, constraints, security, cron),
`api-and-interface-design` (idempotency keys, untrusted responses),
`ux-interface-design` (status bar, one primary action, inline errors).
