"""Video 1, Shopify part: from the Shopify admin to the app's credentials, every click."""
from lc import *  # noqa: F401,F403

RAW = os.path.join(RAWDIR, 'rv1_shop')
OUT = os.path.join(RAWDIR, 'v1_part_shop.mp4')

with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)
    walk(page, h, 's2_01_products', "Now the Shopify admin. Click Settings, at the bottom left.",
         [('click', (14, 690, 120, 22))])
    walk(page, h, 's1_01_settings', "In Settings, choose Apps.", [('click', (66, 487, 160, 22))])
    walk(page, h, 's1_02_apps', "Apps lists what is installed on the store. To make our own app, click Develop apps, top right.",
         [('box', (577, 103, 643, 158), 'Installed apps', 'below'), ('click', (1357, 12, 82, 24))])
    walk(page, h, 's1_04_devdash', "Develop apps opens Shopify's Dev Dashboard, where custom apps are made. Click Apps.",
         [('click', (30, 110, 150, 24))])
    walk(page, h, 's1_05_devapps', "Then Create app.", [('click', (1452, 28, 90, 24))])
    walk(page, h, 's1_06_create_menu', "Choose Create app manually. No code is needed.", [('click', (1258, 178, 280, 36))])
    walk(page, h, 'n1_form_empty', "Give the app a name, for example Odoo Connector.",
         [('box', (488, 124, 720, 31), 'App name', 'below')])
    walk(page, h, 'n2_urls', "App URL: paste the App URL from Odoo's Shopify App Setup tab, and untick Embed app in Shopify admin. Opening the app from Shopify then opens Odoo.",
         [('box', (488, 372, 720, 31), 'App URL from Odoo', 'above'), ('box', (484, 416, 216, 26), 'Untick', 'right')])
    walk(page, h, 'n2_urls', "Allowed redirection URL: paste the second URL from Odoo. Shopify sends a merchant back there after approving the app.",
         [('box', (488, 487, 720, 60), 'Redirect URL from Odoo', 'below')])
    walk(page, h, 'n3_scopes', "Scopes: paste the line copied from Odoo. Keep the webhooks API version at 2026-10.",
         [('box', (488, 477, 720, 97), 'Scopes from Odoo', 'above')])
    walk(page, h, 'n3_scopes', "Click Create app. Shopify then releases this first version.", [('click', (1351, 34, 92, 28))])
    walk(page, h, 's1_10_version_scopes', "This is our released version: the app's name, its scopes, and webhooks on API version 2026-10.",
         [('box', (207, 201, 944, 165), 'Access scopes', 'below')])
    walk(page, h, 's1_09_app_overview', "On the app's Overview, Credentials holds the Client ID and the Client secret. Copy both: they go into Odoo.",
         [('box', (1166, 175, 375, 160), 'Client ID + secret', 'left')])
    walk(page, h, 's1_09_app_overview', "Install the app on your store from here. Installs then shows that store.",
         [('click', (1470, 78, 60, 20))])
    walk(page, h, 's1_11_installs', "Our development store, installed.",
         [('box', (207, 132, 1335, 38), 'Installed on our store', 'below')])
    walk(page, h, 'n4_version_urls', "Made the app before, or your Odoo address changed? Open the app's Versions, click Create version, paste the same values and click Release.",
         [('box', (488, 317, 720, 176), 'Same values from Odoo', 'above')])
    walk(page, h, 'n5_versions', "The new version is active at once. Back to Odoo.",
         [('box', (444, 110, 808, 80), 'Released', 'below')])
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close(); browser.close()

finish(RAW, events, OUT)
