=================================
Bangladesh Courier Fraud Checker
=================================

Know a customer's delivery/cancellation history before you ship a COD order
==============================================================================

Cash on Delivery is the dominant payment method for e-commerce in Bangladesh, but it also
carries the highest risk of fake or never-collected orders. This module checks a customer's
phone number against their courier delivery history (Pathao, Steadfast, RedX, PaperFly,
CarryBee, ParcelDex, and others) using one of two independent fraud-check services, so staff
can decide whether to call the customer before dispatching a COD shipment.

This module never blocks order confirmation. The result is informational only.


Credits
=======

This module is a client integration for two independent third-party services. **All
fraud-check data, plans, pricing, and API access are provided by them**, not by this
module's author. A valid account and API key with one of the following is required:

* `FraudChecker.link <https://fraudchecker.link>`_
* `BD Courier <https://app.courier.com.bd>`_

Your usage of either service is subject to their own terms, pricing, and plan limits. This
module is not affiliated with, endorsed by, or sponsored by either company.


What You Get
=============

Automatic Cash on Delivery Protection
---------------------------------------

* **Automatic Check on Confirmation**: when an order is confirmed and paid (or to be paid)
  through a method flagged as Cash on Delivery, the delivery contact's phone number is
  checked automatically.
* **Smart Skip for Online Payments**: orders already paid through an online gateway skip the
  automatic check (it isn't needed), but...
* **Manual Check, Always Available**: a "Check Fraud Status" button on every quotation/order
  lets staff run the check anytime, online-paid or not.

Visibility Where You Need It
-------------------------------

* **Smart Button**: a "Fraud Checks" smart button on the order shows the count and links to
  every check performed for that order.
* **Risk Badge**: the order's current fraud risk (Low / Medium / High / No History) is shown
  right next to the customer field.
* **Chatter Logging**: every check - automatic or manual - posts a message with the risk
  level, parcel counts, and any explicit fraud reports straight into the order's chatter.
* **Dedicated Fraud Check Menu**: full history of every check ever performed, with filters by
  risk level, provider, status, automatic/manual, and customer.

Built for Real Multi-Company / Multi-Website Setups
-------------------------------------------------------

* Each **company** can use its own provider and API key.
* Each **website** can optionally override its company's settings with its own provider and
  API key, for stores that need to differ.

Clear, Honest Error Reporting
--------------------------------

If the API key is invalid, the provider's plan call limit has been exceeded, or the
connection fails, the fraud check record - and the chatter message - says exactly that,
instead of silently doing nothing or showing misleading information.


Getting Started
================

Installation
------------

1. Install the "Bangladesh Courier Fraud Checker" module from Odoo Apps.
2. Get an API key from one of the supported providers (see *Credits* above).

Setup
-----

**Step 1: Configure the provider**
  Fraud check is **ON by default** for every company and website the first time this module
  is installed or upgraded (you can turn it off per company/website at any time - see
  below; once you do, it stays off, it isn't forced back on at the next restart). You still
  need to tell it *which* provider to use and give it an API key:

  Open the **Fraud Check** app menu → **Configuration** (or **Settings → Fraud Check**):

  * Toggle "Courier Fraud Check" on/off here
  * Choose your provider: FraudChecker.link or BD Courier
  * Enter your API key
  * Click **Test Connection** to verify it

**Step 2: Cash on Delivery is set up automatically - nothing to do**
  Installing or upgrading this module automatically enables Cash on Delivery for every
  company (and therefore every website under it): Odoo's built-in manual/offline payment
  provider (normally named "Wire Transfer", no gateway needed) is renamed to "Cash on
  Delivery", flagged as a Cash on Delivery method, and enabled. This happens for every
  company in the database, and again automatically for any company added later (it
  re-applies on every install, upgrade, and server restart, and is safe to run repeatedly -
  it never touches a provider you've already configured differently).

  If you'd rather use a *different* payment provider as your Cash on Delivery method
  instead of the auto-configured one, go to **Accounting/Sales → Configuration → Payment
  Providers**, open it, and tick **"This is a Cash on Delivery method"** there instead - the
  automatic setup only acts when no provider is already flagged for that company.

**Step 3: Double-check no online gateway is also flagged "Cash on Delivery" - important**
  This flag is what decides whether an order gets checked, so getting it wrong has a direct
  cost: leaving it set on a real gateway (shurjoPay, Stripe, PayPal, ...) makes this module
  fraud-check *every* online payment too, wasting your provider's API credits on customers who
  already paid for real; leaving it set on nothing at all means genuine COD orders are never
  checked. Go to **Accounting/Sales → Configuration → Payment Providers** and check every
  provider in the list, one at a time:

  1. Open each online/gateway provider (shurjoPay, Stripe, PayPal, Razorpay, etc.) and confirm
     **"This is a Cash on Delivery method" is unticked**. Untick and save it if it isn't.
  2. Confirm **exactly one** provider - your actual Cash on Delivery / manual method - has it
     **ticked**.
  3. If you ever duplicate, recreate, or import a payment provider (including via a database
     copy or another module), re-check this flag on it; it does not get set or cleared
     automatically except by this module's own one-time Cash on Delivery setup in Step 2.

  This matters most after testing in a sandbox/dev database, where it's easy to flip this
  checkbox temporarily on the wrong provider while trying things out and forget to undo it -
  always double check it before relying on this module's automatic checks.

**Step 4 (optional): Override per website**
  For a multi-website setup that needs a different provider/key for one specific website, go
  to **Website → Configuration → Websites**, open that website, go to the **Fraud Check**
  tab, untick "Use Company Fraud Check Settings", and configure it independently.

That's it - confirming a Cash on Delivery order will now check the customer automatically.


How It Works
=============

For Staff
---------

1. **Customer places a COD order** on the website (or staff create one directly with a
   Cash on Delivery method in the backend).
2. **The fraud check runs immediately - before anyone confirms anything.** Website checkout
   orders sit as a quotation ("sent") until staff review and confirm them, so the check
   fires as soon as the Cash on Delivery transaction is placed, not later when the order
   is confirmed - by then it would be too late to inform that exact decision. (Backend
   orders confirmed directly with no separate transaction are still covered at
   confirmation time, as a fallback; either way, a given order is only ever checked once.)
3. **The result appears immediately**: a chatter message with the risk level and an
   updated "Fraud Checks" smart button on the order - visible to staff well before they
   click Confirm.
4. **Decide what to do**: a high-risk result is a cue to call the customer to confirm the
   order before dispatching it, not an automatic rejection.

For Orders Paid Online
-----------------------

The automatic check is skipped, since the payment is already confirmed. The **Check Fraud
Status** button remains available on the order if a manual check is ever wanted anyway.

For Administrators
-------------------

* **Fraud Check → Fraud Checks**: every check ever performed, with filters for risk level,
  provider, automatic vs. manual, errors, and more.
* **Settings → Sales → Fraud Check**: enable/disable, choose provider, set the API key, test
  the connection, and find links to sign up with either provider.
* **Website → Configuration → Websites → Fraud Check tab**: per-website override.


Key Features
=============

Detection
---------

* Works with FraudChecker.link or BD Courier (your choice)
* Automatic check on Cash on Delivery order confirmation
* Manual check available on any quotation or order, regardless of payment method
* Risk classification: No History / Low / Medium / High, based on the delivery success ratio
  and any explicit fraud reports the provider has on file

Visibility
----------

* Smart button + risk badge directly on the sales order
* Full per-courier breakdown (Pathao, Steadfast, RedX, PaperFly, CarryBee, ParcelDex, etc.)
* Chatter logging on every check
* Dedicated, filterable "Fraud Checks" menu

Configuration
-------------

* Per-company provider and API key
* Optional per-website override
* "Test Connection" button to verify credentials without guesswork
* Direct links to sign up / manage your plan with either provider


Frequently Asked Questions
============================

**Q: Does this block order confirmation if the customer looks risky?**
  No. The check is purely informational. Staff decide what to do with a high-risk result -
  typically, calling the customer to confirm before dispatching.

**Q: What counts as "Cash on Delivery"?**
  Any payment provider explicitly flagged "This is a Cash on Delivery method", or an order
  confirmed with no completed online payment at all.

**Q: Do I need to manually set up a Cash on Delivery payment method?**
  No. Installing or upgrading this module automatically configures one for every company
  (renaming and flagging Odoo's built-in manual provider), so it works out of the box. See
  *Setup, Step 2* above for details, including how to use a different provider instead.

**Q: An order paid through a real online gateway (shurjoPay, Stripe, ...) got fraud-checked
anyway - why, and how do I fix it?**
  This means that gateway's provider record has "This is a Cash on Delivery method" ticked by
  mistake - it's the *only* signal this module uses to decide. Go to Accounting/Sales →
  Configuration → Payment Providers, open that gateway, and untick it (then make sure your
  real COD provider, and only that one, has it ticked - see *Setup, Step 3*). This is easy to
  end up with after testing in a sandbox/dev database, where the box can get left ticked on
  the wrong provider by accident.

**Q: Is fraud check enabled by default, and can I turn it off?**
  Yes to both. It's switched on automatically for every company and website the first time
  this module is installed or upgraded. You can turn it off per company (Settings → Fraud
  Check) or per website (Website → Configuration → Websites → Fraud Check tab) at any time -
  once you do, it stays off; it won't be silently turned back on later.

**Q: I don't see the "Fraud Checks" smart button on an order - is it broken?**
  No - like Odoo's own "Invoices" and "Payment Transaction" smart buttons, it only appears
  once there's at least one fraud check on that order. Use the **Check Fraud Status** button
  in the order's header (next to Confirm) to run one manually; the smart button will appear
  right after.

**Q: What happens if the API key is wrong, or the plan limit is exceeded?**
  The fraud check record is saved with a clear error type and message (e.g. "Invalid API Key"
  or "Plan Limit Exceeded"), and the same message is posted to the order's chatter and shown
  in the notification. Nothing fails silently.

**Q: Can different companies use different providers?**
  Yes. Each company has its own enable/disable toggle, provider choice, and API key.

**Q: Can different websites (within the same company) use different providers?**
  Yes. Each website can either use its company's settings, or override them with its own
  provider and API key.

**Q: Whose data is this - does the module store fraud-check data of its own?**
  No. All fraud-check data comes from FraudChecker.link or BD Courier; this module only
  stores the result of each lookup it performs, for your own records and chatter history.


About This Module
===================

**Version**: 17.0.1.0.0

**Category**: Sales

**License**: OPL-1 (Odoo Proprietary License v1.0)

**Author**: Dot BD Solutions Limited

**Compatible With**: Odoo 17.0 Community & Enterprise

**Depends On**: ``sale``, ``payment``, ``website`` (Odoo core modules) and a valid account
with FraudChecker.link or BD Courier (see *Credits*).


Changelog
==========

Version 17.0.1.0.0 (Initial Release)
---------------------------------------

* Automatic Cash on Delivery setup on install/upgrade for every company and website
* Fraud check enabled by default for every company/website on install/upgrade (stays a
  real, persistent on/off toggle afterward)
* Automatic fraud check fires as soon as a Cash on Delivery transaction is placed at
  checkout (not only at order confirmation, which can happen much later), with a fallback
  for backend orders confirmed without a separate transaction; each order is only checked
  once
* A successfully completed online payment always takes priority over an earlier
  abandoned Cash on Delivery attempt on the same order, so switching payment methods
  mid-checkout can never trigger a check for a payment that ended up going through a
  real gateway
* Manual "Check Fraud Status" button on quotations/orders
* Smart button, risk badge, and chatter logging on sales orders
* Dedicated, filterable Fraud Check menu
* Per-company and per-website provider/API key configuration
* "Test Connection" button and direct provider sign-up links
* Clear error reporting for invalid keys and exceeded plan limits
* Support for FraudChecker.link and BD Courier
