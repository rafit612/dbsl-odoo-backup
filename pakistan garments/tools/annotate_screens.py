"""Draw numbered callouts on the raw screenshots in client_delivery/screenshots/
and write the annotated versions alongside them (same name, _marked suffix).

Each entry below is (x, y, w, h, number) in the ORIGINAL screenshot's pixel
coordinates (1366x768) — a red box with a numbered red disc at its top-left
corner, so the print/guide can say "see (1)", "see (2)" etc.
"""
from PIL import Image, ImageDraw, ImageFont
import os

SRC = "client_delivery/screenshots"
RED = (214, 61, 56)
WHITE = (255, 255, 255)

try:
    FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)
    FONT_SMALL = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 16)
except Exception:
    FONT = ImageFont.load_default()
    FONT_SMALL = FONT

# file -> list of (x, y, w, h, number, caption)
MARKS = {
    "00_dashboard": [
        (18, 55, 350, 100, 1, "Header: what screen this is, and why"),
        (24, 262, 1300, 100, 2, "Filters: date basis, range, customer, style, stage"),
        (24, 528, 1300, 148, 3, "Six KPI cards — click any to open those orders"),
        (24, 706, 585, 720, 4, "Explore orders / reports shortcuts"),
    ],
    "01_sales_order": [
        (17, 55, 55, 25, 1, "New — start a quotation"),
        (405, 55, 555, 30, 2, "Smart buttons: Tasks, Delivery, Invoices, MOs, Garment Plan"),
        (992, 112, 340, 30, 3, "Quotation → Quotation Sent → Sales Order"),
        (17, 110, 200, 32, 4, "Send / Preview / Cancel — while it is still a quotation"),
        (40, 220, 300, 60, 5, "Customer — who buys, and their country (for LC/export docs)"),
        (17, 330, 990, 300, 6, "Order lines: product, quantity, dozens, price"),
    ],
    "02_garment_plan": [
        (25, 8, 1005, 30, 1, "Stage menus: Yarn, Knitting, Dyeing, Cutting… in factory order"),
        (405, 55, 555, 55, 2, "Sales Order / Production / Purchases / Transfers — jump to any document"),
        (17, 130, 630, 32, 3, "Reschedule T&A / Create New Revision / Close Plan / Cancel"),
        (1180, 130, 155, 32, 4, "Running → Done"),
        (40, 240, 1270, 100, 5, "The stage strip — one glance shows every stage's status"),
        (40, 660, 690, 60, 6, "Tabs: Yarn & Grey Fabric, Dyeing, Cutting, Final BOM"),
    ],
    "03_yarn_fabric_plan": [
        (405, 55, 550, 55, 1, "Purchases / Bags / Rolls / Allocations for this fabric plan"),
        (17, 130, 700, 60, 2, "Bag Register / Roll Register / Yarn Return buttons"),
        (625, 130, 710, 30, 3, "Stage bar: Draft → … → Fabric Ready → Completed"),
        (40, 290, 300, 70, 4, "Fabric Requirement (kg) — computed, not typed"),
        (40, 590, 300, 50, 5, "Yarn Required after knitting loss"),
    ],
    "04_dyeing_plan": [
        (405, 55, 200, 55, 1, "Purchases / Rolls for this dyeing lot"),
        (17, 130, 220, 40, 2, "Complete / Cancel / Roll Register"),
        (40, 505, 300, 190, 3, "Tracking: grey sent, dyed received, rejected, wastage"),
    ],
    "05_final_bom": [
        (17, 110, 260, 40, 1, "Compute Cost — recalculates everything below"),
        (692, 240, 300, 300, 2, "Cost breakdown: material + subcontracting + manufacturing + other"),
        (40, 555, 660, 40, 3, "BOM Lines / Accessory Rules / Cost Structure / Production Orders tabs"),
    ],
    "06_cutting_plan": [
        (17, 110, 210, 40, 1, "Register Cut Pieces — where the real cutting numbers go in"),
        (692, 265, 300, 190, 2, "Pieces: required, cut, good, excess, rejected"),
        (40, 505, 300, 220, 3, "Fabric reconciliation: opening + received − consumed − wastage = remaining"),
    ],
    "07_embroidery_plan": [
        (17, 130, 220, 40, 1, "Complete / Cancel — optional stage"),
        (40, 540, 300, 200, 2, "Pieces sent / received / rejected / balance"),
        (692, 540, 300, 80, 3, "Process cost, from the vendor's PO"),
    ],
    "08_manufacturing_order": [
        (17, 110, 140, 40, 1, "Unbuild — undo a mistaken completion"),
        (395, 55, 550, 55, 2, "Sale / Traceability / Product Moves / Overview"),
        (40, 340, 340, 40, 3, "Components / Work Orders / Miscellaneous tabs"),
        (40, 400, 1270, 290, 4, "Components consumed: fabric, labels, thread, cartons"),
    ],
    "09_packing_plan": [
        (17, 110, 400, 40, 1, "Mark Shipped / Reset to Draft / Packing List PDF"),
        (692, 505, 300, 110, 2, "Net / Gross weight and CBM — Estimate Weights fills these"),
        (40, 505, 300, 150, 3, "Pieces ordered / packed / to pack, number of cartons"),
    ],
    "10_delivery": [
        (17, 110, 175, 40, 1, "Print / Return"),
        (692, 330, 300, 60, 2, "Garment Plan and Packing List — this delivery's paper trail"),
        (40, 470, 1270, 250, 3, "Operations: what is actually moving, piece by piece"),
    ],
    "11_invoice": [
        (17, 110, 435, 40, 1, "Send / Print / Pay / Credit Note — the commercial finish line"),
        (17, 210, 300, 40, 2, "Draft → Posted status"),
        (40, 420, 1270, 300, 3, "Invoice lines tie back to the same order lines, unit and price"),
    ],

    # --- The rest of the module: one look at every remaining screen ---
    "12_tracking_report": [
        (17, 55, 260, 30, 1, "Every order and every stage it has passed through, one row each"),
        (1240, 130, 100, 40, 2, "Delay column — how many days late, if any"),
    ],
    "13_vendor_performance": [
        (17, 55, 280, 30, 1, "Every mill and knitter scored side by side"),
        (17, 110, 1330, 40, 2, "Ordered, received, pending, lead time, late days, on-time count"),
    ],
    "14_wastage_report": [
        (17, 55, 260, 30, 1, "What was allowed to be wasted vs. what actually was, per job"),
        (17, 110, 1330, 40, 2, "Knitting, dyeing and cutting wastage side by side, with the variance"),
    ],
    "15_accessory_rules": [
        (17, 55, 70, 30, 1, "New rule"),
        (17, 110, 1330, 40, 2, "How buttons, labels, thread and cartons are counted for a style — set once, used on every order"),
    ],
    "16_fabric_types": [
        (17, 55, 70, 30, 1, "New fabric type"),
        (17, 110, 1330, 40, 2, "The catalogue of grey and dyed fabrics the factory works with"),
    ],
    "17_lab_dip": [
        (17, 55, 70, 30, 1, "New lab dip"),
        (17, 110, 1330, 40, 2, "Approved colour samples — dyeing can only use a colour that was approved here"),
    ],
    "18_loss_formulas": [
        (17, 55, 70, 30, 1, "New formula"),
        (17, 110, 1330, 40, 2, "The waste percentages the factory expects at knitting, dyeing and cutting"),
    ],
    "19_size_consumption": [
        (17, 55, 70, 30, 1, "New size"),
        (17, 110, 1330, 40, 2, "How much fabric each size needs — the base number every kilo calculation starts from"),
    ],
    "20_yarn_composition": [
        (17, 55, 70, 30, 1, "New composition"),
        (17, 110, 1330, 40, 2, "The yarn recipe of a fabric: which yarns, and how much of each"),
    ],
    "21_cutting_report": [
        (17, 55, 260, 30, 1, "Every cutting job, with the reconciliation numbers"),
        (17, 110, 1330, 40, 2, "Cut, good, excess and rejected pieces, and the fabric they used"),
    ],
    "22_demo_wizard": [
        (211, 47, 950, 30, 1, "Load Demo Data — fills a test database with realistic orders in one click"),
        (211, 208, 445, 250, 2, "How many orders, and how far along each one should be"),
        (692, 208, 460, 250, 3, "Which stage each demo order finishes at"),
    ],
    "23_dyeing_report": [
        (17, 55, 260, 30, 1, "Every dyeing job across every order"),
        (17, 110, 1330, 40, 2, "Kilos sent, received, rejected and wasted, per colour"),
    ],
    "24_embroidery_report": [
        (17, 55, 260, 30, 1, "Every embroidery / printing job sent to a vendor"),
        (17, 110, 1330, 40, 2, "Pieces sent, received, rejected, and what it cost"),
    ],
    "25_yarn_requirement_report": [
        (17, 55, 260, 30, 1, "How much yarn every order needs, all in one list"),
        (17, 110, 1330, 40, 2, "Required kilos, bags, and what still needs buying"),
    ],
    "26_bom_cost": [
        (17, 55, 200, 30, 1, "What each garment actually costs to make"),
        (17, 110, 1330, 40, 2, "Material, subcontracting, labour and other cost, per piece and per dozen"),
    ],
    "27_brands": [
        (17, 55, 70, 30, 1, "New brand"),
        (17, 110, 1330, 40, 2, "The buyer brands printed on labels and packing"),
    ],
    "28_carton_types": [
        (17, 55, 70, 30, 1, "New carton type"),
        (17, 110, 1330, 40, 2, "The carton sizes packing can choose from, with their own weight and dimensions"),
    ],
    "29_defects": [
        (17, 55, 70, 30, 1, "New defect"),
        (17, 110, 1330, 40, 2, "The list of faults quality checks can pick from — kept consistent order to order"),
    ],
    "30_fabric_quality": [
        (17, 55, 70, 30, 1, "New fabric quality spec"),
        (17, 110, 1330, 40, 2, "The tolerances a fabric roll is measured against before it is approved"),
    ],
    "31_process_types": [
        (17, 55, 70, 30, 1, "New process type"),
        (17, 110, 1330, 40, 2, "Embroidery, printing or washing — the processes a vendor can be asked to run"),
    ],
    "32_seasons": [
        (17, 55, 70, 30, 1, "New season"),
        (17, 110, 1330, 40, 2, "Groups orders by collection or season for later reporting"),
    ],
    "33_styles": [
        (17, 55, 70, 30, 1, "New style"),
        (17, 110, 1330, 40, 2, "Every garment style the factory produces, with its own fabric and accessories"),
    ],
    "34_wastage_rules": [
        (17, 55, 70, 30, 1, "New wastage rule"),
        (17, 110, 1330, 40, 2, "How much extra yarn or fabric a stage is allowed to lose before it counts as a problem"),
    ],
    "35_packing_cartons": [
        (17, 55, 260, 30, 1, "Every carton of every shipment, in one register"),
        (17, 110, 1330, 40, 2, "Contents, weight and CBM per carton — what customs and the shipping line ask for"),
    ],
    "36_order_status_board": [
        (17, 55, 200, 30, 1, "A board view of every running order"),
        (17, 105, 1330, 60, 2, "One column per stage — an order's card sits in whichever stage it is waiting on"),
    ],
    "37_quality_checks": [
        (17, 55, 260, 30, 1, "Every quality check the factory has run"),
        (17, 110, 1330, 40, 2, "Passed / Failed per receipt, cutting job or finished garment"),
    ],
    "40_rejections": [
        (17, 55, 260, 30, 1, "Every rejected batch, and what was decided about it"),
        (17, 110, 1330, 40, 2, "Rework, downgrade, scrap or sent back to the supplier — with who signed off"),
    ],
    "41_fabric_rolls": [
        (17, 55, 260, 30, 1, "Every roll of grey or dyed fabric, measured on arrival"),
        (17, 110, 1330, 40, 2, "Weight, width, shrinkage and shade — approved, on hold, or rejected"),
    ],
    "42_yarn_allocation": [
        (17, 55, 260, 30, 1, "Yarn handed to a knitter, and what came back"),
        (17, 110, 1330, 40, 2, "Expected fabric vs. actual output — the knitter's yield, measured"),
    ],
    "43_yarn_bags": [
        (17, 55, 260, 30, 1, "Every bag of yarn, weighed against what the spinner promised"),
        (1093, 110, 200, 220, 2, "Difference column — the number the factory claims back from the spinner"),
    ],
    "44_yarn_packaging": [
        (17, 55, 70, 30, 1, "New packaging"),
        (17, 110, 1330, 40, 2, "The bag or carton sizes a spinner ships in, in whatever unit they quote"),
    ],
    "45_yarn_return": [
        (17, 55, 260, 30, 1, "Leftover or bad yarn coming back from a knitter"),
        (17, 110, 1330, 40, 2, "Reason, lots and bags — closes the loop opened by the allocation"),
    ],
    "46_tna": [
        (17, 55, 200, 30, 1, "The factory's day-by-day plan for one order"),
        (17, 110, 1330, 40, 2, "13 activities from yarn to dispatch, each with a start, an end, and a delay if it slips"),
    ],
    "47_tna_template": [
        (17, 55, 260, 30, 1, "The reusable plan every new order copies"),
        (17, 110, 1330, 40, 2, "Same 13 activities, set up once so nobody re-types the calendar"),
    ],
    "48_config_settings": [
        (192, 108, 700, 90, 1, "How colour and size are recognised, and which T&A plan new orders copy"),
        (192, 445, 700, 150, 2, "The default loss %, bag size and other planning rules — changeable without touching code"),
    ],
    "49_productions": [
        (17, 55, 260, 30, 1, "Every manufacturing order this module has created"),
        (17, 110, 1330, 40, 2, "One order per colour and size, linked back to the garment plan that made it"),
    ],
    "50_workorders": [
        (17, 55, 260, 30, 1, "The shop-floor steps inside each manufacturing order"),
        (17, 110, 1330, 40, 2, "Cutting, sewing, quality check, packing — who is doing what, right now"),
    ],

    # --- Standard Odoo screens the factory works in every day ---
    "59_inventory_overview": [
        (17, 105, 660, 320, 1, "Receipts and Internal Transfers — yarn and fabric coming in and moving between stages"),
        (692, 430, 660, 320, 2, "Manufacturing — every open production job, one click away"),
    ],
    "60_manufacturing_overview": [
        (17, 55, 300, 30, 1, "The shop floor's own control screen — standard Odoo, nothing custom"),
    ],
    "61_quality_overview": [
        (17, 55, 300, 30, 1, "All nine inspection points the module switches on, in one board"),
    ],
    "62_product_polo_shirt": [
        (395, 55, 320, 55, 1, "Variants / Bill of Materials — the six colour-size combinations and their recipe"),
        (692, 255, 420, 40, 2, "The Garment tab (behind General Information) is where this product joins the planning module"),
    ],
}

