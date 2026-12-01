"""Odoo Apps Store pages (static/description/index.html) for the WordPress and
Shopify connectors, their add-on modules and the hub, for Odoo 18 / 19 / 20.

    python3 store_page.py IMAGES_DIR      # IMAGES_DIR from store_images.py

Layout and inline styles follow the ZKTeco + Hikvision page (dbsl_store) and
~/Downloads/odoo/ODOO_APP_STORE_HTML_GUIDE.md: a fragment, hex colours only, no
emoji (HTML entities), Font Awesome 4 icons, Bootstrap grid classes.
"""
import ast
import os
import re
import shutil
import sys

BASE = '/home/odoo-dbsl/Downloads/odoo'
TREES = {18: BASE + '/odoo_18.0.20260626/custom_addons', 19: BASE + '/odoo_19.0.20260626/custom_addons',
         20: BASE + '/odoo_20.0.20260920/custom_addons'}
LOGO = '/home/odoo-dbsl/dbsl_store/dotbd_hr_zkteco_hikvision/static/description/dotbd_solutions_logo.png'
MAIL = 'rafit@dotbdsolutions.com'

INK, BODY, MUTED, LINE, SOFT = '#14233b', '#334155', '#526176', '#e2e8f0', '#f8fafc'

PRICES = {'dotbd_wordpress_connector': 39.99, 'dotbd_shopify_connector': 59.99}

FAMILY = {
    'wordpress': {
        'module': 'dotbd_wordpress_connector', 'accent': '#1d5f8a', 'tint': '#e5f0f7',
        'playlist': 'PLcwMcQgA0Y3A', 'shop': 'WooCommerce',
        'title': 'WordPress WooCommerce Connector: Products, Stock, Orders, Invoices, Refunds &amp; Net Profit',
        'lead': 'Connect any number of WooCommerce shops to Odoo %(v)s. Products, prices, stock, customers, orders, '
                'coupons, taxes, refunds and shipping stay in step both ways, in real time.',
        'bullets': ['Products with variants, images, categories and tags, <strong>both ways</strong>',
                    'Orders with coupons, shipping, fees and taxes, invoiced and paid by themselves',
                    'Stock and prices pushed to the shop the moment they change in Odoo',
                    'Many shops, many companies, one Odoo. Nothing is lost when Odoo is down'],
    },
    'shopify': {
        'module': 'dotbd_shopify_connector', 'accent': '#2f6f3e', 'tint': '#e6f2e9',
        'playlist': 'PLbAFWgNJ2Mg0', 'shop': 'Shopify',
        'title': 'Shopify Connector: Products, Stock, Orders, Fulfilment, Returns, Refunds, Payouts &amp; Markets',
        'lead': 'Connect your Shopify stores to Odoo %(v)s over the GraphQL Admin API. Products, stock, orders, '
                'customers, fulfilment, returns, refunds, payouts, markets and translations, both ways, in real time.',
        'bullets': ['Products, variants, metafields and translations, <strong>both ways</strong>',
                    'Orders with discounts and shipping; fulfilment, returns and cancels go back to Shopify',
                    'Stock per Shopify location; credit notes become Shopify refunds; payouts become bank entries',
                    'Setup in minutes: scopes and URLs to copy, one-click Automatic Setup'],
    },
}


# ------------------------------------------------------------------ helpers --
def eyebrow(text, accent):
    return ('<p style="font-size:12px; font-weight:700; letter-spacing:1.2px; color:%s; text-transform:uppercase; '
            'margin:0 0 6px;">%s</p>' % (accent, text))


def heading(anchor, kicker, title, accent, intro=''):
    html = '<div id="%s" style="margin:44px 0 16px;">%s<h2 style="font-size:28px; line-height:1.3; font-weight:700; ' \
           'color:%s; margin:0 0 8px;">%s</h2>' % (anchor, eyebrow(kicker, accent), INK, title)
    if intro:
        html += '<p style="font-size:16px; color:%s; margin:0;">%s</p>' % (MUTED, intro)
    return html + '</div>'


def check_list(items, accent):
    return '<ul style="font-size:16px; line-height:1.6; color:%s; margin:0 0 18px; padding:0;">%s</ul>' % (BODY, ''.join(
        '<li style="margin:0 0 9px; padding-left:28px; position:relative; list-style:none;"><i class="fa fa-check-circle" '
        'style="color:%s; position:absolute; left:0; top:3px;"></i>%s</li>' % (accent, item) for item in items))


def cards(items, accent, tint, cols=4):
    width = {3: 'col-12 col-md-6 col-lg-4', 4: 'col-12 col-md-6 col-lg-3'}[cols]
    out = '<div class="row" style="margin:0 -10px;">'
    for icon, title, text in items:
        out += ('<div class="%s" style="padding:0 10px; margin-bottom:20px; min-width:0;"><div style="height:100%%; '
                'padding:22px; background-color:#ffffff; border:1px solid %s; border-top:3px solid %s; border-radius:10px;">'
                '<div class="text-center" style="width:46px; height:46px; line-height:46px; border-radius:10px; '
                'background-color:%s; margin:0 0 14px;"><i class="fa %s" style="color:%s; font-size:20px; '
                'vertical-align:middle;"></i></div><h3 style="font-size:17px; line-height:1.4; font-weight:700; color:%s; '
                'margin:0 0 8px;">%s</h3><p style="font-size:14px; line-height:1.6; color:%s; margin:0;">%s</p></div></div>'
                % (width, LINE, accent, tint, icon, accent, INK, title, MUTED, text))
    return out + '</div>'


