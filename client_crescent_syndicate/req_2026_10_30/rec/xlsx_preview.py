"""Render the first rows of a downloaded .xlsx as a spreadsheet-like page and screenshot it.

A browser cannot open an Excel file, so the screenshots show the file through this
preview: real cell values and fills from the downloaded workbook, Excel-style
column letters and row numbers.
"""
import datetime
import html

import openpyxl
from openpyxl.utils import get_column_letter

CSS = """
body{margin:0;background:#fff;font:13px Calibri,Carlito,'Segoe UI',Arial,sans-serif}
.bar{background:#217346;color:#fff;padding:9px 16px;font:600 15px 'Segoe UI',Arial,sans-serif}
.bar span{font-weight:400;opacity:.85;margin-left:10px}
table{border-collapse:collapse;table-layout:fixed}
td,th{border:1px solid #d4d4d4;padding:2px 5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;height:20px}
th{background:#f3f3f3;color:#555;font-weight:400;text-align:center}
th.rn{width:34px}
"""


def _fmt(cell):
    v = cell.value
    if v is None:
        return ''
    fmt = cell.number_format or ''
    if isinstance(v, datetime.datetime):
        if 'h' in fmt and 'd' not in fmt:
            return v.strftime('%I:%M %p') if 'AM' in fmt else v.strftime('%H:%M:%S')
        if v.time() == datetime.time(0, 0):
            return v.strftime('%d-%m-%Y') if fmt.startswith('dd') else v.strftime('%Y-%m-%d')
        return v.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(v, datetime.timedelta):
        minutes = int(round(v.total_seconds() / 60))
        return '%d:%02d' % divmod(minutes, 60)
    if isinstance(v, datetime.time):
        return v.strftime('%I:%M %p') if 'AM' in fmt else v.strftime('%H:%M:%S')
    if isinstance(v, float) and '[h]' in fmt:
        minutes = int(round(v * 24 * 60))
        return '%d:%02d' % divmod(minutes, 60)
    if isinstance(v, float):
        return ('%.2f' % v).rstrip('0').rstrip('.')
    return str(v)


def render(page, xlsx_path, png_path, title, max_rows=24, max_cols=None, widths=None):
    """Screenshot the sheet; returns {header text: bounding box} for marking columns."""
    wb = openpyxl.load_workbook(xlsx_path)
    ws = wb.active
    ncols = min(ws.max_column, max_cols or ws.max_column)
    rows = []
    merged = {}
    for rng in ws.merged_cells.ranges:
        merged[(rng.min_row, rng.min_col)] = (rng.max_row - rng.min_row + 1,
                                              min(rng.max_col, ncols) - rng.min_col + 1)
        for r in range(rng.min_row, rng.max_row + 1):
            for c in range(rng.min_col, rng.max_col + 1):
                if (r, c) != (rng.min_row, rng.min_col):
                    merged[(r, c)] = None
    out = ['<html><head><style>%s</style></head><body>' % CSS,
           '<div class="bar">%s<span>%s</span></div><table><tr><th class="rn"></th>'
           % (html.escape(xlsx_path.rsplit('/', 1)[-1]), html.escape(title))]
    for c in range(1, ncols + 1):
        w = (widths or {}).get(c) or max(46, min(260, int((ws.column_dimensions[get_column_letter(c)].width or 9) * 7.2)))
        out.append('<th style="width:%dpx">%s</th>' % (w, get_column_letter(c)))
    out.append('</tr>')
    for r in range(1, min(ws.max_row, max_rows) + 1):
        out.append('<tr><th class="rn">%d</th>' % r)
        for c in range(1, ncols + 1):
            if merged.get((r, c), 0) is None:
                continue
            cell = ws.cell(r, c)
            style = []
            fill = cell.fill.fgColor.rgb if cell.fill and cell.fill.fill_type == 'solid' else None
            if isinstance(fill, str) and fill not in ('00000000',):
                style.append('background:#%s' % fill[-6:])
            if cell.font and cell.font.bold:
                style.append('font-weight:700')
            if cell.font and cell.font.color and isinstance(cell.font.color.rgb, str):
                style.append('color:#%s' % cell.font.color.rgb[-6:])
            if cell.alignment and cell.alignment.horizontal in ('center', 'right'):
                style.append('text-align:%s' % cell.alignment.horizontal)
            span = ''
            if (r, c) in merged and merged[(r, c)]:
                rs, cs = merged[(r, c)]
                span = ' colspan="%d"' % cs if cs > 1 else ''
            text = html.escape(_fmt(cell)).replace('\n', ' ')
            out.append('<td data-r="%d" data-c="%d"%s style="%s">%s</td>' % (r, c, span, ';'.join(style), text))
        out.append('</tr>')
    out.append('</table></body></html>')
    page.set_content(''.join(out))
    page.wait_for_timeout(300)
    boxes = {}
    for td in page.locator('td').all():
        t = (td.text_content() or '').strip()
        if t and t not in boxes:
            boxes[t] = td.bounding_box()
    page.screenshot(path=png_path, full_page=False)
    return boxes, page


def column_box(page, row, col, last_row):
    a = page.locator('td[data-r="%d"][data-c="%d"]' % (row, col)).bounding_box()
    b = page.locator('td[data-r="%d"][data-c="%d"]' % (last_row, col)).bounding_box()
    if not a or not b:
        return a
    return {'x': a['x'], 'y': a['y'], 'width': a['width'], 'height': b['y'] + b['height'] - a['y']}
