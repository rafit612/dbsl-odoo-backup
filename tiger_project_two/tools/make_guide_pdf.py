"""Build the HOW_TO_USE guide as a PDF, with the parts added since the previous edition marked NEW.

    <venv with markdown>/bin/python tools/make_guide_pdf.py [output.pdf]

Needs the `markdown` package and wkhtmltopdf (patched qt) on the PATH.
"""
import datetime
import html
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
MODULE = ROOT / 'addons' / 'dotbd_metal_trade'
GUIDE = MODULE / 'HOW_TO_USE.md'

MRP_GUIDE = ROOT / 'addons' / 'dotbd_metal_trade_mrp' / 'HOW_TO_USE.md'

# the previous edition of the PDF, and what was added after it
PREVIOUS_EDITION = '6 October 2026 (module 19.0.1.21.0)'
NEW_PARTS = set(range(27, 41))
NEW_STEPS = set()
WHATS_NEW = [
    ('Quick Quotation', 'One keyboard screen for the salesman: customer, item, store, coils / pieces, kg and rate; works on a phone.', 'Part 27'),
    ('Stock by origin, cost on a date', 'Stock per LC, purchase order, shipment; what a product cost on any day, coil by coil.', 'Part 28'),
    ('Sold products per lot', 'Choose lots with their kg on a quotation; sales, cost and margin per lot and per LC.', 'Part 29'),
    ('Quick Invoice', 'Invoice what was delivered, share one payment over the open invoices, receipt and due statement.', 'Part 30'),
    ('Quick Inventory Delivery', 'The store delivers from one screen: ready first, filters, lot asked for, charges on the order.', 'Part 31'),
    ('Lot / Serial Number Generator', 'Numbers for tracked stock that has none, or demo stock, with a preview.', 'Part 32'),
    ('Payment methods', 'Cash, bank, cheque and mobile wallets with their details on the invoice and receipt.', 'Part 33'),
    ('Advance and money in payment', 'Advance used on the next invoice; money not confirmed yet shown apart until recognised.', 'Part 34'),
    ('Charges and discount at payment', 'Labour / transport asked before invoicing; a discount given when the customer pays.', 'Part 35'),
    ('Customer-wise prices', "Each customer's last price per product; quotations start from it; below-cost warning.", 'Part 36'),
    ('Daily Delivery Report', 'Per warehouse: date, invoice no., product, customer, total kg, and the bill status.', 'Part 37'),
    ('Bill To Create', 'Goods that left the store with no bill yet, with the kg and amount to bill.', 'Part 38'),
    ('PI, TT advance, several LCs', "The supplier's PI on the mother purchase order, TT advance against it, used on the bills.", 'Part 39'),
    ('Short codes of variants', 'BM06-201-4F made by itself; type bm06201 on quotations and purchase orders.', 'Part 40'),
    ('Cutting on Manufacturing / Shop Floor', 'Optional add-ons: cut coils with Odoo Manufacturing and on the Shop Floor tablet.', 'Section 2'),
]

CSS = """
@page { size: A4; }
body { font-family: 'DejaVu Sans', 'Liberation Sans', Arial, sans-serif; font-size: 10.5pt; line-height: 1.45; color: #1d2733; }
h1 { font-size: 22pt; color: #0f3d4c; margin: 0 0 6pt; }
h2 { font-size: 16pt; color: #0f3d4c; border-bottom: 2px solid #14a098; padding-bottom: 4pt; margin-top: 0;
     page-break-before: always; }
h3 { font-size: 12.5pt; color: #0f3d4c; margin: 16pt 0 6pt; page-break-after: avoid; }
p, li { margin: 4pt 0; }
table { border-collapse: collapse; width: 100%; margin: 8pt 0 10pt; font-size: 9.5pt; page-break-inside: auto; }
tr { page-break-inside: avoid; }
th { background: #e7f3f2; color: #0f3d4c; text-align: left; }
th, td { border: 1px solid #c9d6de; padding: 4pt 6pt; vertical-align: top; }
code { font-family: 'DejaVu Sans Mono', monospace; font-size: 9pt; background: #f1f4f7; padding: 0 2pt; }
pre { background: #f1f4f7; padding: 6pt; font-size: 8.5pt; white-space: pre-wrap; }
blockquote { border-left: 4px solid #c9d6de; margin: 8pt 0; padding: 2pt 10pt; color: #44525f; background: #f7f9fb; }
hr { border: 0; }
.badge-new { display: inline-block; background: #e8590c; color: #fff; font-size: 8pt; font-weight: bold;
             padding: 1pt 6pt; border-radius: 8pt; margin-left: 6pt; vertical-align: middle; letter-spacing: .5pt; }
.new-part { border-left: 5px solid #e8590c; padding-left: 12pt; }
.new-step { border-left: 4px solid #e8590c; background: #fff6ef; padding: 2pt 10pt 6pt; margin: 10pt 0; }
.cover { text-align: left; padding-top: 180pt; }
.cover .eyebrow { color: #14a098; font-size: 11pt; font-weight: bold; letter-spacing: 1pt; text-transform: uppercase; }
.cover h1 { font-size: 34pt; margin: 8pt 0 10pt; }
.cover .sub { font-size: 13pt; color: #44525f; }
.cover .meta { margin-top: 60pt; font-size: 10pt; color: #44525f; }
.whatsnew h2 { page-break-before: always; }
.whatsnew table td:first-child { font-weight: bold; width: 32%; }
.whatsnew table td:last-child { white-space: nowrap; width: 12%; }
h2.section { font-size: 20pt; border-bottom: 4px solid #e8590c; padding-top: 200pt; }
.legend { margin-top: 14pt; padding: 6pt 10pt; background: #fff6ef; border-left: 4px solid #e8590c; font-size: 9.5pt; }
"""