def steps(items, accent):
    out = '<div class="row" style="margin:0 -10px;">'
    for n, (title, text) in enumerate(items, 1):
        out += ('<div class="col-12 col-md-4" style="padding:0 10px; margin-bottom:20px; min-width:0;"><div style="height:100%%; '
                'padding:22px; background-color:%s; border:1px solid %s; border-radius:10px;"><div class="text-center" '
                'style="width:38px; height:38px; line-height:38px; border-radius:50%%; background-color:%s; color:#ffffff; '
                'font-weight:700; font-size:17px; margin:0 0 12px;">%d</div><h3 style="font-size:17px; font-weight:700; '
                'color:%s; margin:0 0 8px;">%s</h3><p style="font-size:14px; line-height:1.6; color:%s; margin:0;">%s</p>'
                '</div></div>' % (SOFT, LINE, accent, n, INK, title, MUTED, text))
    return out + '</div>'


def feature_groups(groups, accent):
    out = '<div class="row" style="margin:0 -10px;">'
    for icon, title, items in groups:
        out += ('<div class="col-12 col-md-6 col-lg-4" style="padding:0 10px; margin-bottom:20px; min-width:0;">'
                '<div style="height:100%%; padding:20px 22px; background-color:#ffffff; border:1px solid %s; '
                'border-radius:10px;"><h3 style="font-size:17px; font-weight:700; color:%s; margin:0 0 12px;">'
                '<i class="fa %s" style="color:%s; margin-right:8px;"></i>%s</h3><ul style="padding:0; margin:0;">%s</ul>'
                '</div></div>' % (LINE, INK, icon, accent, title, ''.join(
                    '<li style="font-size:14px; line-height:1.55; color:%s; margin:0 0 7px; padding-left:20px; '
                    'position:relative; list-style:none;"><span style="color:%s; position:absolute; left:0; top:0; '
                    'font-weight:700;">&#10003;</span>%s</li>' % (BODY, accent, item) for item in items)))
    return out + '</div>'


def shot(src, title, text, accent):
    return ('<div style="margin:0 0 34px;"><h3 style="font-size:19px; line-height:1.4; font-weight:700; color:%s; '
            'margin:0 0 6px;"><span style="color:%s;">&#9679;</span> %s</h3><p style="font-size:15px; color:%s; '
            'margin:0 0 12px;">%s</p><div style="border:1px solid #cbd5e1; border-radius:10px; overflow:hidden; '
            'background-color:#ffffff;"><img src="%s" alt="%s" class="img-fluid" style="width:100%%; height:auto; '
            'display:block;"></div></div>' % (INK, accent, title, MUTED, text, src, title))


def faq(items, accent):
    out = ''
    for q, a in items:
        out += ('<div style="background-color:#ffffff; border:1px solid #dce4ed; border-left:3px solid %s; '
                'border-radius:10px; padding:18px 22px; margin-bottom:14px;"><h3 style="font-size:17px; line-height:1.4; '
                'font-weight:700; color:#17253b; margin:0 0 8px;">%s</h3><p style="font-size:15px; color:%s; margin:0;">'
                '%s</p></div>' % (accent, q, MUTED, a))
    return out


def video(playlist, title):
    url = '//www.youtube.com/embed/videoseries?list=%s&amp;rel=0&amp;modestbranding=1' % playlist
    return ('<div style="margin:0 0 22px;"><div class="media_iframe_video" data-oe-expression="%s" '
            'style="border-radius:12px; overflow:hidden;"><div class="css_editable_mode_display"></div>'
            '<div class="media_iframe_video_size"></div><iframe src="%s" frameborder="0" allowfullscreen="allowfullscreen" '
            'title="%s"></iframe></div><p style="font-size:13px; color:%s; text-align:center; margin:8px 0 0;">'
            'Every feature recorded live, step by step. Full playlist on YouTube: '
            'youtube.com/playlist?list=%s</p></div>' % (url, url, title, MUTED, playlist))


def details(rows, accent):
    return ('<div style="padding:22px; background-color:%s; border:1px solid %s; border-top:3px solid %s; '
            'border-radius:10px;"><p style="font-size:12px; font-weight:700; letter-spacing:1px; color:%s; margin:0 0 14px;">'
            'MODULE DETAILS</p>%s</div>' % (SOFT, LINE, accent, MUTED, ''.join(
                '<p style="font-size:14px; margin:0 0 9px; color:%s;">%s <strong style="color:#17253b; margin-left:8px;">'
                '%s</strong></p>' % (MUTED, k, v) for k, v in rows)))


