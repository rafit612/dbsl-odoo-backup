<!-- source: https://docs.vapi.ai/billing/manage-pay-as-you-go-billing.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Manage pay-as-you-go billing and credits

> Manage pay-as-you-go billing in the Vapi Dashboard: add a payment method, buy credits, configure auto reload, and download PDF statements and invoices.

> **Note**
>
> This page applies to accounts on the legacy pay-as-you-go model whose Dashboard shows **Settings → Billing & Add-Ons**. Each organization in this model has its own subscription. If your Dashboard shows **Billing & Payment** with a **Packages & add-ons** tab, see [Manage billing and credits](/billing/manage-billing-and-credits) instead.

This guide shows you how to set up billing for a pay-as-you-go subscription. By the end, you can fund the subscription and configure automatic credit purchases.

## Prerequisites

* An **Admin** role in the organization.

## Steps

#### Open the Billing page

Sign in to the [Vapi Dashboard](https://dashboard.vapi.ai), select the organization you want to fund, open **Settings**, then select **Billing & Add-Ons**.

![Billing & Add-Ons selected in the Dashboard Settings navigation](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/f0053528cf5f44051765d2948bba53264e634396817eb0e7e282a4c78e6afb73/static/images/billing/billing-navigation.jpg?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095307Z&X-Amz-Expires=604800&X-Amz-Signature=feb4dbf89942e27ebfc53a44b31f8d8b537bd22ec46f60b867f8724f9156db9c&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Add a payment method

In **Payment method**, enter the billing email and card details. Select the checkmark beside each field to save it.

To replace a saved card, select the pencil beside **Payment method**, enter the new card details, then select the checkmark.

![Full Payment method block with the billing email blurred, card field, and auto reload controls](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/a8a7c287e0bdaefdc951570bc5dad8005ecc243d0badbdb3f0ea5ca8e8dedd18/static/images/billing/billing-payment-method.jpg?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095307Z&X-Amz-Expires=604800&X-Amz-Signature=a50cc27a709c0bfe3e798abcb8761831a2091e38ff3c3702a666f15bca913220&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Buy credits

At the top of the Billing page, select **Buy credits**. In **Purchase Vapi credits**, enter at least the minimum amount in **Amount to purchase**, then select **Purchase**.

Complete any verification requested by the card issuer. A successful purchase increases the credit balance and appears as **Finalized** in **Credit purchase history**.

![Purchase Vapi credits dialog with the amount to purchase field](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/da29cb37e527b8c3a29e288cca93c81626b7f8fee26dcd9d8e2662c851301e19/static/images/billing/billing-purchase-credits.jpg?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095307Z&X-Amz-Expires=604800&X-Amz-Signature=1d31af9aeac86fb41334d8924ae8a79134e5acebe83ae72aff39730345b4fb75&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Optional: Configure auto reload

In **Payment method**, turn on **Enable auto reload**. Enter at least the minimum amount in **Amount to reload**, then enter the balance that should trigger the purchase in **When threshold reaches**.

Select **Save changes**, review the confirmation, then select **Confirm**. If the current balance is at or below the threshold, saving the auto-reload settings charges the payment method immediately.

![Auto reload controls on the live Billing page](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/c581e271fbbceb46b883ebeeaa59d5f9e4b364e3835c6caf4133a6779763619c/static/images/billing/billing-auto-reload.jpg?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095307Z&X-Amz-Expires=604800&X-Amz-Signature=706ef8353bfcee770932ab234fe04383fc62ea7f59d67c9c3fbd50392462cf0e&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Verify the billing setup

Confirm that the page shows the saved payment method, updated credit balance, and auto reload settings. Check **Credit purchase history** for a **Finalized** payment.

## Download billing records

Select **Download monthly statement** in **Credit purchase history** to create a statement for a selected month.

To download an invoice for an eligible payment, select the payment, then select **Download invoice (PDF)**. Enter the requested invoice information and select **Confirm**.

## Related

#### [Troubleshoot call errors](/calls/troubleshoot-call-errors)

Resolve calls blocked by an insufficient credit balance or frozen subscription.
