"""Video 1, Shopify part: from the Shopify admin to the app's credentials, every click."""
from lc import *  # noqa: F401,F403

RAW = os.path.join(RAWDIR, 'rv1_shop')
OUT = os.path.join(RAWDIR, 'v1_part_shop.mp4')

with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)
    walk(page, h, 's2_01_products', "Connecting Odoo to Shopify starts in the Shopify admin. Click Settings, at the bottom left.",
         [('click', (14, 690, 120, 22))])
    walk(page, h, 's1_01_settings', "In Settings, choose Apps.", [('click', (66, 487, 160, 22))])
    walk(page, h, 's1_02_apps', "Apps lists what is installed on the store. To make our own app, click Develop apps, top right.",
         [('box', (577, 103, 643, 158), 'Installed apps', 'below'), ('click', (1357, 12, 82, 24))])
    walk(page, h, 's1_04_devdash', "Develop apps opens Shopify's Dev Dashboard, where custom apps are made. Click Apps.",
         [('click', (30, 110, 150, 24))])
    walk(page, h, 's1_05_devapps', "Then Create app.", [('click', (1452, 28, 90, 24))])
    walk(page, h, 's1_06_create_menu', "Choose Create app manually. No code is needed.", [('click', (1258, 178, 280, 36))])
    walk(page, h, 's1_07_create_form', "Give the app a name. The App URL is Shopify's own placeholder, example dot com. Leave it: the connector does not use it.",
         [('box', (579, 101, 591, 26), 'App name', 'right'), ('box', (579, 306, 591, 24), "Shopify's default: leave it", 'right')])
    walk(page, h, 's1_08_form_filled', "In Scopes, paste the access the connector needs: products, inventory, orders, customers, fulfilments, returns, markets, translations, companies and payouts. The full list is in the guide.",
         [('box', (579, 610, 591, 80), 'Scopes', 'above')])
    walk(page, h, 's1_08_form_filled', "Click Create app. Shopify then releases this first version.", [('click', (1466, 28, 74, 24))])
    walk(page, h, 's1_10_version_scopes', "This is our released version: the app's name, its scopes, and webhooks on API version 2026-10.",
         [('box', (207, 201, 944, 165), 'Access scopes', 'below')])
    walk(page, h, 's1_09_app_overview', "On the app's Overview, Credentials holds the Client ID and the Client secret. Copy both: they go into Odoo.",
         [('box', (1166, 175, 375, 160), 'Client ID + secret', 'left')])
    walk(page, h, 's1_09_app_overview', "Install the app on your store from here. Installs then shows that store.",
         [('click', (1470, 78, 60, 20))])
    walk(page, h, 's1_11_installs', "Our development store, installed. Everything else happens in Odoo.",
         [('box', (207, 132, 1335, 38), 'Installed on our store', 'below')])
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close(); browser.close()

finish(RAW, events, OUT)
