#!/usr/bin/env python3
"""Builds the two deliverables: Solution Document (no prices, shareable with the end client)
and Partner Quotation (prices and terms, for the partner only). Edit CONFIG / PHASES / OPTIONS, then run."""
import math
import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image, ImageDraw, ImageFont

CONFIG = {
    "our_company": "[Your Company Name]",
    "our_contact": "[Name · Phone · Email]",
    "partner_company": "[Partner Company Name]",
    "partner_contact": "Mr. Bilal Shaikh",
    "end_client": "[End Client Name]",
    # Set to the partner's company name to white-label the Solution Document.
    "solution_prepared_by": "[Your Company Name]",
    "date": "14 September 2026",
    "ref_solution": "SD-GARM-2026-001",
    "ref_quote": "QT-GARM-2026-002",
    "version": "1.1",
    "quote_version": "2.0",
    "currency": "USD",
    "rate": 12,
    "package_price": 3600,
    "essential_price": 3200,
    "essential_hours": 272,
    "dev_weeks": 4,
    "support_weeks": 4,
    "answers_days": 2,
    "warranty_days": 60,
    "validity_days": 30,
}

# (label, description, hours, start week, end week, kind)
PHASES = [
    ("0. Module setup & install automation", "Install automation (apps, settings, starting data), security roles, Settings page, import templates", 20, 1, 1, "std"),
    ("1. Sales order, Garment Plan & order hub", "Export fields, dozens, order project and analytic account, automatic plan and draft production orders, links on every document, duplicate control, status view", 32, 1, 1, "cus"),
    ("2. Stage 1 · Yarn & grey fabric", "Yarn calculations, stock check, purchase orders, fabric BOM, knitting in-house or subcontracted, tracking, approvals", 36, 1, 2, "cus"),
    ("3. Stage 2 · Time & Action", "T&A details on project-template tasks, working-day dates with holidays, actuals, delay days, Gantt", 20, 2, 2, "cus"),
    ("4. Stage 3 · Dyeing", "Lab dips, colour-wise quantities, dye-mill subcontract orders, shortage / rejection / wastage, dye-mill analysis", 30, 2, 2, "cus"),
    ("5. Stage 4 · Cutting", "Colour × size cutting, size-wise consumption, good / excess / rejected pieces, fabric reconciliation", 28, 3, 3, "cus"),
    ("6. Stage 5 · Final BOM & release", "Accessory rules (8 methods), colour/size BOMs, approval, production release, delivery control", 40, 3, 3, "cus"),
    ("7. Reports · analysis views", "Eight reports on screen: filter, group, pivot, export to Excel", 24, 3, 4, "cus"),
    ("8. PDF layouts & BOM cost report", "PDF layouts of the reports and the multi-level BOM cost hierarchy", 20, 4, 4, "cus"),
    ("9. Testing & fixes", "Automated tests for calculations, flows, links, installation and controls", 20, 4, 4, "std"),
    ("10. Deployment & handover", "Deployment, source code, user guide, training session for the partner's team", 8, 4, 4, "std"),
    ("11. Acceptance-test support", "Support while the end client tests with real orders; fixes of defects against the agreed scope", 16, 5, 8, "sup"),
    ("Coordination", "Weekly demo call with the partner", 12, 1, 4, "neu"),
]

OPTIONS = [
    ("Data migration: products, variants, BOMs, opening stock, open orders", 16),
    ("Quality worksheets: fabric 4-point and AQL sampling checklists", 10),
    ("Formatted Excel (XLSX) versions of the eight reports", 16),
    ("Support pool after go-live: 30 hours, valid 3 months", 30),
]

HERE = Path(__file__).resolve().parent
DIAG = HERE / "diagrams"
OUT_SOLUTION = HERE / "Garments_Planning_Solution_Document.docx"
OUT_QUOTE = HERE / "Garments_Planning_Partner_Quotation.docx"

# ---------------------------------------------------------------- diagrams
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
INK, MUTED, LINE = "#1B2733", "#4A5764", "#5B6875"
KIND = {
    "std": ("#DCEBFA", "#2F6DB5"),
    "cus": ("#FDE9D2", "#C7701C"),
    "stk": ("#DFF3E3", "#3C8F52"),
    "neu": ("#EEF0F3", "#7D8893"),
    "sup": ("#FFF4D6", "#C99A1C"),
}


def font(size, bold=False):
    return ImageFont.truetype(FONT_B if bold else FONT_R, size)


def wrap(d, text, fnt, maxw):
    out = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split():
            trial = f"{cur} {word}".strip()
            if cur and d.textlength(trial, font=fnt) > maxw:
                out.append(cur)
                cur = word
            else:
                cur = trial
        out.append(cur)
    return out


def box(d, cx, cy, w, h, title, sub="", kind="std", ts=30, ss=24):
    fill, outline = KIND[kind]
    d.rounded_rectangle([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], radius=16, fill=fill, outline=outline, width=3)
    fb, fs = font(ts, True), font(ss)
    tl = wrap(d, title, fb, w - 36)
    sl = wrap(d, sub, fs, w - 36) if sub else []
    lb, ls = ts * 1.3, ss * 1.3
    y = cy - (len(tl) * lb + len(sl) * ls) / 2
    for line in tl:
        d.text((cx, y + lb / 2), line, font=fb, fill=INK, anchor="mm")
        y += lb
    for line in sl:
        d.text((cx, y + ls / 2), line, font=fs, fill=MUTED, anchor="mm")
        y += ls
    return (cx, cy, w, h)


def top(b):
    return (b[0], b[1] - b[3] / 2 - 2)


def bottom(b):
    return (b[0], b[1] + b[3] / 2)


def left(b):
    return (b[0] - b[2] / 2 - 2, b[1])


def right(b):
    return (b[0] + b[2] / 2, b[1])


def arrow(d, pts, color=LINE, width=4):
    d.line(pts, fill=color, width=width, joint="curve")
    (x1, y1), (x2, y2) = pts[-2], pts[-1]
    ang = math.atan2(y2 - y1, x2 - x1)
    size = 20
    d.polygon([
        (x2, y2),
        (x2 - size * math.cos(ang - 0.45), y2 - size * math.sin(ang - 0.45)),
        (x2 - size * math.cos(ang + 0.45), y2 - size * math.sin(ang + 0.45)),
    ], fill=color)


def legend(d, x, y, items):
    f24 = font(24)
    for kind, label in items:
        fill, outline = KIND[kind]
        d.rounded_rectangle([x, y, x + 44, y + 30], radius=6, fill=fill, outline=outline, width=3)
        d.text((x + 58, y + 15), label, font=f24, fill=INK, anchor="lm")
        x += 58 + d.textlength(label, font=f24) + 50


