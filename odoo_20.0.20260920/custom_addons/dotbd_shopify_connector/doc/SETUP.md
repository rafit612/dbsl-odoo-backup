# Connecting a Shopify store

## 1. In Odoo: the values to copy

**Shopify Connector → Stores → New**: a name, the **Store Address** (the `xxx`
of `xxx.myshopify.com`) and the **Odoo Public URL** (Odoo's https address,
where Shopify sends webhooks). The **Shopify App Setup** tab then shows, each
with a copy button:

- **Scopes**: the permissions the connector needs, as one line.
- **App URL**: `https://<your-odoo>/odoo`.
- **Allowed Redirection URL**: `https://<your-odoo>/dotbd_shopify/oauth/callback`.

## 2. In Shopify: make the app (Dev Dashboard)

1. Shopify admin: **Settings → Apps → Develop apps**. This opens the
   **Dev Dashboard** (dev.shopify.com).
2. **Apps → Create app → Create app manually**.
3. **App name**: anything, e.g. *Odoo Connector*.
4. **App URL**: paste it from Odoo. Untick **Embed app in Shopify admin**:
   opening the app from Shopify then opens Odoo.
5. **Allowed redirection URL(s)**: paste it from Odoo.
6. **Scopes**: paste them from Odoo. **Webhooks API version**: 2026-10.
7. **Create app** (the first version is released), then install the app on the
   store; **Overview → Credentials** shows the **Client ID** and **Client secret**.

An app made earlier, or a changed Odoo address: **Versions → Create version**,
paste the same values, **Release**.

Webhooks need nothing in Shopify: **Run Automatic Setup** registers them at the
Odoo Public URL.

## 3. Back in Odoo: connect

- **Connection**: *App in my organization* (paste Client ID and secret), or
  *Install the app (OAuth)* for a merchant in another organization.
- **Test Connection**, then **Run Automatic Setup** (locations, markets,
  payment gateways, webhooks, scheduled sync).

## Notes

- A scope added later: release a new app version, approve it on the store;
  the `app/scopes_update` webhook makes Odoo fetch a new token.
- Payouts exist only with Shopify Payments; development stores have the test
  gateway only, so **Import Payouts** says there is no Shopify Payments account.
- **Refund the Payment on Cancel** (Orders tab, off by default): cancelling in
  Odoo cancels on Shopify; with it ticked Shopify also refunds the payment.
- **Refund the Money on Shopify** (Accounting tab): a credit note becomes a
  Shopify refund; ticked, the money goes back through the gateway of the
  original payment (test orders created by the API cannot be refunded through
  the Bogus gateway: Shopify reports the gateway error).
- With the WordPress connector also installed, `dotbd_ecommerce_hub` relays
  changes between the two shops (Settings → Sales → Online Shops).
