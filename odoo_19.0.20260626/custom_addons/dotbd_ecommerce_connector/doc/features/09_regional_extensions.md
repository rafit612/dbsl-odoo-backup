# 09 · Regional extensions — COD, local couriers, fraud/risk checks, local payment gateways

The connector core is **international**: it makes no country assumption
anywhere (currency, address format, phone format, payment gateway, courier).
Region-specific behaviour — COD reconciliation, a national courier's booking
API, a local fraud/risk-scoring service, a country's popular payment
gateways — ships as a **separate regional module** that plugs into the same
extension points every region uses. Bangladesh is the first one we build,
because we already have the pieces (`dbsl_steadfast_courier`,
`fraud_check_bd`, `dbsl_payment_bkash`, `dbsl_payment_aamarpay`,
`shurjopay_odoo`), but nothing in the core is Bangladesh-specific.

This is the differentiator from PLAN.md §2: no competitor lets a partner drop
in a regional pack this way. Selling more regional packs (India, Pakistan,
Indonesia, Middle East, …) is the growth path once the core is solid.

## Extension points the core provides (region-agnostic)

Every regional module hooks into these, defined in
`dotbd_ecommerce_connector` / `dotbd_ecommerce_account` / `dotbd_ecommerce_delivery`:

| Extension point | Purpose | Used by (example: Bangladesh) |
|---|---|---|
| `backend.courier_booking` selection, extendable via `selection_add` | off / on_confirm / manual, plus one value per courier a regional module adds | `dotbd_ecommerce_steadfast` adds `steadfast`, `pathao`, `redx` |
| `sale.order._get_regional_risk_score()` (empty base implementation, returns `None`) | any region can plug a risk/fraud check on import | `dotbd_ecommerce_fraud_bd` overrides it with `fraud_check_bd` |
| `dotbd.ecommerce.payment.map` gateway auto-match by title keyword (see 06.1), a `res.company` hook `_get_ecommerce_gateway_presets()` | propose journal/policy defaults per detected gateway | Bangladesh module adds bKash/Nagad/aamarPay/shurjoPay/SSLCommerz keywords |
| `stock.picking._get_carrier_booking_service()` (dispatches on `delivery.carrier.regional_provider`) | book a shipment with *some* provider without the core knowing which | Steadfast/Pathao/RedX |
| COD as a payment-map `policy` value (`confirm`, defined in core 06.1) | any region with cash-on-delivery uses the same policy, no BD-specific code needed | Bangladesh's courier settlement flow reuses this policy unmodified |
| phone/address normalisation via `phone_validation` + `res.country.state` (05) | already country-generic in Odoo core | Bangladesh districts (`BD-01…BD-64`) are just data, not code |

None of this is inside `dotbd_ecommerce_connector`'s import/order/webhook code —
a shop with no regional module installed behaves exactly like Emipro/VentorTech's
core: standard COD-as-policy, standard carriers, no risk score, no gateway presets.

## Module: `dotbd_ecommerce_steadfast` (Bangladesh courier + COD)

Depends: `dotbd_ecommerce_delivery`, `dotbd_ecommerce_account`,
`dbsl_steadfast_courier`. `auto_install: False` (a country pack is a deliberate
install, not automatic like the stock/account bridges).

### COD flow (uses only core extension points)

1. Order imported with gateway mapped to `policy = confirm` (COD) → confirmed, not invoiced.
2. `delivery.carrier.regional_provider = 'steadfast'` (or pathao/redx) → this module's
   `_get_carrier_booking_service()` implementation books the consignment.
3. Verified entry points in `dbsl_steadfast_courier` 19.0.1.0.0:

   | Courier | Method on `sale.order` |
   |---|---|
   | Steadfast | `create_steadfast_consignment()`; auto: `_auto_create_steadfast_consignment()` from its own `action_confirm` override (`models/sale_order_automation.py:49`, `:100`) |
   | Pathao | `action_create_pathao_consignment()` |
   | RedX | `action_create_redx_consignment()` |

   **Watch out:** `dbsl_steadfast_courier` already auto-books in `action_confirm`.
   When the connector confirms imported orders, this fires regardless of
   `backend.courier_booking`. Needs a small change in `dbsl_steadfast_courier`
   (our own module) to check a context flag, so `courier_booking = off` /
   `manual` actually suppresses it. Tracked as open question in INTEGRATION_PLAN.md §8.