def diagram_flow(path):
    C, L, R = 900, 470, 1330
    cw, colw, h = 1150, 740, 118
    row = lambda r: 90 + r * 168  # noqa: E731
    W, H = 1800, row(12) + 170
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    so = box(d, C, row(0), cw, h, "Customer Sales Order", "Style × Colour × Size · pieces & dozens · delivery date · export & LC reference", "std")
    conf = box(d, C, row(1), cw + 150, h, "Confirm order: order project + Garment Plan created", "Draft production order per colour/size · T&A tasks · analytic account", "cus")
    s1 = box(d, L, row(2), colw, h, "Stage 1 · Yarn & Grey Fabric plan", "Yarn KG, bags, stock check, approval", "cus")
    s2 = box(d, R, row(2), colw, h, "Stage 2 · Time & Action plan", "Activities, capacity per day, dates", "cus")
    po = box(d, L, row(3), colw, h, "Yarn Purchase Order & Receipt", "Vendor, required date, order project", "std")
    tk = box(d, R, row(3), colw, h, "Project tasks", "Planned vs actual, delay days", "std")
    kn = box(d, L, row(4), colw, h, "Knitting", "In-house production order or knitting subcontractor", "std")
    gt = box(d, R, row(4), colw, h, "Gantt & T&A report", "Management follow-up on every stage", "std")
    gf = box(d, L, row(5), colw, h, "Grey fabric in stock", "Traceable to yarn", "stk")
    dy = box(d, C, row(6), cw, h, "Stage 3 · Dyeing plan per colour", "Approved lab dip · dye-mill subcontract order · grey fabric sent", "cus")
    df = box(d, C, row(7), cw, h, "Dyed fabric in stock per colour", "Shortage, rejection & dyeing loss recorded", "stk")
    ct = box(d, C, row(8), cw, h, "Stage 4 · Cutting plan colour × size", "Size-wise consumption · good / excess / rejected pieces", "cus")
    fb = box(d, C, row(9), cw, h, "Stage 5 · Final Bill of Materials", "Fabric + accessories + packing · approval", "cus")
    mo = box(d, C, row(10), cw, h, "Production orders released", "Cutting · Sewing · Quality check · Packing", "std")
    fg = box(d, C, row(11), cw, h, "Finished garments per colour & size", "Costed with material, subcontract & labour", "stk")
    dl = box(d, C, row(12), cw, h, "Delivery order", "Reserved per order line · blocked above produced quantity", "std")
    for a, b in [(so, conf), (s1, po), (po, kn), (kn, gf), (s2, tk), (tk, gt), (dy, df), (df, ct), (ct, fb), (fb, mo), (mo, fg), (fg, dl)]:
        arrow(d, [bottom(a), top(b)])
    mid = (bottom(conf)[1] + top(s1)[1]) / 2
    for b in (s1, s2):
        arrow(d, [bottom(conf), (C, mid), (b[0], mid), top(b)])
    mid2 = (bottom(gf)[1] + top(dy)[1]) / 2
    arrow(d, [bottom(gf), (L, mid2), (C, mid2), top(dy)])
    legend(d, 330, row(12) + 100, [("std", "Standard Odoo document"), ("cus", "New planning step"), ("stk", "Stock")])
    im.save(path)


