<!-- source: https://docs.vapi.ai/billing/manage-billing-and-credits.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Manage billing and credits

> Manage billing in the Vapi Dashboard: add a payment method, buy Vapi credits, configure auto-reload, and download statements and invoices.

> **Note**
>
> If your Dashboard shows **Settings → Billing & Add-Ons** instead of **Billing & Payment**, see [Manage pay-as-you-go billing and credits](/billing/manage-pay-as-you-go-billing).

Vapi credits are prepaid funds in US dollars held by a subscription and used to cover its usage-based charges. This guide shows you how to add a payment method, fund the subscription, keep its balance funded automatically, and download billing records.

## Prerequisites

* An **Admin** role in the organization.

## How credits work

Credits cover usage-based costs:

* The per-minute Vapi hosting fee draws down your balance as calls run.
* Model, voice, transcriber, and telephony costs also draw down your balance.

The Dashboard shows how Success Package and add-on fees are charged before you confirm a purchase. If the subscription's credit balance reaches \$0 and auto-reload is off, Vapi freezes the subscription. You cannot start new calls or other billable usage until you purchase more credits.

## Add or update a payment method

The subscription's default card is used for credit purchases, auto-reload, and any recurring charges shown in the Dashboard. Add a card before you buy credits or turn on auto-reload.

#### Open the Billing page

Sign in to the [Vapi Dashboard](https://dashboard.vapi.ai), make sure the [correct organization](/billing/manage-organizations-and-capacity#switch-organizations) is selected, and open **Billing**.

![Billing and payment page with the Payments tab selected, payment method status, and auto-reload status](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/c7945677f6129d07b3d99c263f0d4fdd8b88f17918c1e041a554f93cc6969572/static/images/billing/billing-payments-overview.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095306Z&X-Amz-Expires=604800&X-Amz-Signature=0b23513e9ecc943533b52a892c4684a07b165336f9f8895546d4ec83c7c34c5b&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Manage payment methods

Select **Manage payment** to open your saved cards. Add a new card, or select an existing card to set it as the default.

![Manage payment methods dialog with card details and auto-reload controls](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/176ce3320a197084569a5b9a2027e1200e453600d15524ca49033103d0ef86ed/static/images/billing/billing-add-payment-method.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095306Z&X-Amz-Expires=604800&X-Amz-Signature=c50746036ae0d5ccdcfdc469d19e630dba440905f560e6a861cbdf7383d7c135&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Save the card

Enter the card details and confirm.

## Buy credits

Buy credits to fund the subscription associated with your selected organization. Credits are added to that subscription, so confirm you are on the [right organization](/billing/manage-organizations-and-capacity#switch-organizations) first.

#### Open Buy credits

On the **Billing** page, select **Buy credits**.

#### Choose an amount

Select a preset amount or enter a custom amount. A minimum purchase applies.

#### Confirm the purchase

If you have a saved card, confirm to charge it. If you do not, enter card details first. Complete any verification your card issuer requests.

#### Verify the balance

A successful purchase increases your credit balance and appears as **Finalized** in your purchase history.

## Set up auto-reload

Auto-reload keeps your subscription funded so usage is not interrupted. When the subscription's credit balance reaches a threshold you set, Vapi automatically purchases the top-up amount you choose.

#### Open auto-reload settings

On the **Billing** page, open the auto-reload control.

#### Set the top-up and threshold

Turn on auto-reload, enter the amount to add each time, and enter the balance that should trigger a top-up.

#### Save

Save your changes and confirm. If your current balance is already at or below the threshold, saving charges your default card immediately.

> **Note**
>
> With auto-reload off, usage can be interrupted when credits run out. Turn on auto-reload to keep the balance funded.

## Download statements and invoices

Download a statement or an invoice from your billing history for your records or accounting.

#### Download a statement

Open the **Payments** view and select **Download latest statement**. To download a different period, choose the month first.

#### Download an invoice

Select an eligible payment, then select **Download invoice (PDF)** and enter the requested invoice details.

## Related

#### [Pricing and Success Packages](/billing/pricing-and-success-packages)

Understand Usage only, optional Success Packages, and add-ons.

#### [Manage Success Packages and add-ons](/billing/manage-packages-and-add-ons)

Change your Success Package and buy capacity or compliance add-ons.

#### [Vapi pricing](https://vapi.ai/pricing)

See current credit and per-minute rates on the official pricing page.