def support(accent, subject):
    return ('<div id="support" style="padding:26px; margin-top:40px; background-color:#f3f6fa; border:1px solid #dce4ed; '
            'border-radius:12px;"><p style="font-size:12px; letter-spacing:1px; color:%s; font-weight:700; margin:0 0 8px;">'
            'DOT BD SOLUTIONS &#183; ODOO READY PARTNER</p><h2 style="font-size:24px; line-height:1.3; color:#17253b; '
            'font-weight:700; margin:0 0 8px;">Questions before you buy?</h2><p style="font-size:15px; color:%s; '
            'margin:0 0 14px;">Tell us your shop, your Odoo version and what you need synced. We usually answer the same '
            'day, and we install and configure it for you if you like.</p><a href="mailto:%s?subject=%s" '
            'style="display:inline-block; padding:11px 16px; margin:0 8px 8px 0; background-color:%s; color:#ffffff; '
            'border-radius:6px; font-size:14px; font-weight:700; text-decoration:none;">%s</a><span style="display:inline-block; '
            'padding:10px 15px; margin:0 0 8px; color:%s; border:1px solid #ccd7e4; border-radius:6px; font-size:14px; '
            'font-weight:700;">WhatsApp +880 1810-025181</span><p style="font-size:13px; color:%s; margin:10px 0 0;">'
            'www.dotbdsolutions.com &#183; learn.dotbdsolutions.com &#183; youtube.com/@DotBdSolutionsLimited</p></div>'
            '<div style="margin-top:28px; padding-top:18px; border-top:1px solid %s;"><img src="dotbd_solutions_logo.png" '
            'alt="Dot BD Solutions" class="img-fluid" style="max-width:110px; height:auto; margin:0 0 10px;">'
            '<p style="font-size:14px; color:%s; margin:0;"><strong style="color:#24344b;">Dot BD Solutions Limited</strong> '
            '&#183; Licensed under OPL-1</p></div>'
            % (accent, MUTED, MAIL, subject.replace(' ', '%20'), accent, MAIL, accent, MUTED, LINE, MUTED))


def wrap(body):
    return ('<section class="container" style="max-width:1140px; padding:24px 16px 40px; box-sizing:border-box; '
            'font-family:Arial,Helvetica,sans-serif; color:%s; line-height:1.7; overflow-wrap:anywhere;">\n%s\n</section>\n'
            % (BODY, body))


def button(href, text, accent, solid=True):
    if solid:
        return ('<a href="%s" style="display:inline-block; background-color:%s; color:#ffffff; padding:11px 18px; '
                'margin:0 8px 8px 0; border-radius:6px; font-size:14px; font-weight:700; text-decoration:none;">%s</a>'
                % (href, accent, text))
    return ('<a href="%s" style="display:inline-block; color:%s; padding:10px 17px; margin:0 0 8px; border:1px solid #ccd7e4; '
            'border-radius:6px; font-size:14px; font-weight:700; text-decoration:none;">%s</a>' % (href, accent, text))


