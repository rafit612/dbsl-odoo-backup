# DotBD E-commerce Connector — Coupons (Odoo 19)

WooCommerce coupons ⇄ Odoo promo codes (Sales → Discount & Loyalty), both ways.
Installs itself with `sale_loyalty`. Setting: *Sync Coupons Both Ways* on the shop.

| WooCommerce | Odoo promo code |
|---|---|
| code | rule code (with a promotion code) |
| percent | discount, percent, on the order |
| fixed_cart / fixed_product | discount, fixed amount per order (the closest Odoo equivalent) |
| minimum_amount | rule minimum purchase |
| usage_limit | limit usage / max usage |
| date_expires | end date |
| status trash / deleted | archived |

Shop → Odoo through the `coupon.created/updated/deleted` webhooks (Register
Webhooks adds them) and the scheduled sync; Odoo → shop through the sync
queue whenever a promo-code program, its rule or its reward changes.
