# 05 · Customers

Module: `dotbd_wordpress_connector` (+ `phone_validation` dependency).

## F-05.1 Matching without duplicates

Order of matching for an order's customer (first hit wins):

1. Binding `res.partner ↔ customer_id` (registered customer).
2. Email (`=ilike`), commercial partners only (`parent_id = False` or company).
3. Phone in E.164: `self.env['res.partner']._phone_format(number=phone,
   country=bd, force_format='E164')` (`phone_validation/models/models.py:53`),
   compared with `phone_sanitized` (stored, `phone_validation/models/mail_thread_phone.py:36`).
   Bangladeshi guest checkouts often have a phone and a fake or empty email.
4. Create.

Guests (`customer_id = 0`) never get a binding; the match is reused through email/phone.

## F-05.2 Addresses

| WooCommerce | Odoo 19 |
|---|---|
| `billing` | the partner itself (name, street, city, zip, `state_id` by code within country, `country_id`, email, phone) |
| `shipping` different from billing | child `res.partner` with `type='delivery'`, deduplicated by (street, city, phone) |
| order | `partner_invoice_id` = partner, `partner_shipping_id` = delivery child |
| `billing.company` | company partner (`is_company=True`) + person as child, if backend option *Create companies* is on (default off) |

Bangladesh states: WooCommerce uses codes `BD-01…BD-64` (districts). Match
`res.country.state.code`. When no state matches, keep the text in `city` and log
once per code rather than per order.

## F-05.3 Customer import & updates

- Import customers from `GET customers?role=all&modified_after=`.
- Update rule: fill empty fields only. Never overwrite a phone/email an Odoo user changed.
  Track `binding.external_write_date` to skip unchanged records.
- Webhook `customer.created/updated` → queue job (08).

## Views

Partner form: smart button *Shops* (bindings), shown only when count > 0.

## Tests

- Guest with phone `01712-345678` twice → one partner, `phone_sanitized = +8801712345678`.
- Different shipping address → delivery child used on the order.
- Customer changes name on the shop → existing Odoo name kept (fill-empty rule).

## Skills used

`odoo-development` (phone_validation mixin, partner address types),
`api-and-interface-design` (treat shop data as untrusted, normalise at the boundary).
