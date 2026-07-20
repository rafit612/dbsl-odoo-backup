# -*- coding: utf-8 -*-
import base64
import csv
import html
import io
import json
import re
import zipfile
from xml.etree import ElementTree as ET

try:
    import openpyxl
except Exception:  # optional dependency
    openpyxl = None

try:
    import xlrd
except Exception:  # optional dependency
    xlrd = None

try:
    from docx import Document as DocxDocument
except Exception:  # optional dependency
    DocxDocument = None

try:
    from pptx import Presentation
except Exception:  # optional dependency
    Presentation = None

from odoo import http
from odoo.http import request


_NS = {
    'a': 'http://schemas.openxmlformats.org/drawingml/2006/main',
    'm': 'http://schemas.openxmlformats.org/officeDocument/2006/math',
    'r': 'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'rel': 'http://schemas.openxmlformats.org/package/2006/relationships',
    'ss': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main',
    'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    'table': 'urn:oasis:names:tc:opendocument:xmlns:table:1.0',
    'text': 'urn:oasis:names:tc:opendocument:xmlns:text:1.0',
}


def _html_page(title, body, extra_css=''):
    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>{html.escape(title or 'Preview')}</title>
<style>
:root {{ color-scheme: light dark; }}
body {{ margin: 0; padding: 18px; font-family: system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: #fff; color: #1f2937; }}
table {{ border-collapse: collapse; width: max-content; min-width: 100%; font-size: 13px; }}
th, td {{ border: 1px solid #d1d5db; padding: 7px 9px; min-width: 80px; vertical-align: top; }}
th {{ background: #f3f4f6; font-weight: 600; position: sticky; top: 0; z-index: 1; }}
pre {{ white-space: pre-wrap; word-break: break-word; font: 13px/1.5 ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
.o_dm_doc_text {{ max-width: 980px; margin: 0 auto; line-height: 1.7; }}
.o_dm_doc_text p {{ margin: 0 0 12px; }}
.o_dm_preview_note {{ background: #f8fafc; border: 1px solid #e5e7eb; border-radius: 8px; padding: 14px 16px; margin-bottom: 16px; color: #4b5563; }}
{extra_css}
</style>
</head>
<body>{body}</body>
</html>"""


def _safe_decode(raw):
    if raw is None:
        return ''
    for encoding in ('utf-8-sig', 'utf-8', 'latin-1'):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode('utf-8', errors='replace')


def _url_embed_src(url):
    """Return an iframe-friendly preview URL for common public links.

    We keep the original URL for the Open Link button, but use this preview
    source in the iframe so YouTube watch/short links work like a document
    preview instead of showing a blocked website frame.
    """
    url = (url or '').strip()
    if not url:
        return ''
    youtube_patterns = (
        r'(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/shorts/)([A-Za-z0-9_-]{6,})',
        r'youtube\.com/embed/([A-Za-z0-9_-]{6,})',
    )
    for pattern in youtube_patterns:
        match = re.search(pattern, url)
        if match:
            return f'https://www.youtube.com/embed/{match.group(1)}'
    return url


def _attachment_bytes(attachment):
    if not attachment:
        return b''
    try:
        if attachment.raw:
            return attachment.raw
    except Exception:
        pass
    data = attachment.datas or b''
    if isinstance(data, str):
        data = data.encode()
    try:
        return base64.b64decode(data)
    except Exception:
        return b''


def _col_to_number(cell_ref):
    letters = ''.join(ch for ch in (cell_ref or '') if ch.isalpha()).upper()
    number = 0
    for ch in letters:
        number = number * 26 + (ord(ch) - 64)
    return max(number, 1)


def _column_letter(number):
    result = ''
    number = max(int(number or 1), 1)
    while number:
        number, remainder = divmod(number - 1, 26)
        result = chr(65 + remainder) + result
    return result


def _shared_strings(zf):
    try:
        root = ET.fromstring(zf.read('xl/sharedStrings.xml'))
    except Exception:
        return []
    values = []
    for si in root.findall('ss:si', _NS):
        parts = [t.text or '' for t in si.findall('.//ss:t', _NS)]
        values.append(''.join(parts))
    return values


def _spreadsheet_page(title, sheet_names, active_sheet, rows, note=''):
    safe_title = html.escape(title or 'Spreadsheet')
    active_sheet = max(0, min(int(active_sheet or 0), max(len(sheet_names) - 1, 0)))
    max_cols = max((len(row) for row in rows), default=1)
    header_cells = ''.join(
        f'<th class="o_dm_col_header">{_column_letter(index)}</th>'
        for index in range(1, max_cols + 1)
    )
    body_rows = []
    for row_index, row in enumerate(rows, start=1):
        cells = []
        for col_index in range(max_cols):
            value = row[col_index] if col_index < len(row) else ''
            cells.append(
                f'<td data-cell="{_column_letter(col_index + 1)}{row_index}">{html.escape(str(value))}</td>'
            )
        body_rows.append(
            f'<tr><th class="o_dm_row_header">{row_index}</th>{"".join(cells)}</tr>'
        )
    tabs = []
    for index, sheet_name in enumerate(sheet_names or ['Sheet1']):
        active = ' active' if index == active_sheet else ''
        tabs.append(
            f'<a class="o_dm_sheet_tab{active}" href="?sheet={index}">{html.escape(sheet_name or f"Sheet{index + 1}")}</a>'
        )
    note_html = f'<div class="o_dm_preview_note">{html.escape(note)}</div>' if note else ''
    body = f'''
<div class="o_dm_sheet_app">
    <div class="o_dm_sheet_menubar">
        <span>File</span><span>Edit</span><span>View</span><span>Insert</span><span>Format</span><span>Data</span>
    </div>
    <div class="o_dm_sheet_toolbar">
        <button type="button">↶</button><button type="button">↷</button><button type="button">%</button>
        <select><option>10</option><option>11</option><option>12</option></select>
        <button type="button"><b>B</b></button><button type="button"><i>I</i></button>
        <button type="button">A</button><button type="button">▦</button>
        <button type="button">Filter</button>
    </div>
    <div class="o_dm_formula_bar"><span>fx</span><input value="" readonly="readonly" placeholder="Select a cell to view its value"/></div>
    {note_html}
    <div class="o_dm_sheet_grid_wrap">
        <table class="o_dm_sheet_grid">
            <thead><tr><th class="o_dm_corner"></th>{header_cells}</tr></thead>
            <tbody>{''.join(body_rows)}</tbody>
        </table>
    </div>
    <div class="o_dm_sheet_tabs">{''.join(tabs)}</div>
</div>
<script>
(function () {{
    const input = document.querySelector('.o_dm_formula_bar input');
    document.querySelectorAll('.o_dm_sheet_grid td').forEach((cell) => {{
        cell.addEventListener('click', () => {{
            document.querySelectorAll('.o_dm_sheet_grid td.o_dm_selected').forEach((el) => el.classList.remove('o_dm_selected'));
            cell.classList.add('o_dm_selected');
            input.value = cell.dataset.cell + '  ' + cell.textContent;
        }});
    }});
}})();
</script>'''
    css = '''
body { padding: 0; background: #f8fafc; color: #111827; overflow: hidden; }
.o_dm_sheet_app { height: 100vh; display: flex; flex-direction: column; font-size: 14px; }
.o_dm_sheet_menubar { height: 34px; display: flex; align-items: center; gap: 24px; padding: 0 12px; background: #ffffff; border-bottom: 1px solid #d8dee9; color: #1f2937; }
.o_dm_sheet_toolbar { min-height: 42px; display: flex; align-items: center; gap: 8px; padding: 5px 10px; background: #f3f4f6; border-bottom: 1px solid #d8dee9; }
.o_dm_sheet_toolbar button, .o_dm_sheet_toolbar select { height: 28px; min-width: 30px; border: 1px solid transparent; border-radius: 4px; background: transparent; color: #111827; }
.o_dm_sheet_toolbar button:hover, .o_dm_sheet_toolbar select:hover { border-color: #cbd5e1; background: #fff; }
.o_dm_formula_bar { height: 34px; display: flex; align-items: center; gap: 8px; padding: 4px 10px; background: #fff; border-bottom: 1px solid #d8dee9; }
.o_dm_formula_bar span { font-weight: 600; color: #64748b; }
.o_dm_formula_bar input { flex: 1; height: 26px; border: 1px solid #d8dee9; border-radius: 4px; padding: 0 8px; background: #fff; color: #111827; }
.o_dm_preview_note { margin: 8px 10px; padding: 8px 12px; }
.o_dm_sheet_grid_wrap { flex: 1; min-height: 0; overflow: auto; background: #fff; }
.o_dm_sheet_grid { border-collapse: collapse; width: max-content; min-width: 100%; font-size: 13px; }
.o_dm_sheet_grid th, .o_dm_sheet_grid td { border: 1px solid #dfe3eb; height: 28px; min-width: 110px; max-width: 280px; padding: 3px 7px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; background: #fff; }
.o_dm_sheet_grid .o_dm_corner, .o_dm_sheet_grid .o_dm_row_header, .o_dm_sheet_grid .o_dm_col_header { background: #f8fafc; color: #475569; font-weight: 600; text-align: center; position: sticky; z-index: 2; }
.o_dm_sheet_grid .o_dm_col_header { top: 0; }
.o_dm_sheet_grid .o_dm_row_header { left: 0; min-width: 46px; width: 46px; }
.o_dm_sheet_grid .o_dm_corner { top: 0; left: 0; min-width: 46px; width: 46px; z-index: 3; }
.o_dm_sheet_grid td.o_dm_selected { outline: 2px solid #00a09d; outline-offset: -2px; }
.o_dm_sheet_tabs { height: 36px; display: flex; align-items: center; gap: 4px; padding: 0 10px; background: #f8fafc; border-top: 1px solid #d8dee9; overflow-x: auto; }
.o_dm_sheet_tab { color: #0f766e; text-decoration: none; padding: 7px 12px; border-radius: 6px 6px 0 0; white-space: nowrap; }
.o_dm_sheet_tab.active { background: #ffffff; border: 1px solid #d8dee9; border-bottom-color: #ffffff; color: #0f766e; font-weight: 600; }
'''
    return _html_page(safe_title, body, css)


def _xlsx_to_html(raw, title, sheet_index=0):
    max_rows = 400
    max_cols = 80
    rows = []
    sheet_names = []

    if openpyxl:
        workbook = openpyxl.load_workbook(
            filename=io.BytesIO(raw), read_only=True, data_only=True)
        sheet_names = list(workbook.sheetnames)
        sheet_index = max(0, min(int(sheet_index or 0), len(sheet_names) - 1))
        worksheet = workbook[sheet_names[sheet_index]]
        for row_index, row in enumerate(worksheet.iter_rows(values_only=True), start=1):
            if row_index > max_rows:
                break
            values = ["" if value is None else value for value in row[:max_cols]]
            if any(str(value) for value in values):
                rows.append(values)
        try:
            workbook.close()
        except Exception:
            pass
    else:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            sheet_paths = sorted(name for name in zf.namelist() if re.match(r'xl/worksheets/sheet\d+\.xml$', name))
            if not sheet_paths:
                raise ValueError('No worksheet found')
            sheet_names = [f'Sheet {i + 1}' for i in range(len(sheet_paths))]
            sheet_index = max(0, min(int(sheet_index or 0), len(sheet_paths) - 1))
            shared = _shared_strings(zf)
            root = ET.fromstring(zf.read(sheet_paths[sheet_index]))
            for row_index, row in enumerate(root.findall('.//ss:sheetData/ss:row', _NS), start=1):
                if row_index > max_rows:
                    break
                cells = {}
                for c in row.findall('ss:c', _NS):
                    ref = c.attrib.get('r', '')
                    col = _col_to_number(ref)
                    if col > max_cols:
                        continue
                    value = ''
                    cell_type = c.attrib.get('t')
                    if cell_type == 's':
                        v = c.find('ss:v', _NS)
                        if v is not None and v.text and v.text.isdigit():
                            idx = int(v.text)
                            value = shared[idx] if idx < len(shared) else ''
                    elif cell_type == 'inlineStr':
                        value = ''.join(t.text or '' for t in c.findall('.//ss:t', _NS))
                    else:
                        v = c.find('ss:v', _NS)
                        value = v.text if v is not None and v.text is not None else ''
                    cells[col] = value
                if cells:
                    width = min(max(cells), max_cols)
                    rows.append([cells.get(col, '') for col in range(1, width + 1)])
    return _spreadsheet_page(title, sheet_names or ['Sheet1'], sheet_index, rows or [['']], 'Spreadsheet preview is read-only. Download the file to edit in Excel/LibreOffice.')


def _xls_to_html(raw, title, sheet_index=0):
    if not xlrd:
        raise ImportError('xlrd is required to preview legacy .xls files')
    workbook = xlrd.open_workbook(file_contents=raw)
    sheet_names = workbook.sheet_names() or ['Sheet1']
    sheet_index = max(0, min(int(sheet_index or 0), len(sheet_names) - 1))
    sheet = workbook.sheet_by_index(sheet_index)
    rows = []
    max_rows = min(sheet.nrows, 400)
    max_cols = min(sheet.ncols, 80)
    for row_index in range(max_rows):
        values = []
        for col_index in range(max_cols):
            cell = sheet.cell(row_index, col_index)
            value = cell.value
            if cell.ctype == xlrd.XL_CELL_DATE:
                try:
                    value = xlrd.xldate_as_datetime(value, workbook.datemode).isoformat(sep=' ')
                except Exception:
                    value = str(value)
            elif isinstance(value, float) and value.is_integer():
                value = int(value)
            values.append(value or '')
        if any(str(value) for value in values):
            rows.append(values)
    return _spreadsheet_page(title, sheet_names, sheet_index, rows or [['']], 'Legacy XLS preview is read-only. Download the file to edit locally.')


def _csv_to_html(raw, title, sheet_index=0):
    text = _safe_decode(raw)
    reader = csv.reader(io.StringIO(text))
    rows = []
    for row_index, row in enumerate(reader):
        if row_index >= 400:
            break
        rows.append(row[:80])
    return _spreadsheet_page(title, ['CSV'], 0, rows or [['']], 'CSV preview is read-only. Download the file to edit locally.')


def _ods_to_html(raw, title, sheet_index=0):
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        root = ET.fromstring(zf.read('content.xml'))
    tables = root.findall('.//table:table', _NS)
    sheet_names = [table.attrib.get('{%s}name' % _NS['table'], f'Sheet {i + 1}') for i, table in enumerate(tables)] or ['Sheet1']
    sheet_index = max(0, min(int(sheet_index or 0), len(tables) - 1 if tables else 0))
    rows = []
    if tables:
        table = tables[sheet_index]
        for row_index, row in enumerate(table.findall('table:table-row', _NS)):
            if row_index >= 300:
                break
            repeated_rows = min(int(row.attrib.get('{%s}number-rows-repeated' % _NS['table'], '1')), 3)
            row_values = []
            for cell in row.findall('table:table-cell', _NS)[:80]:
                repeated_cols = min(int(cell.attrib.get('{%s}number-columns-repeated' % _NS['table'], '1')), 8)
                value = ' '.join(''.join(p.itertext()) for p in cell.findall('text:p', _NS)).strip()
                row_values.extend([value] * repeated_cols)
            if any(row_values):
                for _i in range(repeated_rows):
                    rows.append(row_values)
    return _spreadsheet_page(title, sheet_names, sheet_index, rows or [['']], 'ODS preview is read-only. Download the file to edit locally.')


def _docx_to_html(raw, title, xml_path='word/document.xml'):
    paragraphs = []
    if DocxDocument:
        doc = DocxDocument(io.BytesIO(raw))
        for para in doc.paragraphs[:500]:
            text = para.text.strip()
            if text:
                paragraphs.append(f'<p>{html.escape(text)}</p>')
    else:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            root = ET.fromstring(zf.read(xml_path))
        for para in root.findall('.//w:p', _NS)[:500]:
            text = ''.join(t.text or '' for t in para.findall('.//w:t', _NS)).strip()
            if text:
                paragraphs.append(f'<p>{html.escape(text)}</p>')
    body = '<div class="o_dm_doc_text">' + ''.join(paragraphs) + '</div>'
    return _html_page(title, body)


def _pptx_to_html(raw, title):
    blocks = []
    if Presentation:
        presentation = Presentation(io.BytesIO(raw))
        for index, slide in enumerate(presentation.slides, start=1):
            if index > 60:
                break
            texts = []
            for shape in slide.shapes:
                if hasattr(shape, 'text') and shape.text:
                    texts.append(shape.text.strip())
            content = ' '.join(part for part in texts if part)
            if content:
                blocks.append(f'<h3>Slide {index}</h3><p>{html.escape(content)}</p>')
    else:
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            slides = sorted(name for name in zf.namelist() if re.match(r'ppt/slides/slide\d+\.xml$', name))
            for index, name in enumerate(slides[:60], start=1):
                root = ET.fromstring(zf.read(name))
                texts = [t.text or '' for t in root.findall('.//a:t', _NS)]
                content = ' '.join(part.strip() for part in texts if part.strip())
                if content:
                    blocks.append(f'<h3>Slide {index}</h3><p>{html.escape(content)}</p>')
    body = '<div class="o_dm_doc_text">' + ''.join(blocks) + '</div>'
    return _html_page(title, body)


def _odt_to_html(raw, title):
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        root = ET.fromstring(zf.read('content.xml'))
    paragraphs = []
    for para in root.findall('.//text:p', _NS)[:500]:
        text = ''.join(para.itertext()).strip()
        if text:
            paragraphs.append(f'<p>{html.escape(text)}</p>')
    body = '<div class="o_dm_doc_text">' + ''.join(paragraphs) + '</div>'
    return _html_page(title, body)


def _text_to_html(raw, title):
    text = _safe_decode(raw)
    return _html_page(title, f'<pre>{html.escape(text[:300000])}</pre>')


class DocumentShareController(http.Controller):

    def _get_shared_document(self, document_id, token):
        document = request.env['document.document'].sudo().browse(document_id)
        if not document.exists() or not document._is_share_valid(token):
            return None
        return document

    def _resolve_shared_file(self, document_id, token, file_id=None):
        """Return (root, target) where target is the shared doc itself or a
        file living inside the shared folder; None when access is invalid."""
        root = self._get_shared_document(document_id, token)
        if root is None:
            return None
        if file_id is None:
            return root, root
        if root.type != 'folder':
            return None
        file = request.env['document.document'].sudo().browse(file_id)
        if not file.exists() or not file.active \
                or not file._is_descendant_of(root):
            return None
        return root, file

    def _share_urls(self, root, token, target):
        base = f'/document/share/{root.id}/{token}'
        if target != root:
            base = f'{base}/file/{target.id}'
        return {
            'page': base,
            'content': f'{base}/content',
            'download': f'{base}/download',
            'preview_html': f'{base}/preview_html',
        }

    def _render_share_page(self, root, token, target):
        return request.render('document_management.share_page', {
            'document': target,
            'root': root,
            'token': token,
            'urls': self._share_urls(root, token, target),
            'embed_url': _url_embed_src(target.url)
            if target.type == 'url' else False,
            'res_company': (target.company_id
                            or request.env.company).sudo(),
        })

    def _document_preview_payload(self, document):
        attachment = document.attachment_id
        content_url = False
        download_url = False
        preview_url = False
        if attachment:
            content_url = f'/web/content/{attachment.id}?download=false'
            download_url = f'/web/content/{attachment.id}?download=true'
            if document.can_preview and document.preview_type in ('text', 'spreadsheet', 'office'):
                preview_url = f'/document_management/preview_content/{document.id}'
        elif document.type == 'url':
            preview_url = _url_embed_src(document.url)
        return {
            'id': document.id,
            'name': document.name,
            'type': document.type,
            'preview_type': document.preview_type,
            'can_preview': document.can_preview,
            'mimetype': document.mimetype or '',
            'file_extension': document.file_extension or '',
            'file_size_display': document.file_size_display or '',
            'content_url': content_url,
            'preview_url': preview_url or content_url,
            'download_url': download_url,
            'url': document.url or '',
            'owner': document.owner_id.name or '',
            'partner': document.partner_id.name or '',
            'folder': document.folder_id.name or '',
            'folder_id': document.folder_id.id or False,
            'tags': [{'id': tag.id, 'name': tag.name, 'color': tag.color}
                     for tag in document.tag_ids],
            'is_shared': document.is_shared,
            'share_url': document.share_url or '',
            'write_date': str(document.write_date or ''),
        }

    @http.route('/document/share/<int:document_id>/<string:token>',
                type='http', auth='public')
    def share_portal(self, document_id, token, node=None, **kwargs):
        document = self._get_shared_document(document_id, token)
        if document is None:
            return request.render(
                'document_management.share_link_invalid',
                {'res_company': request.env.company.sudo()})
        res_company = (document.company_id or request.env.company).sudo()
        if document.type == 'folder':
            # browse a (sub)folder of the shared tree
            current = document
            if node:
                candidate = request.env['document.document'].sudo().browse(
                    int(node))
                if candidate.exists() and candidate.type == 'folder' \
                        and candidate._is_descendant_of(document):
                    current = candidate
            children = current.children_ids.filtered('active').sorted(
                key=lambda d: (d.type != 'folder', (d.name or '').lower()))
            return request.render('document_management.share_folder_page', {
                'document': document,
                'current': current,
                'children': children,
                'token': token,
                'res_company': res_company,
            })
        return self._render_share_page(document, token, document)

    @http.route('/document/share/<int:document_id>/<string:token>'
                '/file/<int:file_id>',
                type='http', auth='public')
    def share_folder_file_page(self, document_id, token, file_id, **kwargs):
        resolved = self._resolve_shared_file(document_id, token, file_id)
        if resolved is None:
            return request.not_found()
        root, file = resolved
        return self._render_share_page(root, token, file)

    @http.route(['/document/share/<int:document_id>/<string:token>/content',
                 '/document/share/<int:document_id>/<string:token>'
                 '/file/<int:file_id>/content'],
                type='http', auth='public')
    def share_content(self, document_id, token, file_id=None, **kwargs):
        resolved = self._resolve_shared_file(document_id, token, file_id)
        if resolved is None or not resolved[1].attachment_id:
            return request.not_found()
        return request.env['ir.binary']._get_stream_from(
            resolved[1].attachment_id.sudo()).get_response(
                as_attachment=False)

    @http.route(['/document/share/<int:document_id>/<string:token>'
                 '/preview_html',
                 '/document/share/<int:document_id>/<string:token>'
                 '/file/<int:file_id>/preview_html'],
                type='http', auth='public')
    def share_preview_html(self, document_id, token, file_id=None, sheet=0,
                           **kwargs):
        resolved = self._resolve_shared_file(document_id, token, file_id)
        if resolved is None or not resolved[1].attachment_id:
            return request.not_found()
        page = self._build_preview_html(resolved[1], sheet=sheet)
        return request.make_response(
            page, headers=[('Content-Type', 'text/html; charset=utf-8')])

    @http.route('/document/share/<int:document_id>/<string:token>'
                '/file/<int:file_id>/download',
                type='http', auth='public')
    def share_folder_file_download(self, document_id, token, file_id,
                                   **kwargs):
        resolved = self._resolve_shared_file(document_id, token, file_id)
        if resolved is None or not resolved[1].attachment_id:
            return request.not_found()
        return request.env['ir.binary']._get_stream_from(
            resolved[1].attachment_id.sudo()).get_response(
                as_attachment=True)

    @http.route('/document/share/<int:document_id>/<string:token>/download',
                type='http', auth='public')
    def share_download(self, document_id, token, **kwargs):
        document = self._get_shared_document(document_id, token)
        if document is None or not document.attachment_id:
            return request.not_found()
        return request.env['ir.binary']._get_stream_from(
            document.attachment_id.sudo()).get_response(as_attachment=True)

    @http.route('/document_management/preview/<int:document_id>',
                type='http', auth='user')
    def preview_window(self, document_id, **kwargs):
        document = request.env['document.document'].browse(document_id)
        if not document.exists():
            return request.not_found()
        return request.render('document_management.preview_page', {
            'document': document,
            'preview': self._document_preview_payload(document),
            'res_company': (document.company_id or request.env.company).sudo(),
        })

    def _build_preview_html(self, document, sheet=0):
        raw = _attachment_bytes(document.attachment_id.sudo())
        extension = (document.file_extension or '').lower()
        title = document.name
        try:
            sheet_index = int(sheet or 0)
            if extension == 'csv':
                page = _csv_to_html(raw, title, sheet_index=sheet_index)
            elif extension == 'xlsx':
                page = _xlsx_to_html(raw, title, sheet_index=sheet_index)
            elif extension == 'xls':
                page = _xls_to_html(raw, title, sheet_index=sheet_index)
            elif extension == 'ods':
                page = _ods_to_html(raw, title, sheet_index=sheet_index)
            elif extension == 'docx':
                page = _docx_to_html(raw, title)
            elif extension == 'pptx':
                page = _pptx_to_html(raw, title)
            elif extension in ('odt', 'odp'):
                page = _odt_to_html(raw, title)
            else:
                page = _text_to_html(raw, title)
        except Exception:
            page = _html_page(title, (
                '<div class="o_dm_preview_note">'
                'Preview could not be generated for this file. '
                'Please download it to view locally.'
                '</div>'
            ))
        return page

    @http.route('/document_management/preview_content/<int:document_id>',
                type='http', auth='user')
    def preview_content(self, document_id, sheet=0, **kwargs):
        document = request.env['document.document'].browse(document_id)
        if not document.exists() or not document.attachment_id:
            return request.not_found()
        page = self._build_preview_html(document, sheet=sheet)
        return request.make_response(
            page, headers=[('Content-Type', 'text/html; charset=utf-8')])

    @http.route('/document_management/preview_data', type='jsonrpc', auth='user')
    def preview_data(self, document_id, **kwargs):
        document = request.env['document.document'].browse(int(document_id))
        if not document.exists():
            return {'error': 'Document not found'}
        return self._document_preview_payload(document)

    @http.route('/document_management/upload', type='http', auth='user',
                methods=['POST'], csrf=False)
    def upload_documents(self, **post):
        folder_id = post.get('folder_id') or False
        files = request.httprequest.files.getlist('files')
        created = []
        Document = request.env['document.document']
        for storage in files:
            content = storage.read()
            if not content:
                continue
            document = Document.create_from_upload(
                storage.filename,
                content,
                folder_id=folder_id,
                mimetype=storage.mimetype,
            )
            created.append({'id': document.id, 'name': document.name})
        return request.make_response(
            json.dumps({'count': len(created), 'documents': created}),
            headers=[('Content-Type', 'application/json')],
        )

    @http.route('/document_management/create_quick', type='jsonrpc', auth='user')
    def create_quick(self, action, name=None, folder_id=False, url=False, **kwargs):
        Document = request.env['document.document']
        if action == 'folder':
            document = Document.create_quick_document('folder', name=name or 'New Folder', folder_id=folder_id)
        elif action == 'link':
            document = Document.create_quick_document('url', name=name or url or 'New Link', folder_id=folder_id, url=url)
        elif action == 'request':
            document = Document.create_quick_document('binary', name=name or 'Requested Document', folder_id=folder_id)
        elif action == 'spreadsheet':
            document = Document.create_empty_spreadsheet(name=name, folder_id=folder_id)
        else:
            return {'error': 'Unsupported action'}
        return {'id': document.id, 'name': document.name}

    @http.route('/document_management/share_document', type='jsonrpc', auth='user')
    def share_document(self, document_id, **kwargs):
        document = request.env['document.document'].browse(int(document_id))
        if not document.exists() or document.type == 'folder':
            return {'error': 'Document not found'}
        document.is_shared = True
        return {'share_url': document.share_url}