def keep_spaces(body):
    """wkhtmltopdf drops the space before an inline <strong> / <code> ("theProforma"): make it a non-breaking one."""
    return re.sub(r' (<(?:strong|code|em)>)', r'&#160;\1', body)


def build_body(md_text):
    body = keep_spaces(markdown.markdown(md_text, extensions=['tables', 'fenced_code', 'sane_lists']))
    # drop the document title: the cover carries it
    body = re.sub(r'<h1>.*?</h1>', '', body, count=1, flags=re.S)
    parts = re.split(r'(?=<h2>)', body)
    out = []
    for chunk in parts:
        match = re.match(r'<h2>Part (\d+)', chunk)
        if match and int(match.group(1)) in NEW_PARTS:
            chunk = chunk.replace('</h2>', ' <span class="badge-new">NEW</span></h2>', 1)
            chunk = '<div class="new-part">%s</div>' % chunk
        else:
            # a new step inside an older part: frame the step up to the next heading
            def mark(step_match):
                return '<div class="new-step"><h3>%s <span class="badge-new">NEW</span></h3>%s</div>' % (
                    step_match.group(1), step_match.group(2))
            for step in NEW_STEPS:
                chunk = re.sub(r'<h3>(Step %s\b.*?)</h3>(.*?)(?=<h3>|<h2>|$)' % re.escape(step), mark, chunk,
                               count=1, flags=re.S)
        out.append(chunk)
    return ''.join(out)


def mrp_body():
    """The add-on guide, its headings marked as Section 2 so the contents tell the two apart."""
    body = keep_spaces(markdown.markdown(MRP_GUIDE.read_text(), extensions=['tables', 'fenced_code', 'sane_lists']))
    body = re.sub(r'<h1>.*?</h1>', '', body, count=1, flags=re.S)
    return re.sub(r'<h2>(.*?)</h2>', r'<h2>Cutting — \1</h2>', body)


def version():
    manifest = (MODULE / '__manifest__.py').read_text()
    return re.search(r"'version':\s*'([^']+)'", manifest).group(1)


def main():
    output = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / 'HOW_TO_USE.pdf'
    today = datetime.date.today().strftime('%d %B %Y')
    rows = ''.join('<tr><td>%s</td><td>%s</td><td>%s</td></tr>' % (html.escape(a), html.escape(b), html.escape(c))
                   for a, b, c in WHATS_NEW)
    cover = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>%s</style></head><body>
    <div class="cover"><div class="eyebrow">Odoo 19 · Metal Trade</div><h1>How to Use</h1>
    <div class="sub">Coil &amp; piece stock by weight, quick sales, invoicing and delivery screens, Letters of Credit,
    cutting on Manufacturing, demand, operations and dashboards — one combined guide</div>
    <div class="meta">Module version %s · Edition of %s<br/>Every figure in this guide is checked on a fresh database
    by the walkthrough script.</div></div></body></html>""" % (CSS, version(), today)
    body = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>How to Use — Metal Trade</title>
    <style>%s</style></head><body>
    <div class="whatsnew"><h2 style="page-break-before: avoid">What is new in this edition</h2>
    <p>Everything below was added since the edition of %s. In the guide, new parts carry an orange
    <span class="badge-new">NEW</span> mark and an orange bar in the margin; new steps inside older parts are framed
    in orange.</p>
    <table><thead><tr><th>Feature</th><th>What it does</th><th>See</th></tr></thead><tbody>%s</tbody></table>
    <div class="legend">Section 1 is the Metal Trade app; its story continues from part to part: do them in order on a
    fresh database. Section 2 covers the optional add-ons that cut coils with Odoo Manufacturing and on the Shop Floor
    (Enterprise).</div></div>
    <h2 class="section">Section 1 — Metal Trade</h2>
    %s
    <h2 class="section">Section 2 — Cutting on Manufacturing and Shop Floor</h2>
    %s</body></html>""" % (CSS, PREVIOUS_EDITION, rows, build_body(GUIDE.read_text()), mrp_body())
    with tempfile.TemporaryDirectory() as tmp:
        cover_file, body_file = Path(tmp) / 'cover.html', Path(tmp) / 'body.html'
        cover_file.write_text(cover)
        body_file.write_text(body)
        subprocess.run([
            'wkhtmltopdf', '--quiet', '--encoding', 'utf-8', '--page-size', 'A4',
            '--margin-top', '16mm', '--margin-bottom', '16mm', '--margin-left', '15mm', '--margin-right', '15mm',
            '--footer-font-size', '8', '--footer-left', 'How to Use — Metal Trade', '--footer-right', '[page] / [topage]',
            '--footer-spacing', '4', '--title', 'How to Use — Metal Trade',
            'cover', str(cover_file),
            'toc', '--toc-header-text', 'Contents', '--toc-level-indentation', '12',
            str(body_file), str(output),
        ], check=True)
    print(output)


if __name__ == '__main__':
    main()