os.makedirs(SRC, exist_ok=True)
for stem, marks in MARKS.items():
    path = os.path.join(SRC, stem + ".png")
    if not os.path.exists(path):
        print("MISSING", path)
        continue
    img = Image.open(path).convert("RGB")
    draw = ImageDraw.Draw(img)
    for (x, y, w, h, num, caption) in marks:
        draw.rectangle([x, y, x + w, y + h], outline=RED, width=3)
        r = 16
        cx, cy = x, y
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=RED, outline=WHITE, width=2)
        text = str(num)
        bbox = draw.textbbox((0, 0), text, font=FONT)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        draw.text((cx - tw / 2 - bbox[0], cy - th / 2 - bbox[1] - 2), text, font=FONT, fill=WHITE)
    # legend strip along the bottom, listing every numbered caption
    legend_h = 24 * len(marks) + 16
    canvas = Image.new("RGB", (img.width, img.height + legend_h), (24, 26, 32))
    canvas.paste(img, (0, 0))
    ldraw = ImageDraw.Draw(canvas)
    ly = img.height + 10
    for (x, y, w, h, num, caption) in marks:
        r = 9
        ldraw.ellipse([20 - r, ly + 9 - r, 20 + r, ly + 9 + r], fill=RED, outline=WHITE, width=1)
        bbox = ldraw.textbbox((0, 0), str(num), font=FONT_SMALL)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        ldraw.text((20 - tw / 2 - bbox[0], ly + 9 - th / 2 - bbox[1] - 1), str(num), font=FONT_SMALL, fill=WHITE)
        ldraw.text((40, ly), caption, font=FONT_SMALL, fill=(230, 230, 230))
        ly += 24
    out = os.path.join(SRC, stem + "_marked.png")
    canvas.save(out)
    print("wrote", out)
