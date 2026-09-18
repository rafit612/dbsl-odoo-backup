"""Markdown -> styled HTML -> PDF (headless Chrome). Optional screenshots gallery per Part / Stage / Step.

usage: PYTHONPATH=pylib python3 mdpdf.py <in.md> <out.pdf> "<title>" [screenshots_dir]
"""
import html
import os
import re
import subprocess
import sys
import tempfile

import markdown
from PIL import Image

src, out_pdf, title = sys.argv[1], sys.argv[2], sys.argv[3]
shots = sys.argv[4] if len(sys.argv) > 4 else None
work = tempfile.mkdtemp(prefix='mdpdf_')

CSS = """
@page { size: A4; margin: 16mm 14mm 16mm 14mm; }
body { font-family: 'Segoe UI', 'Noto Sans', 'DejaVu Sans', Arial, sans-serif; font-size: 10.2pt; line-height: 1.45; color: #1f2328; }
h1 { font-size: 20pt; color: #0f3d5e; border-bottom: 3px solid #0f3d5e; padding-bottom: 4px; margin-top: 0; }
h1.part { page-break-before: always; }
h2 { font-size: 14.5pt; color: #0f3d5e; border-bottom: 1px solid #c9d6e3; padding-bottom: 2px; margin-top: 22px; page-break-after: avoid; }
h3 { font-size: 11.5pt; color: #1b5e87; margin-top: 16px; page-break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 12px; font-size: 9pt; page-break-inside: auto; }
tr { page-break-inside: avoid; }
th { background: #0f3d5e; color: #fff; text-align: left; padding: 5px 6px; }
td { border: 1px solid #d0d7de; padding: 4px 6px; vertical-align: top; }
tr:nth-child(even) td { background: #f5f8fb; }
code { background: #eef2f6; padding: 1px 4px; border-radius: 3px; font-size: 8.8pt; font-family: 'DejaVu Sans Mono', monospace; }
pre { background: #f3f5f7; border: 1px solid #d0d7de; padding: 8px; font-size: 8.3pt; white-space: pre-wrap; page-break-inside: avoid; }
pre code { background: none; padding: 0; }
blockquote { border-left: 4px solid #2f81b7; background: #eef5fb; margin: 8px 0; padding: 6px 10px; color: #24292f; }
blockquote p { margin: 3px 0; }
hr { border: 0; border-top: 1px solid #d0d7de; margin: 18px 0; }
.mermaid { text-align: center; margin: 10px 0; page-break-inside: avoid; }
.mermaid svg { max-width: 100% !important; max-height: 215mm; width: auto !important; height: auto; }
.gallery h4 { font-size: 10.5pt; color: #1b5e87; margin: 14px 0 6px; }
figure { margin: 8px 0 14px; page-break-inside: avoid; text-align: center; }
figure img { max-width: 100%; max-height: 235mm; border: 1px solid #c9d6e3; }
figcaption { font-size: 8.5pt; color: #57606a; margin-top: 3px; }
.cover { text-align: left; margin-bottom: 18px; }
.cover .sub { color: #57606a; font-size: 10pt; }
"""


def caption(filename, folder):
    stem = os.path.splitext(filename)[0]
    match = re.match(r'([\d.\-]+|Stage[\d\-]+|Reports)_(\d+b?)_(.*)', stem)
    if match:
        ref, _num, rest = match.groups()
        label = ref if not ref[0].isdigit() else 'Step ' + ref
        return '%s — %s' % (label, rest.replace('_', ' '))
    return stem.replace('_', ' ')


def shrink(path):
    target = os.path.join(work, os.path.basename(os.path.dirname(path)) + '__' + os.path.splitext(os.path.basename(path))[0] + '.jpg')
    img = Image.open(path).convert('RGB')
    if img.width > 1500:
        img = img.resize((1500, int(img.height * 1500 / img.width)))
    img.save(target, 'JPEG', quality=80, optimize=True)
    return target


def gallery(folder, prefix=None):
    if not shots:
        return ''
    full = os.path.join(shots, folder)
    if not os.path.isdir(full):
        return ''
    files = sorted(f for f in os.listdir(full) if f.lower().endswith('.png') and (prefix is None or f.startswith(prefix)))
    if not files:
        return ''
    parts = ['\n<div class="gallery"><h4>Screenshots (%s)</h4>' % html.escape(folder.replace('_', ' '))]
    for name in files:
        parts.append('<figure><img src="file://%s"/><figcaption>%s</figcaption></figure>' % (
            shrink(os.path.join(full, name)), html.escape(caption(name, folder))))
    parts.append('</div>\n')
    return '\n'.join(parts)


def section_gallery(header):
    if not shots:
        return ''
    if re.match(r'^# Part 1\b', header):
        return gallery('Part1_Install_and_Demo_Data')
    m = re.match(r'^## Stage (\d+) ·', header)
    if m:
        return gallery('Part2_Stages_Demo_GP-2026-0007', 'Stage%s' % m.group(1))
    if header.startswith('## Reports'):
        return gallery('Part2_Stages_Demo_GP-2026-0007', 'Reports')
    m = re.match(r'^## Step (\d+) —', header)
    if m:
        folder = next((f for f in os.listdir(shots) if re.match(r'Part3_Step%s_' % m.group(1), f)), None)
        return gallery(folder) if folder else ''
    return ''


text = open(src, encoding='utf-8').read()
# mermaid fences -> raw HTML blocks rendered in the browser
# left-to-right flowcharts are too wide for A4 portrait: draw them top-to-bottom in print
text = re.sub(r'```mermaid\n(.*?)```',
              lambda m: '\n<div class="mermaid">\n%s</div>\n' % re.sub(r'^flowchart LR', 'flowchart TB', m.group(1), flags=re.M),
              text, flags=re.S)

lines, out, current = text.split('\n'), [], None
in_fence = False
for line in lines:
    if line.startswith('```'):
        in_fence = not in_fence
    is_header = not in_fence and re.match(r'^#{1,2} ', line)
    if is_header and current:
        out.append(section_gallery(current))
    if is_header:
        current = line
    out.append(line)
if current:
    out.append(section_gallery(current))
text = '\n'.join(out)

body = markdown.markdown(text, extensions=['tables', 'fenced_code', 'sane_lists'])
# key/value tables written as "| | |" have an empty header row: drop it
body = re.sub(r'<thead>\s*<tr>(\s*<th[^>]*>\s*</th>)+\s*</tr>\s*</thead>', '', body)
first = True


def part_class(match):
    global first
    if first:
        first = False
        return match.group(0)
    return '<h1 class="part">'


body = re.sub(r'<h1>', part_class, body)
page = """<!doctype html><html><head><meta charset="utf-8"><title>%s</title><style>%s</style>
<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
<script>mermaid.initialize({startOnLoad: true, theme: 'neutral', securityLevel: 'loose'});</script>
</head><body>%s</body></html>""" % (html.escape(title), CSS, body)
html_path = os.path.join(work, 'doc.html')
open(html_path, 'w', encoding='utf-8').write(page)
subprocess.run([
    'google-chrome', '--headless=new', '--no-sandbox', '--disable-gpu', '--allow-file-access-from-files',
    '--run-all-compositor-stages-before-draw', '--virtual-time-budget=30000', '--no-pdf-header-footer',
    '--print-to-pdf=%s' % out_pdf, 'file://' + html_path,
], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
print('written', out_pdf, os.path.getsize(out_pdf) // 1024, 'KB')