# ----------------------------------------------------------------- content --
def wordpress_content(v):
    a, t = FAMILY['wordpress']['accent'], FAMILY['wordpress']['tint']
    why = [
        ('fa-exchange', 'Both ways, in real time', 'WooCommerce webhooks bring changes into Odoo within seconds; '
         'Odoo changes go to the shop by themselves through a queue.'),
        ('fa-shield', 'No order lost', 'Odoo down or the shop offline? Every change waits in the queue and is retried. '
         'Webhooks are signed (HMAC-SHA256) and checked.'),
        ('fa-building', 'Many shops, many companies', 'One Odoo for all your WooCommerce shops. Each shop works in '
         'its own company, warehouse, pricelist and journals.'),
        ('fa-calculator', 'Accounting done for you', 'Tax and payment-gateway mapping, automatic invoice and payment, '
         'refunds as credit notes, and net profit per shop.'),
        ('fa-cubes', 'Stock and prices pushed', 'Free, on-hand or forecast quantity per warehouse, with a buffer; prices '
         'from any pricelist. Batched, 100 products a call.'),
        ('fa-tags', 'Coupons, shipping, kits', 'WooCommerce coupons become Odoo promotions, shipping methods map to '
         'carriers, and kit products follow their components.'),
        ('fa-line-chart', 'Upsell and cross-sell', 'Offers set in Odoo appear on the shop, and the sales they bring are '
         'reported per offer.'),
        ('fa-money', 'One low price', 'Every add-on below is included and installs by itself. One-time payment, no yearly fee.'),
    ]
    setup = [('Install in Odoo', 'Install <strong>WordPress Connector</strong>. Stock, accounting, coupons, shipping and '
              'kit add-ons install by themselves for the apps you use.'),
             ('Connect the shop', 'In WooCommerce make a REST API key (Read/Write). In Odoo add the shop: URL, key and '
              'secret. Test Connection.'),
             ('Run Automatic Setup', 'One click: webhooks on the shop, the first import of products, customers and orders, '
              'and the scheduled sync.')]
    groups = [
        ('fa-shopping-bag', 'Products', ['Import and export, both ways', 'Variable products and variations as Odoo variants',
                                         'Images, categories, tags, SKU, barcode, weight', 'Draft or Publish on export, '
                                         'unpublish and delete', 'Product metadata mapped to Odoo fields',
                                         'Exclude a product from the sync']),
        ('fa-file-text-o', 'Orders', ['Shop orders into Odoo sales orders', 'Coupons, shipping and fee lines, taxes per line',
                                      'Status mapping, cancel both ways', 'Total-mismatch guard on every order',
                                      'Import by date or by order number', 'Order notes back to the shop']),
        ('fa-users', 'Customers', ['Matched by e-mail, then phone', 'Billing, shipping and delivery addresses',
                                   'Companies, VAT numbers, customer roles', 'Role-based pricelists',
                                   'New Odoo customers sent to the shop']),
        ('fa-cubes', 'Stock &amp; prices', ['Free, on-hand or forecast quantity', 'Per company warehouses, with a buffer',
                                            'Real-time push after each stock move', 'Prices from a pricelist',
                                            'Ship-from warehouse per country or ZIP']),
        ('fa-calculator', 'Accounting', ['Tax mapping per WooCommerce rate', 'Payment gateway to journal mapping',
                                         'Confirm, invoice and register payment by itself', 'Refunds both ways as credit notes',
                                         'Fiscal positions, analytic account per shop', 'Net profit by shop report']),
        ('fa-truck', 'Shipping, coupons, kits', ['Shipping methods to Odoo carriers', 'Tracking numbers back to the shop',
                                                 'Coupons and Odoo promotion codes, both ways',
                                                 'Kit products (bill of materials) and their stock',
                                                 'Upsell and cross-sell offers']),
        ('fa-refresh', 'Reliability', ['Signed webhooks for every topic', 'Queue with retries and an activity on failure',
                                       'Webhook health check, scheduled catch-up sync', 'Sync log for every run',
                                       'Echo guard: no ping-pong between Odoo and the shop']),
        ('fa-building-o', 'Multi-company', ['Every shop action runs in the shop\'s company',
                                            'New products only to their company\'s shops', 'Separate stock, journals and taxes',
                                            'Any number of shops']),
        ('fa-wordpress', 'WordPress plugin (free)', ['Optional companion plugin, in the module: '
                                                     'static/wordpress_plugin/dbsl-odoo-connector.zip',
                                                     'Shop-side "odoo-sync" log', 'Upsells on block themes',
                                                     'Default status for new products from Odoo']),
    ]
    shots = [
        ('screenshots/02_shop_form.jpg', 'The shop in Odoo', 'Shop URL and REST keys, what to sync, Odoo defaults and the '
         'ship-from rules. The buttons run every import and push by hand when you want.'),
        ('screenshots/03_orders.jpg', 'Shop orders in Odoo', 'Each WooCommerce order arrives by webhook within seconds, '
         'confirmed, invoiced and paid by itself when the shop says it is paid.'),
        ('screenshots/05_product_variants.jpg', 'Products with their shop tab', 'Variants, prices, stock and the shop '
         'binding; buttons to update, publish, unpublish or delete on the shop.'),
        ('screenshots/06_bindings.jpg', 'Every record and its shop ID', 'Products, attributes, customers, coupons and '
         'orders, with the direction and the time of the last sync.'),
        ('screenshots/07_sync_logs.jpg', 'Sync logs', 'Every run: what was read, created, updated or skipped, and how long it took.'),
        ('screenshots/08_queue.jpg', 'Sync queue', 'Waiting, done and failed jobs. Failed ones are retried, then an activity '
         'tells the person in charge.'),
        ('screenshots/09_webhooks.jpg', 'Webhooks', 'Created on the shop by Automatic Setup, one per topic. Pause or '
         'activate each one.'),
        ('screenshots/10_profit.jpg', 'Net profit by shop', 'Revenue, cost of goods and shop expenses per shop and per '
         'month, as a pivot or a graph.'),
        ('screenshots/14_woo_orders.jpg', 'The same orders in WooCommerce', 'Statuses, notes and refunds made in Odoo '
         'show on the shop.'),
        ('screenshots/15_woo_plugin_settings.jpg', 'The free WordPress plugin', 'Optional: a shop-side sync log, upsells '
         'on block themes and the status of new products sent from Odoo.'),
    ]
    faqs = [
        ('Which WordPress and WooCommerce versions?', 'Any WooCommerce with the REST API v3 (WooCommerce 3.5 or later). '
         'Tested live with WordPress 7.1 and WooCommerce 11.3.'),
        ('Do I need the WordPress plugin?', 'No. The connector uses WooCommerce\'s own REST API and webhooks. The free '
         'plugin, shipped inside the module, only adds a shop-side log, upsells on block themes and a default status '
         'for products sent from Odoo.'),
        ('What happens when Odoo is offline?', 'WooCommerce keeps the webhook deliveries and the scheduled sync picks up '
         'everything changed since the last run, so no order is lost. Odoo-side changes wait in the queue.'),
        ('Can I connect several shops?', 'Yes, as many as you like, in one company or each in its own company with its '
         'own warehouse, pricelist and journals.'),
        ('Community or Enterprise?', 'Both. Odoo %d Community and Enterprise, on-premise and Odoo.sh.' % v),
        ('Is there a yearly fee?', 'No. One payment, the add-on modules included, free updates for this Odoo version.'),
        ('I also sell on Shopify.', 'Add our Shopify Connector and the free Online Shops Hub: a change made on one shop then '
         'reaches the other through Odoo.'),
    ]
    return why, setup, groups, shots, faqs


