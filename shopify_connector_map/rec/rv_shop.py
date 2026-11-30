"""Shopify parts of videos 2-7, played over real Shopify admin screenshots (Edge).
    python rv_shop.py v2a        → raw/v2a_shop.mp4"""
import sys

from lc import *  # noqa: F401,F403

C, B = 'click', 'box'
PARTS = {
    'v2a': [
        ('s2_01_products', "This is the Shopify store: its products, their status, and their stock. The connector brings every one of them into Odoo.",
         [(B, (193, 155, 1355, 590), 'Shopify products', 'above')]),
        ('s2_01_products', "Draft products, active ones, a bundle: each keeps its status and its stock.",
         [(B, (538, 190, 50, 180), 'Draft', 'right'), (B, (676, 270, 120, 22), 'Bundle', 'right')]),
    ],
    'v2b': [
        ('s2_02_oxygen_top', "Back on Shopify. The Oxygen board we changed in Odoo.", [(C, (420, 50, 350, 30))]),
        ('s2_03_oxygen_price', "Its price is now 1,149, the price set in Odoo, and its stock, 43, is Odoo's stock.",
         [(B, (433, 260, 190, 26), '1,149 from Odoo', 'right'), (B, (441, 445, 580, 26), 'Stock from Odoo', 'below')]),
        ('s2_04_freeride_draft', "And the board made in Odoo, Odoo Freeride Board, arrived as a Draft, with its price.",
         [(B, (420, 50, 250, 30), 'Made in Odoo', 'right'), (B, (1082, 72, 230, 26), 'Draft', 'left'), (B, (433, 680, 190, 26), '799', 'right')]),
        ('s7_04_variants_metafields', "Variants: the Complete Snowboard's five colours, each with its own price and stock, are the variants of one Odoo product.",
         [(B, (428, 120, 607, 300), 'Five variants', 'right')]),
    ],
    'v3b': [
        ('s3_01_orders', "On Shopify, the orders list: order 1017 is crossed out. It was cancelled from Odoo.",
         [(B, (193, 182, 1355, 25), '#1017 cancelled', 'below')]),
        ('s3_02_1017', "Open it: Canceled.", [(B, (485, 55, 55, 20), 'Canceled', 'right')]),
        ('s3_03_1017_timeline', "Its timeline: DBSL Odoo Connector cancelled this order. A new store setting decides whether cancelling also refunds the payment. It is off by default; this order was cancelled before that setting existed.",
         [(B, (470, 528, 575, 145), 'Done by the connector', 'above')]),
    ],
    'v4b': [
        ('s4_05_1010_return', "On Shopify, order 1010 is now Fulfilled, and the return made in Odoo is open on it, with its reason and the Odoo receipt as a note.",
         [(B, (600, 55, 170, 20), 'Fulfilled + return', 'right'), (B, (420, 198, 623, 112), 'Return from Odoo', 'below')]),
        ('s4_06_1010_timeline', "Its timeline: the connector marked the item as fulfilled with the tracking number, then created the return.",
         [(B, (470, 558, 575, 52), 'From Odoo', 'above')]),
        ('s4_02_1004_fulfilled', "The other way round: order 1004 was shipped on Shopify with a UPS tracking number, and Odoo validated its delivery by itself.",
         [(B, (420, 198, 623, 175), 'Shipped on Shopify', 'below')]),
        ('s4_01_inventory', "And Shopify's inventory is Odoo's stock, per location.",
         [(B, (1100, 100, 290, 640), 'Available = Odoo', 'left')]),
    ],
    'v5b': [
        ('s5_05_1004_refunded', "On Shopify, order 1004 now shows the refunded board: nothing left to pay for.",
         [(B, (420, 200, 623, 140), 'Refunded from Odoo', 'below')]),
        ('s5_01_1015_refunded', "With Return the Money ticked, on an order paid at checkout, it goes further: order 1015 shows Refunded, the money back, with the reason given in Odoo.",
         [(B, (490, 55, 65, 20), 'Refunded', 'right'), (B, (432, 380, 600, 70), 'Money back', 'below')]),
        ('s5_03_payments', "Payouts come from Shopify Payments. A development store has only the test payment gateway, as Settings, Payments shows.",
         [(B, (577, 195, 643, 85), 'Test payment gateway', 'below'), (B, (577, 300, 643, 225), 'Shopify Payments: not set up', 'above')]),
        ('s5_04_finance', "And Finance asks to activate Shopify Payments. On a live store, the payouts listed here come into Odoo as journal entries.",
         [(B, (420, 102, 623, 278), 'No payouts on a dev store', 'right')]),
    ],
    'v6a': [
        ('s6_01_1013_edited', "Order edits. Order 1013 was changed in Odoo after it came in: another product added, a quantity raised.",
         [(B, (420, 198, 623, 295), 'Edited from Odoo', 'right')]),
        ('s6_02_1013_timeline', "Shopify shows both edits, made by the connector, and the new total.",
         [(B, (470, 558, 575, 45), 'Edited by the connector', 'above'), (B, (420, 95, 623, 245), '', 'right')]),
        ('s6_03_customers', "Customers: each Shopify customer is an Odoo contact, and customers made in Odoo can be sent to Shopify.",
         [(B, (193, 140, 1355, 560), 'Shopify customers', 'above')]),
        ('s6_05_segments', "Customer segments come into Odoo as contact tags.", [(B, (193, 125, 1355, 155), 'Segments → tags', 'below')]),
        ('s6_04_companies', "B2B companies, with their locations and main contact, become Odoo companies.",
         [(B, (193, 125, 1355, 55), 'Companies → Odoo', 'below')]),
        ('s6_06_checkouts', "Abandoned checkouts appear here, and in Odoo as CRM leads to follow up. Our test store has none today.",
         [(B, (193, 120, 1355, 190), 'Abandoned checkouts', 'below')]),
    ],
    'v7a': [
        ('s7_01_markets', "Markets. The store sells in Singapore and in Canada.", [(B, (193, 115, 1355, 75), 'Markets', 'below')]),
        ('s7_02_canada', "Canada has its own catalog, for its own prices.", [(B, (420, 280, 623, 90), 'Catalog for Canada', 'right')]),
        ('s7_03_catalogs', "The Canada catalog: 30 prices set from Odoo's Canada pricelist, and an overall adjustment.",
         [(B, (1000, 128, 545, 26), '30 prices from Odoo', 'below')]),
        ('s7_04_variants_metafields', "Metafields, like the snowboard's length, come into Odoo with the product.",
         [(B, (420, 505, 623, 100), 'Metafields', 'right')]),
        ('s7_05_french', "Translations: the French name typed in Odoo is the product's French translation on Shopify, and back. The care metafield, tied to an Odoo field, is here too.",
         [(B, (978, 248, 560, 28), 'French, from Odoo', 'below'), (B, (266, 597, 1272, 55), 'custom.care ↔ Odoo field', 'above')]),
        ('s7_06_bundle', "And a bundle, the Board and Wax Starter Kit, is a kit in Odoo: selling one takes its board and waxes from stock.",
         [(B, (420, 230, 623, 95), 'Bundle', 'right'), (B, (420, 335, 623, 120), '', 'right')]),
    ],
    'v8b': [
        ('s8_01_tote_27', "And Shopify: 27 as well. A change made in Odoo goes to both shops.",
         [(B, (433, 352, 190, 26), '27 from Odoo', 'right')]),
    ],
    'v8d': [
        ('s8_02_tote_29', "Shopify has it too: 29, passed on by Odoo from WordPress.",
         [(B, (433, 352, 190, 26), '29 from WordPress', 'right')]),
        ('s8_03_tote_typed_31', "Last, a change made on Shopify. In the Shopify admin, the tote's price becomes 31.",
         [(B, (433, 352, 190, 26), '31 on Shopify', 'right')]),
        ('s8_04_tote_saved_31', "Save.", [(C, (938, 12, 44, 24)), (B, (815, 10, 118, 28), 'Saved', 'below')]),
    ],
}

part = sys.argv[1]
RAW = os.path.join(RAWDIR, 'rv_%s' % part)
OUT = os.path.join(RAWDIR, '%s_shop.mp4' % part)
with sync_playwright() as p:
    browser, ctx, page = start(p, RAW)
    h = Human(page, voice=True)
    for img, text, actions in PARTS[part]:
        walk(page, h, img, text, actions)
    h.sub('')
    page.wait_for_timeout(500)
    events = list(h.events)
    ctx.close(); browser.close()
finish(RAW, events, OUT)
