# AGENTS.md — fraud_check_bd (Odoo 19)
Bangladesh Courier Fraud Checker — checks a customer's courier delivery /
cancellation history (Pathao, Steadfast, RedX…) via FraudChecker.link or BD
Courier before confirming COD orders. **9.99 USD** (an API subscription with the provider is additionally required). Version 19.1.0.0.
Deps: sale_management, payment, payment_custom, website. Author Dot BD
Solutions Limited, OPL-1.

Key flows: payment.transaction._set_pending → auto check on COD placement
(kwargs-safe for 19's keyword-only signature); sale.order._run_fraud_check /
action_check_fraud_status; per-company/-website provider+API key config;
fraud.check.record history model with courier breakdown lines.

Odoo 19 port notes (on top of the 18 changes): search-view <group> lost the
string/expand attributes (plain <group> now); act_window target='inline'
removed → 'current'.
Branding assets: Pillow-generated icon.png + banner.png (shield/check theme);
index.html rewritten per ODOO_APP_STORE_HTML_GUIDE.md (fragment only, hex
colors, FA icons, mailto-only links) with a "Why free?" API-subscription note.

Test loop: fresh scratch db -i fraud_check_bd; shell: company
_get_fraud_check_config(), create fraud.check.record, sale.order hooks
present; boot /web/login 200. Real API calls need a provider API key.