def shopify_content(v):
    why = [
        ('fa-exchange', 'Both ways, in real time', 'Shopify webhooks bring changes into Odoo within seconds; Odoo changes '
         'go to Shopify by themselves through a queue.'),
        ('fa-magic', 'Setup in minutes', 'Odoo shows the scopes and URLs to paste into Shopify\'s Dev Dashboard. '
         'Automatic Setup loads locations, markets, gateways and webhooks in one click.'),
        ('fa-truck', 'Fulfilment and returns', 'Ship in Odoo with a tracking number: fulfilled on Shopify. Returns, '
         'cancels and order edits go both ways.'),
        ('fa-calculator', 'Accounting done for you', 'Tax and gateway mapping, invoices, credit notes as Shopify refunds, '
         'Shopify Payments payouts as bank entries, net profit per store.'),
        ('fa-globe', 'Markets and languages', 'Market catalogs priced from Odoo pricelists; product translations both ways.'),
        ('fa-briefcase', 'B2B and CRM', 'Shopify companies and locations, customer segments, abandoned checkouts as CRM leads.'),
        ('fa-shield', 'Nothing lost', 'Signed webhooks (HMAC), a queue with retries, idempotent mutations, a log for every run.'),
        ('fa-money', 'One low price', 'Stock, accounting, CRM and kit add-ons included; they install by themselves. '
         'One-time payment.'),
    ]
    setup = [('Install in Odoo', 'Install <strong>Shopify Connector</strong>, add a store. The <strong>Shopify App '
              'Setup</strong> tab shows the scopes, App URL and redirect URL, each with a copy button.'),
             ('Make the app in Shopify', 'Settings &rarr; Apps &rarr; Develop apps &rarr; Dev Dashboard: create the app, '
              'paste the three values, install it, copy the Client ID and secret into Odoo.'),
             ('Run Automatic Setup', 'Test Connection, then one click: locations, markets, payment gateways, webhooks and '
              'the scheduled sync.')]
    groups = [
        ('fa-shopping-bag', 'Products', ['Import and export, both ways', 'Options and variants, SKU, barcode, weight',
                                         'Images, vendor, product type, tags, SEO', 'New Odoo products arrive as Draft',
                                         'Metafields mapped to Odoo fields', 'Exclude a product from the sync']),
        ('fa-file-text-o', 'Orders', ['Orders with discounts, shipping and taxes', 'Filters: payment, fulfilment, POS, test',
                                      'Shop or customer currency', 'Cancel both ways (refund optional)',
                                      'Order edits in Odoo sent to Shopify', 'Import by ID or by date']),
        ('fa-users', 'Customers &amp; B2B', ['Matched by e-mail, then phone', 'Addresses, tags, marketing consent',
                                             'New Odoo customers sent to Shopify', 'Companies and company locations',
                                             'Customer segments', 'Abandoned checkouts as CRM leads']),
        ('fa-cubes', 'Stock &amp; fulfilment', ['Shopify locations to Odoo warehouses', 'Real-time stock per location',
                                                'Fulfilment with carrier and tracking', 'Shopify fulfilments validate Odoo '
                                                'deliveries', 'Returns both ways, with the reason']),
        ('fa-calculator', 'Accounting', ['Shopify taxes mapped to Odoo taxes', 'Gateways mapped to journals',
                                         'Invoices and payments by themselves', 'Credit notes as Shopify refunds',
                                         'Payouts with fees as bank entries', 'Net profit by store and channel']),
        ('fa-globe', 'Markets &amp; content', ['Markets and catalogs loaded', 'Catalog prices from Odoo pricelists',
                                               'Product translations both ways', 'Bundles as Odoo kits',
                                               'Metafield mapping']),
        ('fa-refresh', 'Reliability', ['GraphQL Admin API 2026-10', 'Signed webhooks, paused or active per topic',
                                       'Queue with retries and an activity on failure', 'Idempotent refund, return and '
                                       'stock mutations', 'Sync log for every run']),
        ('fa-building-o', 'Multi-store', ['Any number of stores', 'Each store in its own company',
                                          'Per-store warehouses, pricelists and journals', 'Client credentials or OAuth install']),
        ('fa-cog', 'Setup', ['Scopes, App URL and redirect URL to copy', 'Odoo Public URL filled in by itself',
                             'Automatic Setup in one click', 'Token refreshed by itself']),
    ]
    shots = [
        ('screenshots/01_app_setup.jpg', 'Shopify App Setup', 'Everything Shopify asks for when you make the app: scopes, '
         'App URL and redirect URL, each with a copy button. The Odoo Public URL fills in by itself.'),
        ('screenshots/08_orders.jpg', 'Shopify orders in Odoo', 'Every order arrives by webhook within seconds, with its '
         'payment and fulfilment status.'),
        ('screenshots/09_order_form.jpg', 'One Shopify order', 'Lines, discount and shipping exactly as on Shopify; the '
         'chatter shows what was sent back, here a cancel.'),
        ('screenshots/10_product_variants.jpg', 'Product and its Shopify tab', 'Stock sent to Shopify, vendor, SEO title '
         'and description, and the product\'s metafields.'),
        ('screenshots/shopify_admin_1004_fulfilled.jpg', 'Fulfilled on Shopify from Odoo', 'The delivery validated in Odoo '
         'with its tracking number marks the Shopify order as fulfilled.'),
        ('screenshots/04_store_stock.jpg', 'Locations and stock', 'Each Shopify location linked to an Odoo warehouse; '
         'stock pushes the moment it changes.'),
        ('screenshots/05_store_accounting.jpg', 'Taxes, refunds and payouts', 'Tax creation, refunds to Shopify, '
         'analytic account and the payout journal.'),
        ('screenshots/06_store_markets.jpg', 'Markets and catalogs', 'Markets loaded from Shopify; catalog prices sent '
         'from Odoo pricelists; translations on.'),
        ('screenshots/shopify_admin_canada.jpg', 'A market catalog on Shopify', 'Prices sent from Odoo\'s pricelist for '
         'the Canada market.'),
        ('screenshots/07_webhooks.jpg', 'Webhooks', 'Registered by Automatic Setup at Odoo\'s public address; each topic '
         'can be paused.'),
        ('screenshots/12_sync_logs.jpg', 'Sync logs', 'Every run with what was read, created and updated.'),
        ('screenshots/13_queue.jpg', 'Sync queue', 'Every job in both directions, with retries.'),
        ('screenshots/14_profit.jpg', 'Net profit by store', 'Revenue, cost and fees per store and sales channel.'),
    ]
    faqs = [
        ('Which Shopify plans?', 'Every plan, development stores included. Payouts need Shopify Payments; '
         'B2B companies need Shopify Plus.'),
        ('How is the app made?', 'In Shopify\'s Dev Dashboard (Settings &rarr; Apps &rarr; Develop apps). Odoo gives you '
         'the scopes and the two URLs to paste; for your own store the token comes by client credentials, for a client\'s '
         'store by an OAuth install.'),
        ('Do I have to enter my Odoo address?', 'No. The Odoo Public URL is Odoo\'s own address. It must be https, '
         'because Shopify only sends webhooks to https.'),
        ('What if Odoo is offline?', 'Shopify retries webhook deliveries, and the scheduled sync picks up everything '
         'changed since the last run.'),
        ('Community or Enterprise?', 'Both. Odoo %d Community and Enterprise, on-premise and Odoo.sh.' % v),
        ('Is there a yearly fee?', 'No. One payment, the add-on modules included, free updates for this Odoo version.'),
        ('I also sell on WooCommerce.', 'Add our WordPress Connector and the free Online Shops Hub: a change made on one '
         'shop then reaches the other through Odoo.'),
    ]
    return why, setup, groups, shots, faqs