4. Courier status *delivered* → invoice posted; payment registered on a
   *Courier receivable* journal (per courier) — same `account.payment.register`
   call as any other gateway (06.2), just triggered by a courier webhook instead
   of a payment gateway webhook.
5. Settlement: existing `delivery.cod.log` (`action_mark_paid` /
   `action_reconcile` in `dbsl_steadfast_courier`) moves it to the bank. Not
   connector code — reused as-is.
6. Courier status *returned/cancelled* → order cancelled in Odoo, shop status
   `cancelled` (07.3), stock returns via return picking.

Tracking back to the shop: consignment `tracking_code` →
`stock.picking.carrier_tracking_ref` → 07.2 note to the customer — the same
core tracking path every carrier uses, not a Bangladesh-specific one.

Address quality: this module runs `smart_address.py` (from
`dbsl_steadfast_courier`) on the delivery partner built in 05, before booking —
a Bangladesh-specific enrichment step, opt-in per shop.

## Module: `dotbd_ecommerce_fraud_bd` (Bangladesh risk check)

Depends: `dotbd_ecommerce_connector`, `fraud_check_bd`.

- Implements `sale.order._get_regional_risk_score()` using
  `fraud.check.service.check_phone(provider, api_key, phone)`
  (config from `res.company._get_fraud_check_config()`).
- Stores `fraud.check.record` linked to the order; shows `success_ratio` and risk level.
- Policy per shop: `risk_hold_below` (default 50 %). Below → order stays draft +
  activity *"Call customer"* + shop status `on-hold` + note. This threshold field
  lives on the *regional module's* extension of the backend, not core.
- Cache by phone for 24 h to avoid paying for repeat lookups.
- Timeout 10 s; on failure the import continues, risk shown as *unknown* — the
  core order pipeline never blocks on a regional service being down.

## Gateway presets: a per-region data file, not code

`_get_ecommerce_gateway_presets()` on `res.company` is a plain empty
dict-returning method in core. A regional module overrides it to return keyword
→ (journal type, default policy) hints that **Load Shop Settings** (06.1) uses
to pre-fill the payment-method mapping table; the user still confirms every row.

Example — `dotbd_ecommerce_payment_bd` (data-only, depends only on core +
`account`):

| Keyword in gateway title | Suggested policy |
|---|---|
| bKash, Nagad, aamarPay, shurjoPay, SSLCommerz | `confirm_invoice_paid` |
| Cash on Delivery / COD | `confirm` |

The Odoo *payment provider* modules (`dbsl_payment_bkash`, `shurjopay_odoo`, …)
are for Odoo's own website checkout; the connector only needs journal mapping,
so it does not depend on them.

## Adding a new region (the pattern, for any country)

1. Data pack: currency defaults, address/state matching (usually free — Odoo
   core already ships country states), gateway keyword presets.
2. Optional: a courier booking service implementing
   `_get_carrier_booking_service()` for that country's carriers.
3. Optional: a risk/fraud service implementing `_get_regional_risk_score()`.
4. Ship as its own module, `auto_install: False`, named
   `dotbd_ecommerce_<country_or_feature>`. Never edit core to special-case a country.

## Tests (Bangladesh module, as the reference implementation)

- COD order → confirmed, consignment created once (auto mode) or not (manual mode).
- `courier_booking = off` → no consignment is auto-created despite
  `dbsl_steadfast_courier`'s own `action_confirm` override existing.
- Risky phone (ratio 30 %) → draft + on-hold status pushed to the shop.
- Fraud API down → order imported, risk unknown, no retry storm, no core failure.
- Courier delivered → invoice + payment on the courier receivable journal.
- **Core regression:** with no regional module installed, `_get_regional_risk_score()`
  returns `None` and orders import exactly as before — a shop in any other
  country is unaffected by this file existing in the codebase.

## Skills used

`odoo-development` (extension points via empty base methods + `super()`,
`selection_add`, bridge modules with `auto_install: False`),
`api-and-interface-design` (timeouts, three outcomes, caching third-party calls,
core never depends on a regional service being reachable),
`ux-interface-design` (risk shown as a badge + one *Call customer* activity,
gateway presets are suggestions the user confirms, not silent auto-config).