def diagram_architecture(path):
    W, H = 1800, 1200
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([50, 30, 1750, 480], radius=22, fill="#FFF6EC", outline=KIND["cus"][1], width=4)
    d.text((900, 82), "NEW · Garments Planning & Control — one module", font=font(36, True), fill=INK, anchor="mm")
    items = [
        ("Garment Plan", "one per sales order, stage status"),
        ("Yarn & Grey Fabric", "calculations, purchase, fabric BOM"),
        ("Time & Action", "dates, actuals, delays"),
        ("Dyeing", "lab dips, dye-mill orders"),
        ("Cutting", "colour × size, reconciliation"),
        ("Final BOM", "accessory rules, release"),
        ("Approvals & links", "per stage, order hub"),
        ("Reports", "8 reports + BOM cost"),
    ]
    xs = [265, 690, 1115, 1540]
    for i, (t, s) in enumerate(items):
        box(d, xs[i % 4], 220 + (i // 4) * 165, 390, 140, t, s, "cus", ts=28, ss=22)
    d.rounded_rectangle([50, 540, 1750, 710], radius=22, fill=KIND["neu"][0], outline=KIND["neu"][1], width=3)
    d.text((900, 592), "CUSTOMISED standard screens (extra fields, buttons, controls)", font=font(32, True), fill=INK, anchor="mm")
    d.text((900, 652), "Sales Order · Production Order · Bill of Materials · Purchase Order · Transfers · Project Task · Product · Vendor", font=font(24), fill=MUTED, anchor="mm")
    arrow(d, [(900, 480), (900, 537)])
    d.rounded_rectangle([50, 770, 1750, 1160], radius=22, fill="#F4F9FF", outline=KIND["std"][1], width=4)
    d.text((900, 818), "STANDARD Odoo 19 apps (stock, valuation, purchasing, production, accounting stay standard)", font=font(28, True), fill=INK, anchor="mm")
    arrow(d, [(900, 710), (900, 767)])
    mods = [
        ("Sales", "orders, colour/size grid"),
        ("Purchase", "yarn, accessories, agreements"),
        ("Inventory", "stock, lots, landed costs"),
        ("Manufacturing", "BOMs, orders, work centres"),
        ("Subcontracting", "knitting, dyeing"),
        ("Project", "order hub, T&A, profitability"),
        ("Accounting", "costing, analytic, localisation"),
        ("Quality", "receipt & final checks"),
    ]
    for i, (t, s) in enumerate(mods):
        box(d, xs[i % 4], 930 + (i // 4) * 150, 390, 125, t, s, "std", ts=27, ss=22)
    im.save(path)


def diagram_integration(path):
    W, H = 1800, 1250
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    cx, cy, rx, ry = 900, 625, 660, 445
    spokes = [
        ("Sales Order", "colour × size lines, export details", "std"),
        ("Production Orders", "garment MO per colour/size", "std"),
        ("Deliveries", "reserved per order line", "std"),
        ("Invoices & Bills", "customer invoice, vendor bills", "std"),
        ("Profitability", "revenue vs all order costs", "std"),
        ("Landed Costs", "freight, duties, labour", "std"),
        ("Stock Transfers", "receipts, material to vendors", "stk"),
        ("Subcontract Orders", "knitting & dyeing", "std"),
        ("Purchase Orders", "yarn, accessories, packing", "std"),
        ("T&A Tasks", "project template, dates, delays", "std"),
    ]
    pos = []
    for i in range(len(spokes)):
        ang = -math.pi / 2 + 2 * math.pi * i / len(spokes)
        pos.append((cx + rx * math.cos(ang), cy + ry * math.sin(ang)))
    for x, y in pos:
        d.line([(cx, cy), (x, y)], fill="#A7B1BC", width=5)
    for (x, y), (t, s, k) in zip(pos, spokes):
        box(d, x, y, 330, 120, t, s, k, ts=26, ss=21)
    box(d, cx, cy, 640, 190, "Order Project + Garment Plan", "one hub per sales order\nevery document linked", "cus", ts=33, ss=25)
    im.save(path)


def diagram_material(path):
    W, H = 2000, 830
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    r1, r2 = 170, 560
    y = box(d, 190, r1, 320, 180, "Yarn", "437 kg bought\ncotton + spandex", "stk")
    k = box(d, 560, r1, 320, 180, "Knitting", "in-house or knitter\nloss 3%", "std")
    g = box(d, 930, r1, 320, 180, "Grey fabric", "424 kg", "stk")
    dy = box(d, 1300, r1, 320, 180, "Dyeing", "dye mill\nloss 8%", "std")
    df = box(d, 1720, r1, 440, 180, "Dyed fabric", "390 kg\nBlack 195 · White 195", "stk")
    ct = box(d, 1720, r2, 440, 190, "Cutting", "1,000 pieces\nsize-wise consumption", "cus")
    sw = box(d, 1150, r2, 520, 190, "Sewing · QC · Packing", "+ 3,000 buttons, labels,\n1,000 polybags, 50 cartons", "std")
    fg = box(d, 640, r2, 380, 190, "Finished garments", "1,000 pcs by\ncolour & size", "stk")
    dl = box(d, 200, r2, 320, 190, "Delivery", "per order line", "std")
    for a, b in [(y, k), (k, g), (g, dy), (dy, df)]:
        arrow(d, [right(a), left(b)])
    arrow(d, [bottom(df), top(ct)])
    for a, b in [(ct, sw), (sw, fg), (fg, dl)]:
        arrow(d, [(a[0] - a[2] / 2, a[1]), (b[0] + b[2] / 2 + 2, b[1])])
    d.text((W / 2, 770), "Illustrative quantities for 1,000 polo shirts (2 colours × 3 sizes). Loss percentages are confirmed in the discovery workshop.", font=font(24), fill=MUTED, anchor="mm")
    im.save(path)


def diagram_timeline(path):
    rowh, top_y = 64, 90
    weeks = CONFIG["dev_weeks"] + CONFIG["support_weeks"]
    W, H = 2000, top_y + len(PHASES) * rowh + 110
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    gx0, gx1 = 560, 1960
    cw = (gx1 - gx0) / weeks
    for w in range(weeks):
        x = gx0 + w * cw
        build = w < CONFIG["dev_weeks"]
        fill = ("#E9EEF3" if w % 2 == 0 else "#DDE4EB") if build else ("#FBF1D9" if w % 2 == 0 else "#F6E8C4")
        d.rectangle([x, 20, x + cw, top_y - 10], fill=fill)
        d.text((x + cw / 2, (top_y + 10) / 2), f"W{w + 1}", font=font(24, True), fill=INK, anchor="mm")
        d.line([(x, top_y - 10), (x, H - 90)], fill="#E5E8EB", width=2)
    d.line([(gx0 + CONFIG["dev_weeks"] * cw, 10), (gx0 + CONFIG["dev_weeks"] * cw, H - 90)], fill="#C99A1C", width=4)
    for i, (label, _desc, _hours, start, end, kind) in enumerate(PHASES):
        yc = top_y + i * rowh + rowh / 2
        d.text((30, yc), label, font=font(23), fill=INK, anchor="lm")
        d.rounded_rectangle([gx0 + (start - 1) * cw + 6, yc - 20, gx0 + end * cw - 6, yc + 20], radius=10, fill=KIND[kind][1])
    legend(d, 560, H - 70, [("std", f"Build: weeks 1–{CONFIG['dev_weeks']}"), ("sup", f"Acceptance testing & fixes: weeks {CONFIG['dev_weeks'] + 1}–{weeks}")])
    im.save(path)


# ---------------------------------------------------------------- docx helpers
BRAND, BRAND2 = "1F4E79", "2F6DB5"
PLACEHOLDER = re.compile(r"(\[[^\]]+\])")
TYPE_FILL = {"Standard": "DCEBFA", "Customised": "FFF1DE", "New": "FDE0C2", "Standard + Customised": "E6EEF8", "Standard (Enterprise)": "DCEBFA"}


def money(amount):
    return f"{CONFIG['currency']} {amount:,.0f}"


def set_cell_bg(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def repeat_header(row):
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    tr_pr.append(el)


def add_runs(p, text, bold=False, size=None, color=None, italic=False):
    for part in PLACEHOLDER.split(text):
        if not part:
            continue
        run = p.add_run(part)
        run.bold = bold
        run.italic = italic
        if size:
            run.font.size = Pt(size)
        if color:
            run.font.color.rgb = RGBColor.from_string(color)
        if PLACEHOLDER.fullmatch(part):
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW


def rich(p, text, size=None, color=None, italic=False, force_bold=False):
    for i, seg in enumerate(text.split("**")):
        add_runs(p, seg, bold=force_bold or i % 2 == 1, size=size, color=color, italic=italic)


def para(doc, text, style=None, size=10.5, after=6, align=None, color=None, italic=False):
    p = doc.add_paragraph(style=style)
    rich(p, text, size=size, color=color, italic=italic)
    p.paragraph_format.space_after = Pt(after)
    if align is not None:
        p.alignment = align
    return p


def bullets(doc, items, style="List Bullet"):
    for it in items:
        para(doc, it, style=style, after=2)


def table(doc, headers, rows, widths, size=9.5, type_col=None, bold_last=False, header=True):
    t = doc.add_table(rows=1 if header else 0, cols=len(widths))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    if header:
        for i, h in enumerate(headers):
            c = t.rows[0].cells[i]
            rich(c.paragraphs[0], h, size=size, color="FFFFFF", force_bold=True)
            set_cell_bg(c, BRAND)
        repeat_header(t.rows[0])
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        last = bold_last and ri == len(rows) - 1
        for i, val in enumerate(row):
            rich(cells[i].paragraphs[0], str(val), size=size, force_bold=last)
            if type_col is not None and i == type_col and val in TYPE_FILL:
                set_cell_bg(cells[i], TYPE_FILL[val])
            elif last:
                set_cell_bg(cells[i], "E6EEF8")
            elif ri % 2 == 1:
                set_cell_bg(cells[i], "F5F7FA")
    for i, w in enumerate(widths):
        t.columns[i].width = Cm(w)
    for row in t.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = Cm(w)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def picture(doc, path, width_cm, caption):
    doc.add_picture(str(path), width=Cm(width_cm))
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    para(doc, caption, size=9, italic=True, color="6B7785", align=WD_ALIGN_PARAGRAPH.CENTER, after=10)


def footer(section, text):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_runs(p, f"{text}  ·  Page ", size=8, color="6B7785")
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    r = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = "1"
    r.append(t)
    fld.append(r)
    p._p.append(fld)


def new_document(footer_text):
    doc = Document()
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.0)
    sec.top_margin, sec.bottom_margin = Cm(1.8), Cm(1.8)
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    for name, size, color in (("Heading 1", 16, BRAND), ("Heading 2", 12.5, BRAND2), ("Heading 3", 11, "1B2733")):
        st = doc.styles[name]
        st.font.name = "Calibri"
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = RGBColor.from_string(color)
    footer(sec, footer_text)
    return doc


def cover(doc, title, subtitle, purpose, rows, note):
    for _ in range(5):
        doc.add_paragraph()
    para(doc, title, size=26, color=BRAND, after=4).runs[0].bold = True
    para(doc, subtitle, size=18, color=BRAND2, after=18)
    para(doc, purpose, size=13, color="4A5764", after=40)
    table(doc, [], rows, [4.5, 12.5], size=10.5, header=False)
    para(doc, note, size=9, italic=True, color="6B7785")
    doc.add_page_break()


def phase_weeks(start, end):
    return f"{start}–{end}" if start != end else str(start)


# ---------------------------------------------------------------- content
SCOPE = {
    "5.1 Sales order and Garment Plan": [
        ("Order entry by colour and size", "Standard sales order with product variants; optional colour × size grid for fast entry", "Standard"),
        ("Quantity in dozens", "Extra column on order lines calculated from pieces", "Customised"),
        ("Export details", "Export flag, customer, country, export reference, cost centre, shipment/container and LC/contract references on the sales order", "Customised"),
        ("Order project and analytic account", "Created automatically on confirmation (standard Odoo) and named under the “Export Orders” plan, for example EXPORT/ABC-USA/SO0058", "Standard + Customised"),
        ("Automatic production orders", "On confirmation, one production order per colour/size is created and linked to the order line; it stays in draft until the Final BOM is approved", "Standard + Customised"),
        ("Garment Plan", "One planning record per sales order with the five stage tabs, status strip and links to every related document", "New"),
        ("Duplicate prevention", "Only one active plan per sales order; re-planning only by the Planning Manager, as a new revision", "New"),
    ],
    "5.2 Stage 1 — Yarn and Grey Fabric planning": [
        ("Grey fabric plan", "Plan number, fabric, fabric type, requirement and all planning, procurement and production dates", "New"),
        ("Yarn lines and calculations", "Yarn, count, content, yield, KG/DZN, dozens; Required KG and Bags calculated automatically; loss formula configurable", "New"),
        ("Stock check", "Free stock of each yarn is shown; only the shortfall is proposed for purchase", "New"),
        ("Yarn purchase orders", "Standard purchase orders created from the plan, grouped by vendor, carrying the order project and plan references; prices from supplier agreements", "Customised"),
        ("Fabric BOM", "Standard Bill of Materials for the grey fabric with yarn components and loss", "Customised"),
        ("Knitting in-house or subcontracted", "In-house: standard production order. Subcontracted: standard subcontracting; yarn is sent to the knitter automatically when the order is confirmed", "Standard"),
        ("Subcontract tracking", "Sent, expected, received and balance quantities from the actual transfers; rejection, wastage and dates recorded", "Customised"),
    ],
    "5.3 Stage 2 — Time & Action plan": [
        ("Project per sales order", "Created automatically on confirmation from your T&A project template (standard Sales–Project link)", "Standard"),
        ("Activity templates", "Yarn procurement, knitting, inspections, dyeing, cutting, sewing, embroidery, printing, finishing, packing, final inspection, dispatch — kept as a standard project template, one per buyer if needed", "Standard"),
        ("Task details", "Required quantity, plan per day, planned start/end, responsible, department, status, actual start/end, delay days", "Customised"),
        ("Automatic end date", "Planned end = start + (required quantity ÷ plan per day) working days, skipping weekends and public holidays of your calendar", "Customised"),
        ("Gantt views", "Timeline of all T&A activities, and of garment, fabric and dyeing plans against their deadlines", "Standard"),
    ],
    "5.4 Stage 3 — Dyeing plan": [
        ("Colour-wise dyeing plan", "Per colour: dozens × KG/DZN = required KG; Fabric 1, Fabric 2 and more per colour", "New"),
        ("Approved lab dip", "Lab-dip register per colour and buyer; only approved lab dips can be selected and stay linked", "New"),
        ("Dye-mill subcontracting", "Standard subcontract purchase order to the dye mill; grey fabric is sent and dyed fabric is received per colour", "Standard"),
        ("Dyeing tracking", "Sent, received, expected, actual, shortage, rejection, dyeing wastage, sending and receipt dates, delay", "Customised"),
        ("Dye-mill analysis", "Orders, KG sent/received, rejection, wastage, pending and average completion time per dye mill", "New"),
    ],
    "5.5 Stage 4 — Cutting plan": [
        ("Colour × size cutting", "Quantities fetched from the sales order; planned and actual cutting recorded", "New"),
        ("Size-wise consumption", "Consumption per piece for each style and size (for example S 0.35 kg, M 0.38 kg)", "New"),
        ("Pieces and fabric", "Required, planned, actual, good, excess and rejected pieces; fabric consumed, remaining and waste", "New"),
        ("Posting to production", "Actual fabric use is posted to the production order; rejected pieces are scrapped so stock and cost stay correct", "Customised"),
        ("Fabric reconciliation", "Opening + received = available − consumed − wastage − rejection = remaining", "New"),
    ],
    "5.6 Stage 5 — Final BOM and cost": [
        ("Final Bill of Materials", "Main and secondary dyed fabric by colour and size, accessories and packing, generated from the plan", "Customised"),
        ("Accessory calculation rules", "Per piece, per dozen, percentage, fixed, per colour, per size, per order, consumption-based; cartons rounded up (1,010 pcs ÷ 20 = 51 cartons)", "New"),
        ("Full hierarchy", "Garment → dyed fabric → grey fabric → yarn, with accessories and packing", "Standard"),
        ("BOM cost report", "Multi-level cost: material + subcontracting (knitting, dyeing) + landed costs + labour + other costs = final product cost; plus Odoo's production cost analysis per order", "Customised"),
        ("Approval and release", "After approval the draft production orders take the final BOM and are released", "New"),
    ],
    "5.7 Production and delivery": [
        ("Production steps", "Work orders for cutting, sewing, quality check and packing with work-centre costs", "Standard"),
        ("Quality inspections", "Standard quality checks on yarn receipts, knitter and dye-mill receipts, and the final garment check; failed goods go to quarantine", "Standard"),
        ("Finished goods by colour and size", "Standard inventory per product variant", "Standard"),
        ("Automatic reservation", "Finished goods are reserved for the delivery of the originating sales order line", "Standard"),
        ("Delivery control", "Delivery above the produced quantity is blocked unless a user with Delivery Override validates it", "Customised"),
    ],
    "5.8 Export order profitability": [
        ("One hub for every document", "Purchase, subcontract, stock and production documents carry the order project, so all costs of the order are connected", "Standard + Customised"),
        ("Profit per export order", "Standard project profitability and analytic reports: revenue − yarn, knitting, dyeing, accessories, production, freight and other costs", "Standard"),
    ],
}

REPORTS = [
    ("Garment Production Planning", "Order, customer, product, colour, size, quantity, current stage, planned/actual completion, delay"),
    ("Yarn Requirement", "Yarn, count, content, yield, KG/DZN, dozens, KG, bags, stock, procurement quantity, PO, vendor"),
    ("Fabric Planning", "Fabric, order, required, produced, sent to vendor, received, balance, deadline"),
    ("Time & Action", "Activity, start, end, required quantity, daily plan, actual quantity, delay"),
    ("Dyeing (and dye-mill analysis)", "Dye mill, fabric, colour, sent, received, rejection, balance, deadline"),
    ("Cutting", "Colour, size, required, cut, good, excess, rejection, fabric consumption, remaining, waste"),
    ("BOM Cost", "Product, level, component, quantity, unit cost, total, subcontract, manufacturing, final cost"),
    ("Order Status", "Every order across Yarn → Fabric → Dyeing → Cutting → Production → Packing → Finished Goods → Delivery"),
]

QUESTIONS = [
    ("You will use Odoo 19 Enterprise. Is it already running, and where will it be hosted (Odoo.sh or your own server)? How many users?", "Odoo Online cannot run custom modules, even on Enterprise."),
    ("One garment plan per sales order, or do you plan by style, or combine several orders to buy yarn together?", "Decides the planning structure."),
    ("Please share your real yarn calculation. Does KG/DZN refer to yarn, grey fabric or dyed fabric? Which loss % do you use for knitting, dyeing and cutting?", "The examples in the specification do not match: 2.50 kg per dozen is 0.21 kg per piece, but size consumption is 0.35–0.46 kg per piece."),
    ("Is knitting in-house, outsourced or both? Does the yarn supplier deliver directly to the knitter? Are sewing, embroidery, printing and washing in-house or outsourced?", "Direct delivery and outsourced sewing/embroidery change the subcontracting flows."),
    ("Do you need to track cut panels or bundles between cutting and sewing?", "Bundle tracking is a separate option."),
    ("What happens to excess pieces, rejected pieces and leftover fabric?", "Stock and costing treatment."),
    ("How do you cost labour: per hour, piece rate or CM per dozen? Which overheads should the cost report include?", "BOM cost report."),
    ("Packing: solid or assorted cartons? Do you need a packing list from the system?", "Carton calculation and delivery documents."),
    ("Who prepares and who approves each stage? What may be changed after approval?", "Approval workflow and locks."),
    ("How are buyer changes (quantity, colour, size, date) handled after planning has started?", "Revision handling."),
    ("Should the Time & Action plan also be scheduled backwards from the shipment date?", "Date calculation."),
    ("Standard quality checks are included. Do you also need detailed checklists (fabric 4-point, AQL sampling)?", "Optional quality worksheets."),
    ("Do you track dye lots or shades?", "Lot tracking on dyed fabric."),
    ("Are on-screen and PDF reports enough, or do you need formatted Excel files?", "Report effort."),
    ("Is one analytic account per export order enough, or also by customer, country and style?", "Profitability design."),
    ("Which currency do you sell in (for example USD) and which is your company currency? Which country's accounting and tax rules apply?", "Multi-currency and localisation setup."),
    ("Do you have data to migrate: products, BOMs, open orders, stock?", "Optional migration item."),
    ("Knit only, or also woven fabrics measured in metres?", "Fabric calculations."),
]

LINKS = [
    ("Sales order → Project & analytic account", "Confirming the order creates the order project from your T&A template together with its analytic account."),
    ("Sales order → Production orders", "One production order per colour/size, linked to the order line and to its delivery."),
    ("Garment Plan → Purchase & subcontract orders", "Yarn, accessory, knitting and dyeing orders are created from the plan and carry the order project, so their cost lands on the order automatically."),
    ("Subcontract order → Material sent & received", "Confirming a knitting or dyeing order sends yarn or grey fabric to the vendor; the receipt records subcontract production and consumption."),
    ("Stock transfers → Order project", "Receipts, material sent to vendors and deliveries carry the order project for traceability and cost."),
    ("Production → Stock → Delivery", "Finished colour/size stock is reserved for the delivery of the same order line."),
    ("Bills, landed costs, labour → Cost", "Vendor bills, freight and duties, and work-centre labour flow into product cost and the order's analytic account."),
    ("Quality checks → Receipts & production", "Inspections run on yarn, knitter and dye-mill receipts and on the final garment check; failed goods can be moved to quarantine."),
    ("Project profitability", "Revenue, purchases, subcontracting, production and stock costs of the order on one standard screen."),
]


def total_hours():
    return sum(p[2] for p in PHASES)


def build_solution(diagrams):
    flow, arch, material, timeline, integration = diagrams
    doc = new_document(f"{CONFIG['solution_prepared_by']} · Garments Planning & Production on Odoo 19 · {CONFIG['ref_solution']}")
    cover(doc, "Garments Planning & Production Management", "on Odoo 19",
          "Solution document: requirement understanding, scenario, scope, design and plan",
          [
              ("Prepared for", CONFIG["end_client"]),
              ("Prepared by", CONFIG["solution_prepared_by"]),
              ("Date", CONFIG["date"]),
              ("Reference / version", f"{CONFIG['ref_solution']} · v{CONFIG['version']}"),
              ("Based on", "Your document “Garments Manufacturing Planning Module” (Business Process Logic, 42 sections)"),
          ],
          "Confidential — prepared for the named client only.")

    doc.add_heading("Contents", 1)
    for line in ["1. Purpose of this document", "2. Our understanding in brief", "3. Your business scenario — worked example",
                 "4. End-to-end process", "5. Scope in detail", "6. How we will build it", "7. Stage status, approvals and roles",
                 "8. Master data you will prepare", "9. Assumptions", "10. Points to confirm", "11. Out of scope",
                 "12. Implementation plan and timeline", "13. Next steps"]:
        para(doc, line, after=2)
    doc.add_page_break()

    doc.add_heading("1. Purpose of this document", 1)
    para(doc, "You shared the functional specification for a Garments Planning & Production Management solution on Odoo 19. "
              "This document confirms how we understood it, walks through a complete order as an example, explains which parts are "
              "standard Odoo and which parts will be built, lists the points we need you to confirm, and shows the delivery plan.")
    para(doc, "Please read sections 2 to 5 to check our understanding, and answer the points in section 10.")

    doc.add_heading("2. Our understanding in brief", 1)
    para(doc, "A confirmed customer sales order for a garment style in several colours and sizes should drive the whole manufacturing cycle:")
    para(doc, "**Sales Order → Garment Planning → Yarn Procurement → Fabric Manufacturing → Time & Action → Dyeing → Cutting → Final BOM → Garment Manufacturing → Finished Goods → Delivery**", align=WD_ALIGN_PARAGRAPH.CENTER, color=BRAND)
    para(doc, "What you want to achieve:")
    bullets(doc, [
        "**One planning record per order** with five stages — Yarn/Grey Fabric, Time & Action, Dyeing, Cutting, Final BOM — each with its own approval.",
        "**Automatic calculations** for yarn KG and bags, dyeing KG per colour, size-wise fabric consumption and accessory quantities.",
        "**Standard Odoo documents, not duplicates** — purchase orders, subcontracting, production orders, project tasks, deliveries — so stock, costing and accounting stay correct.",
        "**Everything connected**: every document of an order is linked to the order, from yarn to delivery, with the source reference kept on every transaction.",
        "**One status view** showing where every order is pending, and a delay-aware Time & Action plan.",
        "**Multi-level BOM cost** including subcontracting and labour, and **profit per export order**.",
        "**Controls**: no duplicate plans, no changes after approval without authority, no delivery beyond produced quantity without override.",
    ])
    para(doc, "We fully agree with the principle in section 41 of your document: the solution should be a planning and control layer over standard Odoo, not a separate manufacturing system. Our design follows it.")

    doc.add_heading("3. Your business scenario — worked example", 1)
    para(doc, "To show how the solution behaves, here is one order followed from start to finish. Quantities and loss percentages are illustrative; your real formulas are confirmed in the discovery workshop.")
    doc.add_heading("The order", 3)
    para(doc, "Sales order SO/2026/0058 · Customer ABC USA · Style Polo Shirt · Export order · Shipment 15 December 2026")
    table(doc, ["Colour", "S", "M", "L", "Total pieces", "Dozens"], [
        ("Black", "100", "200", "200", "500", "41.67"),
        ("White", "100", "200", "200", "500", "41.67"),
        ("Total", "200", "400", "400", "1,000", "83.33"),
    ], [3.5, 2, 2, 2, 3.8, 3.7], bold_last=True)
    doc.add_heading("What happens in Odoo", 3)
    table(doc, ["#", "Step", "What the system does", "Result"], [
        ("1", "Confirm order", "Creates the order project with T&A tasks and analytic account EXPORT/ABC-USA/SO0058, Garment Plan GP/2026/0012 and six draft production orders (one per colour/size)", "Order is under planning control"),
        ("2", "Fabric need", "Size-wise consumption S 0.35, M 0.38, L 0.42 kg per piece → 195 kg per colour", "390 kg dyed fabric"),
        ("3", "Dyeing plan", "Dyeing loss 8% → 390 ÷ 0.92; lab dips Black LD-001 and White LD-002 approved; subcontract order to ABC Dyeing", "424 kg grey fabric to send"),
        ("4", "Yarn plan", "Knitting loss 3% → 424 ÷ 0.97 = 437 kg. Cotton 30/1 (95%) 415 kg = 17 bags of 25 kg; Spandex (5%) 22 kg. 100 kg cotton already in stock", "Purchase orders for 315 kg cotton + 22 kg spandex"),
        ("5", "Knitting", "Yarn received; knitting subcontract order; yarn sent to knitter; grey fabric received", "424 kg grey fabric in stock"),
        ("6", "Time & Action", "Sewing 1,000 pcs at 250 per day = 4 working days; start Mon 16 Nov → end Thu 19 Nov (moves if a holiday falls in between)", "Dates and delays tracked per activity"),
        ("7", "Dyeing", "Grey fabric sent, dyed fabric received per colour; shortage, rejection and loss recorded", "Dyed fabric Black / White in stock"),
        ("8", "Cutting", "Black M: required 200, cut 204, good 200, excess 4, rejected 0; 204 × 0.38 = 77.5 kg used", "Fabric reconciliation per colour"),
        ("9", "Final BOM", "Fabric by colour/size, 3 buttons per piece (3,000), main and size labels, 1,000 polybags, 50 cartons (20 pieces each)", "Final BOM approved"),
        ("10", "Production", "Draft production orders take the approved BOM and are released: cutting, sewing, QC, packing", "1,000 garments by colour/size"),
        ("11", "Delivery", "Delivery for SO/2026/0058 is reserved line by line; over-delivery needs override", "Shipment ready"),
        ("12", "Profitability", "The order project shows invoice value against yarn, knitting, dyeing, accessories, production and export costs", "Profit of this export order"),
    ], [0.8, 2.6, 9.4, 4.2], size=9)
    picture(doc, material, 17, "Figure 1 — Material flow for the example order")

    doc.add_heading("4. End-to-end process", 1)
    para(doc, "Blue boxes are standard Odoo documents, orange boxes are the new planning steps, green boxes are stock.")
    picture(doc, flow, 14.5, "Figure 2 — End-to-end garment planning and production flow")

    doc.add_heading("5. Scope in detail", 1)
    para(doc, "For every requirement in your document we show how it will work and whether it is **Standard** Odoo (configuration), **Customised** (standard screen extended) or **New** (built for you).")
    for title, rows in SCOPE.items():
        doc.add_heading(title, 2)
        table(doc, ["Your requirement", "How it will work in Odoo", "Type"], rows, [4.2, 9.8, 3.0], size=9, type_col=2)
    doc.add_heading("5.9 Reports", 2)
    para(doc, "All reports can be filtered, grouped and exported from screen; each also has a PDF layout.")
    table(doc, ["#", "Report", "Shows"], [(str(i + 1), r, s) for i, (r, s) in enumerate(REPORTS)], [0.8, 4.4, 11.8], size=9)

    doc.add_heading("6. How we will build it", 1)
    picture(doc, arch, 16.5, "Figure 3 — Solution architecture")
    para(doc, "The solution has three layers:")
    bullets(doc, [
        "**Standard Odoo 19 apps** do what they already do well: stock and valuation, purchasing, production orders, subcontracting of knitting and dyeing, projects, costing and accounting.",
        "**Customised standard screens** get the fields, buttons and controls your process needs (export fields, dozens, plan links, T&A details, delivery control, cost lines).",
        "**One new module, Garments Planning & Control**, holds the plan, the five stages, the calculations, the approvals and the reports, and creates the standard documents for you.",
    ])
    doc.add_heading("Odoo modules reviewed", 3)
    para(doc, "We reviewed all 1,451 modules of Odoo 19 (Community and Enterprise) against your requirements: 58 are core for this solution (including the Enterprise apps), 4 are recommended, 15 are optional, 119 come in automatically as technical links, and the rest (retail, website, marketing, HR, other countries' localisations and similar) are not needed.")
    table(doc, ["Odoo apps", "Used for", "Edition"], [
        ("Sales, Product Matrix, Sales–Project", "Sales orders, colour × size grid, automatic order project from the T&A template", "Community"),
        ("Purchase, Purchase Agreements, Purchase Matrix", "Yarn, accessory and packing purchases; supplier price agreements; colour/size grid", "Community"),
        ("Inventory, Landed Costs", "Stock by variant and lot, transfers, reservation, scrap; freight and duties in cost", "Community"),
        ("Manufacturing", "Multi-level BOMs, colour/size BOM lines, production and work orders, BOM cost overview", "Community"),
        ("Subcontracting", "Knitting and dyeing: material sent, subcontract production on receipt, valuation", "Community"),
        ("Project with Purchase, Stock and Manufacturing links", "Order project as the hub: T&A tasks and every linked document; profitability", "Community"),
        ("Accounting, Analytic, country localisation", "Invoices, bills, multi-currency, “Export Orders” analytic plan, your country's chart of accounts and taxes", "Community"),
        ("Full Accounting, live currency rates, 3-way match", "Reconciliation, financial reports, automatic exchange rates, bills paid only for received goods", "Enterprise"),
        ("Gantt, Quality, production cost analysis, shop floor", "T&A timeline, inspections, production cost analysis, work-order tablet", "Enterprise"),
    ], [5.2, 8.8, 3.0], size=9)
    para(doc, "Everything built for you is **one module**, made for **Odoo 19 Enterprise**, so it uses Enterprise's Gantt, Quality and production cost analysis directly instead of rebuilding them.", size=10)
    doc.add_heading("One installation sets up everything", 3)
    bullets(doc, [
        "Installing the Garments Planning module automatically installs all the Odoo apps listed above — nothing to pick by hand.",
        "It switches on the settings the process needs: product variants, units of measure, lots, multi-step routes, work orders, analytic accounting and the make-to-order route.",
        "It creates the starting data: colour and size attributes, work centres (cutting, sewing, quality check, packing), the T&A project template, the order-plan service product, the analytic plan, a quarantine location and quality check points.",
        "It adds user roles that give each person the right access to Sales, Purchase, Inventory, Manufacturing, Project and Quality at once, and makes the administrator a Planning Manager.",
        "A Garments section in Settings holds the remaining choices: colour and size attributes, loss formula, automatic purchase requests, delivery control and optional apps.",
    ])
    doc.add_heading("How the modules connect — one order, one hub", 3)
    picture(doc, integration, 14, "Figure 4 — Every document of an order is linked to its project and Garment Plan")
    table(doc, ["Link", "How it works"], LINKS, [5.2, 11.8], size=9)
    doc.add_heading("Why this approach", 3)
    bullets(doc, [
        "Stock, inventory valuation and cost remain correct, because every movement is a standard Odoo transaction.",
        "Profit per order comes from standard Odoo screens, because every document is linked to the order.",
        "Future Odoo upgrades are simpler: the custom part is one planning module, not a replacement of core functions.",
        "Your team works in familiar Odoo screens; purchase, store and accounts staff need little extra training.",
        "Formulas (losses, consumptions, accessory rules) are configuration, so you can change them without development.",
    ])

    doc.add_heading("7. Stage status, approvals and roles", 1)
    table(doc, ["Stage", "Status flow"], [
        ("Yarn / Grey Fabric", "Draft → Submitted → Approved → PO Created → Yarn Received → Fabric Ready → Completed"),
        ("Time & Action", "Not Started → In Progress → Completed (from task progress)"),
        ("Dyeing", "Draft → Approved → Fabric Sent → Processing → Received → Completed"),
        ("Cutting", "Draft → Approved → Cutting Started → Cutting Completed → Reconciled"),
        ("Final BOM", "Draft → Submitted → Approved → Production Released"),
        ("Production, Finished Goods, Delivery", "Shown automatically from the production orders and deliveries"),
    ], [4.2, 12.8], size=9.5)
    para(doc, "After approval, critical planning data is locked; changes need the Planning Manager and are kept as a new revision with full history.")
    table(doc, ["Role", "Can do"], [
        ("Garment User (merchandiser)", "Enter sales orders, view all plans and reports, update T&A actuals"),
        ("Planner", "Prepare and submit stage plans, generate purchase and subcontract orders"),
        ("Planning Manager", "Approve stages, release production, re-plan and revise"),
        ("Garment Costing", "See BOM cost, production cost analysis and order profitability"),
        ("Delivery Override", "Validate a delivery above the produced quantity (exception)"),
    ], [4.6, 12.4], size=9.5)
    para(doc, "Each role automatically includes the matching access in Sales, Purchase, Inventory, Manufacturing, Project and Quality; one person can hold several roles.")

    doc.add_heading("8. Master data you will prepare", 1)
    para(doc, "Excel import templates are provided and loaded together with you in the first week.")
    table(doc, ["Data", "Examples"], [
        ("Products", "Garment styles, yarns, grey fabrics, dyed fabrics, accessories, packing materials"),
        ("Attributes", "Colour, size, style, fabric type, yarn count, content"),
        ("Consumption & losses", "Size-wise fabric consumption, KG/DZN, yield, knitting / dyeing / cutting loss %, accessory rules"),
        ("Vendors & prices", "Yarn suppliers, knitters, dye mills, accessory suppliers, subcontract charges"),
        ("Lab dips", "Approved colour standards per buyer"),
        ("Work centres", "Cutting, sewing, QC, packing with hourly cost"),
        ("T&A template & calendar", "Standard activities, capacity per day, working days, public holidays"),
    ], [4.2, 12.8], size=9.5)

    doc.add_heading("9. Assumptions", 1)
    bullets(doc, [
        "Odoo 19 Enterprise (your chosen edition) hosted on Odoo.sh or your own server. Odoo Online cannot run custom modules.",
        "Your company's country localisation (chart of accounts, taxes) and currencies are set up from Odoo's standard packages.",
        "Knit garments; fabric planned in kilograms; yarn in kilograms.",
        "One garment plan per sales order; one order may contain several styles.",
        "One company and one warehouse; English user interface.",
        "Sewing, finishing and packing are in-house and recorded as production work orders.",
        "Solid carton packing (one colour/size per carton).",
        "Two approval levels (Planner and Planning Manager).",
        "Reports on screen and PDF; Excel through Odoo's standard export.",
        f"Answers to section 10 arrive within {CONFIG['answers_days']} working days of the start, and master data during week 1; scope is frozen at the end of week 1.",
    ])

    doc.add_heading("10. Points to confirm", 1)
    para(doc, "These answers fix formulas and scope. A two-hour call is usually enough.")
    table(doc, ["#", "Question", "Why it matters"], [(str(i + 1), q, w) for i, (q, w) in enumerate(QUESTIONS)], [0.8, 10.6, 5.6], size=9)

    doc.add_heading("11. Out of scope", 1)
    bullets(doc, [
        "Odoo Enterprise subscription, hosting and servers.",
        "Payroll, piece-rate wages and attendance.",
        "Export documentation (commercial invoice, packing list, bill of lading, LC management) beyond the reference fields.",
        "Subcontracted sewing / CMT flows and bundle or barcode tracking (can be added after discovery).",
        "Buyer portals, EDI, mobile apps, machine or IoT integration.",
        "Entering master data on your behalf (templates and guidance are included).",
        "Woven, metre-based fabric planning.",
        "Chart of accounts and tax implementation beyond installing the standard localisation.",
    ])

    doc.add_heading("12. Implementation plan and timeline", 1)
    weeks = CONFIG["dev_weeks"] + CONFIG["support_weeks"]
    para(doc, f"The solution is built in **{CONFIG['dev_weeks']} weeks** and then supported for **{CONFIG['support_weeks']} weeks** of acceptance testing with real orders — {weeks} weeks in total. Every week ends with a demonstration on the example order.")
    picture(doc, timeline, 17, "Figure 5 — Delivery timeline (weeks)")
    table(doc, ["Phase", "Weeks", "What you get"], [
        (label, phase_weeks(s, e), desc) for label, desc, _h, s, e, _k in PHASES
    ], [4.8, 1.6, 10.6], size=9)

    doc.add_page_break()
    doc.add_heading("13. Next steps", 1)
    bullets(doc, [
        "Review this document and tell us anything we misunderstood.",
        "Answer the points in section 10 — by message or in a short call.",
        "Prepare master data in the templates during week 1.",
        "Confirm to start; the discovery workshop takes place in the first days of week 1.",
    ], style="List Number")
    para(doc, "")
    table(doc, ["", "Reviewed and confirmed by"], [("Name", ""), ("Company", ""), ("Signature", ""), ("Date", "")], [4.0, 13.0], size=10)
    doc.save(OUT_SOLUTION)


def build_quote(diagrams):
    timeline = diagrams[3]
    hours = total_hours()
    list_price = hours * CONFIG["rate"]
    price = CONFIG["package_price"]
    weeks = CONFIG["dev_weeks"] + CONFIG["support_weeks"]
    doc = new_document(f"{CONFIG['our_company']} · Partner Quotation · {CONFIG['ref_quote']}")
    cover(doc, "Partner Quotation", "Garments Planning & Production Management on Odoo 19",
          "Price, delivery timeline and partner terms",
          [
              ("Prepared for", f"{CONFIG['partner_company']} · Attn. {CONFIG['partner_contact']}"),
              ("Prepared by", f"{CONFIG['our_company']} · {CONFIG['our_contact']}"),
              ("Date", CONFIG["date"]),
              ("Reference / version", f"{CONFIG['ref_quote']} · v{CONFIG['quote_version']}"),
              ("Scope document", f"Solution Document {CONFIG['ref_solution']} v{CONFIG['version']}"),
          ],
          "Confidential — for the partner only. The Solution Document can be shared with the end client; this quotation should not be.")

    doc.add_heading("1. Summary", 1)
    para(doc, f"This quotation covers the design, development, testing, deployment and handover of **one Odoo 19 module, Garments Planning & Control**, and the configuration of the standard Odoo apps it connects, exactly as described in Solution Document {CONFIG['ref_solution']} (sections 5 to 8).")
    table(doc, ["", ""], [
        ("Build time", f"**{CONFIG['dev_weeks']} weeks** from signing and receipt of the answers to the open points"),
        ("Acceptance-test support", f"Weeks {CONFIG['dev_weeks'] + 1}–{weeks}, inside your client's 2-month delivery window"),
        ("Fixed price", f"**Complete {money(price)}** ({hours} hours at {CONFIG['currency']} {CONFIG['rate']}/hour) · Essential {money(CONFIG['essential_price'])}"),
        ("Team", "Two senior Odoo developers working in parallel, technical lead review, QA in weeks 3–4"),
        ("Deliverables", "One installable module that installs and configures all required Odoo apps, settings, starting data and user access; source code, automated tests, user guide, training, deployment"),
        ("Edition", "Odoo 19 Enterprise (client edition); the Enterprise subscription is paid by the client"),
    ], [4.5, 12.5], size=10, header=False)

    doc.add_heading("2. Delivery timeline", 1)
    para(doc, f"Your client expects delivery in 2 months. We deliver the complete build in **{CONFIG['dev_weeks']} weeks** so that weeks {CONFIG['dev_weeks'] + 1}–{weeks} remain available for your client's acceptance testing, fixes and go-live.")
    picture(doc, timeline, 17, "Delivery timeline (weeks)")
    table(doc, ["Week", "Milestone you can show your client"], [
        ("End of week 1", "Scope and formulas confirmed; master data loaded; sales order creates the Garment Plan, order project and draft production orders"),
        ("End of week 2", "Yarn & grey fabric, Time & Action and dyeing working"),
        ("End of week 3", "Cutting, Final BOM, production release and delivery control working"),
        (f"End of week {CONFIG['dev_weeks']}", "All stages, release, delivery control and reports; tested, deployed and handed over with training"),
        (f"Weeks {CONFIG['dev_weeks'] + 1}–{weeks}", "Acceptance testing with the end client; fixes; go-live support"),
    ], [3.4, 13.6], size=9.5)

    doc.add_heading("3. Price", 1)
    rows = [(label, phase_weeks(s, e), str(h), money(h * CONFIG["rate"])) for label, _d, h, s, e, _k in PHASES]
    rows.append((f"Total at {CONFIG['currency']} {CONFIG['rate']}/hour", f"1–{weeks}", str(hours), money(list_price)))
    table(doc, ["Work package", "Weeks", "Hours", "Amount"], rows, [8.4, 2.0, 2.2, 4.4], size=9.5, bold_last=True)
    table(doc, ["Package", "Includes", "Fixed price"], [
        ("Essential", f"All stages, one-install setup, user roles, 8 on-screen reports, core tests, 2 weeks of acceptance support ({CONFIG['essential_hours']} hours)", money(CONFIG["essential_price"])),
        ("Complete (recommended)", f"Essential + PDF report layouts, extended BOM cost report, full test suite, 4 weeks of acceptance support ({hours} hours)", money(price)),
    ], [3.6, 9.8, 3.6], size=9.5)
    para(doc, "The price stays low because the solution is one module on standard Odoo apps, you handle communication and end-user training with your client, your client loads master data with our templates, and delivery is remote with weekly online demos.")

    doc.add_heading("4. Optional items", 1)
    table(doc, ["Option", "Hours", "Amount"], [(o, str(h), money(h * CONFIG["rate"])) for o, h in OPTIONS] + [("Change requests outside the Solution Document", "per estimate", f"{CONFIG['currency']} {CONFIG['rate']}/hour")], [10.6, 2.4, 4.0], size=9.5)

    doc.add_heading("5. Payment milestones", 1)
    table(doc, ["Milestone", "Share", "Essential", "Complete"], [
        ("On signing", "40%", money(CONFIG["essential_price"] * 0.40), money(price * 0.40)),
        (f"End of week {CONFIG['dev_weeks']}: handover (all stages, reports, deployed)", "40%", money(CONFIG["essential_price"] * 0.40), money(price * 0.40)),
        ("Acceptance sign-off, or 15 days after handover, whichever comes first", "20%", money(CONFIG["essential_price"] * 0.20), money(price * 0.20)),
    ], [8.2, 1.8, 3.5, 3.5], size=9.5)

    doc.add_heading("6. Partner terms", 1)
    bullets(doc, [
        "**White label.** You may present the solution under your company name. The Solution Document is prepared so that it can be rebranded and shared with your client.",
        "**Communication.** We work through you. We do not contact your client directly unless you ask us to; workshops and demonstrations can be joint calls hosted by you.",
        "**Source code and licence.** You receive the full source code of the module and a perpetual, non-exclusive licence to deploy and modify it for this client. The module remains our international product; use for other clients is agreed separately.",
        f"**Your part.** Answers to the open points within {CONFIG['answers_days']} working days, the end client's master data during week 1, an Odoo 19 database on Odoo.sh or a server with access for us, and coordination of acceptance testing.",
        "**Timeline protection.** Delays in answers, data or access move the delivery date by the same number of working days.",
        f"**Warranty.** {CONFIG['warranty_days']} days of free fixing after handover for defects against the agreed scope.",
        "**Changes.** Anything outside the Solution Document is estimated in writing and billed at the same hourly rate after your approval.",
        "**Confidentiality.** Both sides keep each other's and the end client's information confidential.",
        "Prices exclude the Odoo subscription, hosting, taxes and bank charges.",
    ])

    doc.add_heading("7. Validity and acceptance", 1)
    para(doc, f"This quotation is valid for {CONFIG['validity_days']} days from {CONFIG['date']}.")
    table(doc, ["", f"For {CONFIG['partner_company']}", f"For {CONFIG['our_company']}"], [
        ("Name", "", ""), ("Signature", "", ""), ("Date", "", ""),
    ], [3.0, 7.0, 7.0], size=10)
    doc.save(OUT_QUOTE)


def build():
    DIAG.mkdir(exist_ok=True)
    diagrams = tuple(DIAG / n for n in ("process_flow.png", "architecture.png", "material_flow.png", "timeline.png", "integration.png"))
    diagram_flow(diagrams[0])
    diagram_architecture(diagrams[1])
    diagram_material(diagrams[2])
    diagram_timeline(diagrams[3])
    diagram_integration(diagrams[4])
    build_solution(diagrams)
    build_quote(diagrams)
    print(f"written {OUT_SOLUTION}\nwritten {OUT_QUOTE}")


if __name__ == "__main__":
    build()