ADDONS = {
    # module: (family, title, lead, bullets, screenshots)
    'dotbd_wordpress_stock': ('wordpress', 'WordPress Connector: Stock &amp; Price Push',
                              'Pushes Odoo stock and prices to your WooCommerce shops in real time.',
                              ['Free, on-hand or forecast quantity, per company warehouses, with a buffer',
                               'Pushed after every stock move, batched 100 products a call',
                               'Prices from any Odoo pricelist; ship-from warehouse per country or ZIP',
                               'Imported products become storable'], []),
    'dotbd_wordpress_account': ('wordpress', 'WordPress Connector: Accounting',
                                'Taxes, payments, invoices, refunds and net profit for your WooCommerce orders.',
                                ['Tax mapping per WooCommerce rate; gateways mapped to journals',
                                 'Confirm, invoice and register payment by itself',
                                 'Refunds both ways as credit notes; fiscal positions and analytic accounts',
                                 'Net profit by shop: revenue, cost of goods and shop expenses'],
                                [('screenshots/10_profit.jpg', 'Net profit by shop')]),
    'dotbd_wordpress_delivery': ('wordpress', 'WordPress Connector: Shipping Methods',
                                 'Maps WooCommerce shipping methods to Odoo carriers and sends tracking back.',
                                 ['Each shipping method or zone instance to an Odoo carrier',
                                  'Shipping line on the order with the right carrier',
                                  'Tracking numbers back to the shop'], []),
    'dotbd_wordpress_loyalty': ('wordpress', 'WordPress Connector: Coupons',
                                'WooCommerce coupons and Odoo promotion codes, both ways.',
                                ['Coupons imported as Odoo promotion programs', 'Odoo promotion codes sent to the shop',
                                 'Usage limits, minimum amounts and expiry dates'], []),
    'dotbd_wordpress_mrp': ('wordpress', 'WordPress Connector: Kit Products',
                            'Kit products (bills of materials) and their stock on your WooCommerce shop.',
                            ['Kits sold on the shop, exploded in Odoo deliveries',
                             'Kit stock computed from its components and pushed to the shop'], []),
    'dotbd_shopify_stock': ('shopify', 'Shopify Connector: Stock, Fulfilment &amp; Returns',
                            'Stock per Shopify location, fulfilment with tracking and returns, both ways.',
                            ['Shopify locations linked to Odoo warehouses; stock in real time',
                             'Deliveries validated in Odoo fulfil the Shopify order, with carrier and tracking',
                             'Shopify fulfilments validate Odoo deliveries',
                             'Returns both ways, with the reason'],
                            [('screenshots/04_store_stock.jpg', 'Locations and stock')]),
    'dotbd_shopify_account': ('shopify', 'Shopify Connector: Accounting, Refunds &amp; Payouts',
                              'Taxes, gateways, invoices, refunds, payouts and net profit for your Shopify orders.',
                              ['Shopify taxes mapped to Odoo taxes, created when missing',
                               'Gateways mapped to journals; invoices and payments by themselves',
                               'Credit notes become Shopify refunds; Shopify refunds become credit notes',
                               'Shopify Payments payouts with fees as bank entries; net profit by store'],
                              [('screenshots/05_store_accounting.jpg', 'Accounting settings'),
                               ('screenshots/14_profit.jpg', 'Net profit by store')]),
    'dotbd_shopify_crm': ('shopify', 'Shopify Connector: CRM',
                          'Abandoned Shopify checkouts as CRM leads, so your team can win them back.',
                          ['Each abandoned checkout becomes a lead with its cart and recovery link',
                           'Sales team and salesperson per store'], []),
    'dotbd_shopify_mrp': ('shopify', 'Shopify Connector: Bundles as Kits',
                          'Shopify bundles become Odoo kit products.',
                          ['Bundle components as a kit bill of materials', 'Kit stock from its components'], []),
}


