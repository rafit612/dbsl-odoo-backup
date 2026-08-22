# Shopify workspace

Shopify is SaaS — there is **no Shopify server to install locally**, unlike
WordPress/WooCommerce. Two ways to develop the Shopify side of the Odoo 19
connector:

## 1. A real development store (what you ship against)

1. https://partners.shopify.com → *Stores* → **Add store** → *Development store*
   (free, unlimited, cannot process real payments).
2. In the store admin: **Settings → Apps and sales channels → Develop apps →
   Create an app**.
3. **Configure Admin API scopes**: `read_products`, `read_customers`,
   `read_orders` (add the `write_*` ones when export lands).
4. **Install app** → reveal the **Admin API access token** (`shpat_…`, shown once).
5. In Odoo: *E-commerce → Shops → New*, platform **Shopify**,
   Shop URL `https://your-store.myshopify.com`, paste the token.

## 2. The offline mock (this folder)

`mock_server.py` answers the handful of Admin API routes the connector uses,
with fixture data, so the mapping code can be exercised without a store or an
internet connection.

```bash
python3 shopify/mock_server.py           # http://localhost:8095
```

Then create a Shopify backend in Odoo with:

| Field | Value |
|---|---|
| Shop URL | `http://localhost:8095` |
| Admin API Access Token | `shpat_mock_token` |
| Admin API Version | `2026-07` |

It implements `GET /admin/api/<version>/{shop,products,customers,orders}.json`,
checks the `X-Shopify-Access-Token` header, and emits `Link: rel="next"`
pagination headers so the client's cursor loop is really tested.

Edit `fixtures.json` to change what it serves.
