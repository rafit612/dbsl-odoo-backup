"""Convert a simple Markdown document (headings, paragraphs, lists, tables, code blocks, **bold**, *italic*, `code`)
to .docx with python-docx.

    python3 tools/md_to_docx.py client_delivery/User_Guide.md client_delivery/Garments_Planning_User_Guide.docx
"""
import re
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

ACCENT = RGBColor(0x20, 0x60, 0x8C)
INLINE = re.compile(r'(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)')


def add_inline(paragraph, text, size=None):
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith('**'):
            run = paragraph.add_run(part[2:-2])
            run.bold = True
        elif part.startswith('`'):
            run = paragraph.add_run(part[1:-1])
            run.font.name = 'Courier New'
        elif part.startswith('*') and len(part) > 2:
            run = paragraph.add_run(part[1:-1])
            run.italic = True
        else:
            run = paragraph.add_run(part)
        if size:
            run.font.size = Pt(size)


def shade(cell, fill):
    props = cell._tc.get_or_add_tcPr()
    shading = OxmlElement('w:shd')
    shading.set(qn('w:val'), 'clear')
    shading.set(qn('w:color'), 'auto')
    shading.set(qn('w:fill'), fill)
    props.append(shading)


def add_table(doc, rows):
    header, body = rows[0], [r for r in rows[2:]]
    table = doc.add_table(rows=1, cols=len(header))
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, text in enumerate(header):
        cell = table.rows[0].cells[i]
        cell.text = ''
        add_inline(cell.paragraphs[0], text.replace('**', ''), size=9)
        for run in cell.paragraphs[0].runs:
            run.bold = True
        shade(cell, 'DDEBF7')
    for row in body:
        cells = table.add_row().cells
        for i in range(len(header)):
            cells[i].text = ''
            add_inline(cells[i].paragraphs[0], row[i] if i < len(row) else '', size=9)
    doc.add_paragraph()


def split_row(line):
    return [c.strip() for c in line.strip().strip('|').split('|')]


FONT = 'Calibri'   # LibreOffice shows it with the metric-compatible Carlito when Calibri is not installed


def set_font(style, name=FONT):
    """Set the font on every script slot, otherwise Word/LibreOffice fall back to the theme (serif headings)."""
    style.font.name = name
    fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for attr in ('w:ascii', 'w:hAnsi', 'w:eastAsia', 'w:cs'):
        fonts.set(qn(attr), name)
    for attr in ('w:asciiTheme', 'w:hAnsiTheme', 'w:eastAsiaTheme', 'w:cstheme'):
        fonts.attrib.pop(qn(attr), None)


def convert(source, target):
    doc = Document()
    style = doc.styles['Normal']
    style.font.size = Pt(10.5)
    for name in ('Normal', 'Title', 'Heading 1', 'Heading 2', 'Heading 3', 'List Bullet', 'List Number'):
        set_font(doc.styles[name])
    lines = open(source, encoding='utf-8').read().splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith('```'):
            block = []
            i += 1
            while i < len(lines) and not lines[i].startswith('```'):
                block.append(lines[i])
                i += 1
            para = doc.add_paragraph()
            run = para.add_run('\n'.join(block))
            run.font.name = 'Courier New'
            run.font.size = Pt(8.5)
        elif line.startswith('|'):
            rows = []
            while i < len(lines) and lines[i].startswith('|'):
                rows.append(split_row(lines[i]))
                i += 1
            add_table(doc, rows)
            continue
        elif line.startswith('#'):
            level = len(line) - len(line.lstrip('#'))
            heading = doc.add_heading(line.lstrip('#').strip(), level=min(level - 1, 3) if level > 1 else 0)
            for run in heading.runs:
                run.font.color.rgb = ACCENT
        elif line.strip() == '---':
            pass
        elif re.match(r'^\s*[-*] ', line):
            para = doc.add_paragraph(style='List Bullet')
            add_inline(para, re.sub(r'^\s*[-*] ', '', line))
        elif re.match(r'^\s*\d+\. ', line):
            para = doc.add_paragraph(style='List Number')
            add_inline(para, re.sub(r'^\s*\d+\. ', '', line))
        elif line.startswith('   ') and doc.paragraphs and line.strip():
            add_inline(doc.paragraphs[-1], ' ' + line.strip())
        elif line.strip():
            text = line.strip()
            while i + 1 < len(lines) and lines[i + 1].strip() and not re.match(r'^(\s*[-*] |\s*\d+\. |#|\||```|---)', lines[i + 1]):
                i += 1
                text += ' ' + lines[i].strip()
            add_inline(doc.add_paragraph(), text)
        i += 1
    doc.save(target)
    print('wrote', target)


if __name__ == '__main__':
    convert(sys.argv[1], sys.argv[2])