def addon_page(module, v, release):
    family, title, lead, bullets, pics = ADDONS[module]
    fam = FAMILY[family]
    a = fam['accent']
    main_name = 'WordPress Connector' if family == 'wordpress' else 'Shopify Connector'
    body = eyebrow('Odoo %d &#183; Community and Enterprise &#183; add-on of the %s' % (v, main_name), a)
    body += '<h1 style="font-size:32px; line-height:1.25; font-weight:700; color:%s; margin:0 0 8px;">%s</h1>' % (INK, title)
    body += '<p style="font-size:17px; color:%s; margin:0 0 18px;">%s</p>' % (MUTED, lead)
    body += '<div class="row" style="margin:0 -12px;"><div class="col-12 col-lg-8" style="padding:0 12px; min-width:0;">'
    body += check_list(bullets, a)
    body += ('<div style="padding:16px 20px; background-color:%s; border:1px solid %s; border-radius:10px; margin:0 0 20px;">'
             '<p style="font-size:15px; color:%s; margin:0;"><strong style="color:%s;">Included with the %s.</strong> '
             'This add-on installs by itself when the connector and the Odoo app it needs are both installed. '
             'Buy the connector and you have it.</p></div>' % (fam['tint'], LINE, BODY, INK, main_name))
    body += '</div><div class="col-12 col-lg-4" style="padding:0 12px; min-width:0;">'
    body += details([('Odoo version', str(v)), ('Edition', 'Community &amp; Enterprise'), ('License', 'OPL-1'),
                     ('Price', 'Included'), ('Release', release)], a)
    body += '</div></div>'
    for src, cap in pics:
        body += shot(src, cap, '', a)
    body += support(a, '%s for Odoo %d' % (main_name, v))
    return wrap(body)


def main_page(family, v, release):
    fam = FAMILY[family]
    a, t = fam['accent'], fam['tint']
    why, setup, groups, shots, faqs = (wordpress_content if family == 'wordpress' else shopify_content)(v)
    price = PRICES[fam['module']]
    body = eyebrow('Odoo %d &#183; Community and Enterprise' % v, a)
    body += ('<h1 style="font-size:36px; line-height:1.2; font-weight:700; letter-spacing:-0.5px; color:%s; margin:0 0 8px;">'
             '%s</h1>' % (INK, fam['title']))
    body += '<p style="font-size:17px; line-height:1.6; color:%s; margin:0 0 18px;">%s</p>' % (MUTED, fam['lead'] % {'v': v})
    body += video(fam['playlist'], '%s Odoo connector, live tests' % fam['shop'])
    body += '<div class="row align-items-center" style="margin:0 -12px;"><div class="col-12 col-lg-8" style="padding:0 12px; ' \
            'margin-bottom:20px; min-width:0;">'
    body += check_list(fam['bullets'], a)
    body += button('#why', 'See what you get', a) + button('#support', 'Ask a question', a, solid=False)
    body += '</div><div class="col-12 col-lg-4" style="padding:0 12px; margin-bottom:20px; min-width:0;">'
    body += details([('Odoo version', str(v)), ('Edition', 'Community &amp; Enterprise'), ('License', 'OPL-1'),
                     ('Price', 'USD %.2f, one time' % price), ('Add-ons', 'All included'),
                     ('Support', '15 days included'), ('Release', release)], a)
    body += '</div></div>'
    body += heading('why', 'Why teams choose it', 'Everything a shop needs, from the cart to the books', a)
    body += cards(why, a, t)
    body += heading('setup', 'Get started', 'Up and running in three steps', a)
    body += steps(setup, a)
    body += heading('features', 'Features', 'Everything in the module', a)
    body += feature_groups(groups, a)
    body += heading('screens', 'Screenshots', 'Real screens from a live test',
                    a, 'Taken from our test %s against Odoo %d. Every flow is also in the video playlist above.'
                    % ('WooCommerce shops' if family == 'wordpress' else 'Shopify store', v))
    for src, title, text in shots:
        body += shot(src, title, text, a)
    body += heading('included', 'Included', 'Add-on modules, no extra charge', a,
                    'They install by themselves when the Odoo app they extend is installed.')
    rows = [(m, ADDONS[m][1]) for m in sorted(ADDONS) if ADDONS[m][0] == family]
    rows.append(('dotbd_ecommerce_hub', 'Online Shops Hub: WordPress + Shopify in one Odoo (free; needs both connectors)'))
    body += '<div style="border:1px solid %s; border-radius:10px; overflow:hidden; margin:0 0 10px;">' % LINE
    for n, (m, title) in enumerate(rows):
        body += ('<div style="padding:12px 18px; background-color:%s; border-top:%s;"><strong style="color:%s;">%s</strong>'
                 '<span style="color:%s; font-size:13px; margin-left:10px;">%s</span></div>'
                 % ('#ffffff' if n % 2 else SOFT, 'none' if not n else '1px solid %s' % LINE, INK, title, MUTED, m))
    body += '</div>'
    body += heading('faq', 'FAQ', 'Questions buyers ask', a)
    body += faq(faqs, a)
    body += support(a, '%s Connector for Odoo %d' % ('WordPress' if family == 'wordpress' else 'Shopify', v))
    return wrap(body)


