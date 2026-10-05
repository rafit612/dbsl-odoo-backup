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

# parts and steps added after the 2026-09-16 edition of the PDF
NEW_PARTS = {16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26}
NEW_STEPS = {'5.5', '15.3', '19.4'}
WHATS_NEW = [
    ('Where the cutting wastage goes', 'Scrap it, keep it as a sellable scrap product, or put it into the cost of the output.', 'Step 5.5'),
    ('Several companies and branches', 'Stock per company, one head-office LC shared with its branches.', 'Step 15.3'),
    ('Short code and piece weight range', 'Generate SS0001-style codes; 20 pieces cannot weigh 130 kg.', 'Part 16'),
    ('Shipments per LC', 'Each B/L with its own receipts, lots and costs.', 'Step 16.3'),
    ('Packing list, coil by coil', 'The label on the coil becomes its own lot; the last coil closes the receipt.', 'Part 17'),
    ('Import costs into the goods', 'Duty and clearing shared by invoice value; margin kept as a deposit; optional accounting.', 'Part 18'),
    ('Order query and demand not served', 'Free stock per location, quote what is there, record what was missing.', 'Part 19'),
    ('Order Workspace', 'One counter screen: search by short code, add to list, follow the query to the invoice.', 'Step 19.4'),
    ('Market demand, KPI dashboard, LC planning', 'Requests joined into one real demand; what to buy on the next LC.', 'Part 20'),
    ('Low-stock alerts, 3-stage weighbridge, delivery report', 'Weighed In, Weighed Out, Done; alerts per store or factory.', 'Part 21'),
    ('Metal Dashboard and kanban boards', 'KPIs, charts, lists and analysis over the three apps on one page.', 'Part 22'),
    ('Margin released per shipment', 'The bank releases each shipment\'s share of the margin back to the main account.', 'Step 18.5'),
    ('Estimate first, final bill later', 'Clearing and port costs estimated at receipt; the real bill corrects the goods.', 'Step 18.4'),
    ('Normal and abnormal wastage', 'Scrapped cutting waste booked as a direct cost or as an operating loss.', 'Step 5.5'),
    ('Shipping lists and the LC at the port', 'T038A, T038B, T038B-T039A for part shipments; labels, N.W, G.W and the LC when the goods reach the port.', 'Part 25'),
    ('Landed charges as vendor bills', 'C&F agent, transport, labour, toll, travel, token: billed, landed by themselves, reported per product.', 'Part 26'),
    ('Variant selling price', 'Type the price of one variant; its extra price is worked out from it.', 'Part 24'),
    ('LC amendments, cash part, Incoterms, expiry', 'Amendment log, payments outside the LC, CIF double-count guard, progress 3 / 4, expiry to-dos.', 'Part 23'),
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
.legend { margin-top: 14pt; padding: 6pt 10pt; background: #fff6ef; border-left: 4px solid #e8590c; font-size: 9.5pt; }
"""


def build_body(md_text):
    body = markdown.markdown(md_text, extensions=['tables', 'fenced_code', 'sane_lists'])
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
    <div class="sub">Coil &amp; piece stock by weight, cutting, Letters of Credit, demand, operations and dashboards</div>
    <div class="meta">Module version %s · Edition of %s<br/>Every figure in this guide is checked on a fresh database
    by the walkthrough script.</div></div></body></html>""" % (CSS, version(), today)
    body = """<!DOCTYPE html><html><head><meta charset="utf-8"><title>How to Use — Metal Trade</title>
    <style>%s</style></head><body>
    <div class="whatsnew"><h2 style="page-break-before: avoid">What is new in this edition</h2>
    <p>Everything below was added since the edition of 16 September 2026. In the guide, new parts carry an orange
    <span class="badge-new">NEW</span> mark and an orange bar in the margin; new steps inside older parts are framed
    in orange.</p>
    <table><thead><tr><th>Feature</th><th>What it does</th><th>See</th></tr></thead><tbody>%s</tbody></table>
    <div class="legend">The story continues from part to part: do them in order on a fresh database. Parts 16–26 follow
    a second product and a second Letter of Credit, so the figures of Parts 1–15 stay the same.</div></div>
    %s</body></html>""" % (CSS, rows, build_body(GUIDE.read_text()))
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
