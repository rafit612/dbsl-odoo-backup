# Connecting a Shopify store

## 1. Make the app (Shopify Dev Dashboard)

1. In the Shopify admin: **Settings → Apps → Develop apps**. This opens the
   **Dev Dashboard** (dev.shopify.com).
2. **Apps → Create app → Create app manually**.
3. **App name**: anything, e.g. *Odoo Connector*.
4. **App URL**: leave Shopify's placeholder `https://example.com`. The
   connector never opens the app inside Shopify, so this URL is not used.
5. **Allowed redirection URL(s)**: only for the *Install the app (OAuth)*
   mode: `https://<your-odoo>/dotbd_shopify/oauth/callback`.
6. **Scopes** (paste as one line):

   ```
   write_products,write_inventory,read_locations,write_orders,write_order_edits,write_draft_orders,write_customers,write_fulfillments,write_assigned_fulfillment_orders,write_merchant_managed_fulfillment_orders,read_shipping,write_returns,read_markets,write_publications,read_discounts,write_translations,read_locales,write_companies,read_shopify_payments_payouts,read_shopify_payments_accounts
   ```

7. **Webhooks API version**: 2026-10. **Create app**, then release the version.
8. Install the app on the store; the app's **Overview → Credentials** shows the
   **Client ID** and **Client secret**.

## 2. Connect Odoo

**Shopify Connector → Stores → New**:

- **Store Address**: the `xxx` of `xxx.myshopify.com`.
- **Connection**: *App in my organization* (paste Client ID and secret), or
  *Install the app (OAuth)* for a merchant in another organization.
- **Odoo Public URL**: Odoo's https address, where Shopify sends webhooks.

Then **Test Connection** and **Run Automatic Setup** (locations, markets,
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