def hub_page(v, release):
    a = '#5b4a8b'
    body = eyebrow('Odoo %d &#183; Community and Enterprise &#183; free' % v, a)
    body += ('<h1 style="font-size:32px; line-height:1.25; font-weight:700; color:%s; margin:0 0 8px;">Online Shops Hub: '
             'WordPress WooCommerce + Shopify in one Odoo</h1>' % INK)
    body += ('<p style="font-size:17px; color:%s; margin:0 0 18px;">Sell on WooCommerce and Shopify from one Odoo. '
             'A change made on one shop reaches the other through Odoo.</p>' % MUTED)
    body += check_list(['Price changed in Odoo: both shops updated',
                        'Changed on WooCommerce: Odoo, then Shopify', 'Changed on Shopify: Odoo, then WooCommerce',
                        'Each direction switched on or off per company in Settings &rarr; Sales',
                        'Echo guard: a change never bounces back to the shop it came from'], a)
    body += ('<div style="padding:16px 20px; background-color:#efecf7; border:1px solid %s; border-radius:10px; '
             'margin:0 0 24px;"><p style="font-size:15px; color:%s; margin:0;"><strong style="color:%s;">Needs both '
             'connectors:</strong> WordPress Connector and Shopify Connector by Dot BD Solutions. The hub itself is free.'
             '</p></div>' % (LINE, BODY, INK))
    body += shot('screenshots/12_hub_settings.jpg', 'The relay switches', 'Settings &rarr; Sales &rarr; Online Shops.', a)
    body += details([('Odoo version', str(v)), ('License', 'OPL-1'), ('Price', 'Free'), ('Release', release)], a)
    body += support(a, 'Online Shops Hub for Odoo %d' % v)
    return wrap(body)


# ------------------------------------------------------------------- write --
def set_manifest(path, price):
    src = open(path, encoding='utf-8').read()
    data = ast.literal_eval(src)
    keys = {'license': 'OPL-1', 'author': 'Dot BD Solutions Limited', 'maintainer': 'Rafiur Rahman Rafit',
            'website': 'https://dotbdsolutions.com', 'support': MAIL}
    if price:
        keys.update({'price': price, 'currency': 'USD', 'images': ['static/description/banner.png']})
    for key, value in keys.items():
        literal = repr(value)
        if key in data:
            src = re.sub(r"(\n\s*'%s':\s*)(\[[^\]]*\]|'[^']*'|\"[^\"]*\"|[0-9.]+)" % key,
                         lambda m: m.group(1) + literal, src, count=1)
        else:
            src = re.sub(r"(\n(\s*)'version':[^\n]*\n)", lambda m: m.group(1) + "%s'%s': %s,\n" % (m.group(2), key, literal),
                         src, count=1)
    open(path, 'w', encoding='utf-8').write(src)
    return ast.literal_eval(src)['version']


def main():
    images = sys.argv[1]
    for v, tree in TREES.items():
        for module in sorted(os.listdir(tree)):
            if not (module.startswith(('dotbd_wordpress_', 'dotbd_shopify_')) or module == 'dotbd_ecommerce_hub'):
                continue
            mod = os.path.join(tree, module)
            price = PRICES.get(module)
            release = set_manifest(os.path.join(mod, '__manifest__.py'), price)
            desc = os.path.join(mod, 'static', 'description')
            os.makedirs(desc, exist_ok=True)
            shutil.copy(LOGO, os.path.join(desc, 'dotbd_solutions_logo.png'))
            if module == 'dotbd_ecommerce_hub':
                family, page = 'wordpress', hub_page(v, release)
                pics = ['12_hub_settings.jpg']
            elif module in PRICES:
                family = 'wordpress' if 'wordpress' in module else 'shopify'
                page = main_page(family, v, release)
                pics = None
            else:
                family = ADDONS[module][0]
                page = addon_page(module, v, release)
                pics = [os.path.basename(p) for p, _c in ADDONS[module][4]]
            src = os.path.join(images, family)
            shutil.copy(os.path.join(src, 'icon.png'), os.path.join(desc, 'icon.png'))
            if module in PRICES:
                shutil.copy(os.path.join(src, 'banner.png'), os.path.join(desc, 'banner.png'))
            shots_dir = os.path.join(desc, 'screenshots')
            if os.path.isdir(shots_dir):
                shutil.rmtree(shots_dir)
            wanted = sorted(os.listdir(os.path.join(src, 'screenshots'))) if pics is None else pics
            if module in PRICES:
                used = [s[0].split('/')[1] for s in (wordpress_content if family == 'wordpress' else shopify_content)(v)[3]]
                wanted = [w for w in wanted if w in used]
            if wanted:
                os.makedirs(shots_dir)
                for name in wanted:
                    shutil.copy(os.path.join(src, 'screenshots', name), os.path.join(shots_dir, name))
            with open(os.path.join(desc, 'index.html'), 'w', encoding='utf-8') as f:
                f.write(page)
            print(v, module, release, price or '-')


if __name__ == '__main__':
    main()
