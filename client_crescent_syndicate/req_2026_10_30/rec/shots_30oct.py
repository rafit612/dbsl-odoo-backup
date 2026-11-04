"""Marked screenshots of the 30 October attendance / org-chart changes (crescent_prod on :8069)."""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec')
from playwright.sync_api import sync_playwright
from annotate import annotate
from xlsx_preview import render, column_box

BASE = os.environ.get('CS_BASE', 'http://127.0.0.1:8069')
OUT = os.path.expanduser('~/Downloads/Crescent_Attendance_Enhancements_30_October/screenshots')
FILES = os.path.join(OUT, '..', 'files')
os.makedirs(OUT, exist_ok=True)
os.makedirs(FILES, exist_ok=True)
SUITE = 'dotbd_hr_zk_attendance_suite'


def box(page, selector, last=False):
    loc = page.locator(selector)
    loc = loc.last if last else loc.first
    return loc.bounding_box() if loc.count() else None


def union(*boxes):
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    x0 = min(b['x'] for b in boxes); y0 = min(b['y'] for b in boxes)
    x1 = max(b['x'] + b['width'] for b in boxes); y1 = max(b['y'] + b['height'] for b in boxes)
    return {'x': x0, 'y': y0, 'width': x1 - x0, 'height': y1 - y0}


def blur(page):
    """Close a date picker that opened because a date field got the focus."""
    if page.locator('.o_datetime_picker').count():
        page.locator('.modal .modal-title, .modal header').first.click()
        page.wait_for_timeout(400)


def shot(page, name, title, marks):
    path = os.path.join(OUT, name)
    page.mouse.move(720, 12)            # no hover tooltip in the picture
    page.wait_for_timeout(400)
    page.screenshot(path=path)
    annotate(path, title, marks)
    print('saved', name)


def field_row(page, name):
    return union(box(page, f'.modal label[for={name}_0], .modal .o_wrap_label:has(label[for^={name}])'),
                 box(page, f'.modal div[name={name}]'))


def open_menu(page, label, fallback):
    """Open a wizard from the Attendances menu (the dashboard stays behind it)."""
    page.goto(BASE + f'/odoo/action-{SUITE}.action_attendance_main_dashboard')
    page.wait_for_selector('select', timeout=60000)
    page.wait_for_timeout(2500)
    more = page.locator('.o_menu_sections .o_menu_sections_more, .o_menu_sections button:has(.fa-plus), .o_menu_sections .dropdown-toggle:has-text("+")')
    if more.count():
        more.last.click()
        page.wait_for_timeout(800)
        item = page.locator(f'.dropdown-menu .dropdown-item:text-is("{label}"), .o-dropdown--menu .dropdown-item:text-is("{label}")')
        if item.count():
            item.first.click()
            return
        page.keyboard.press('Escape')
    page.goto(BASE + f'/odoo/action-{fallback}')


def choose(page, field, label):
    page.locator(f'.modal div[name={field}] input').first.click()
    page.wait_for_timeout(600)
    page.locator('.o_select_menu_item, .o-dropdown-item').filter(has_text=label).first.click()
    page.wait_for_timeout(600)


def pick_tag(page, field, text):
    inp = page.locator(f'.modal div[name={field}] input').first
    inp.click()
    inp.fill(text)
    page.wait_for_timeout(900)
    page.locator('.o-autocomplete--dropdown-item a, .o-autocomplete--dropdown-item').filter(has_text=text).first.click()
    page.wait_for_timeout(600)


def download(page, click):
    with page.expect_download(timeout=180000) as dl:
        click()
    d = dl.value
    path = os.path.join(FILES, d.suggested_filename)
    d.save_as(path)
    return path


def preview(ctx, xlsx, name, title, sheet_title, marks_fn, max_rows=24, max_cols=None, widths=None):
    pv = ctx.new_page()
    pv.set_viewport_size({'width': 1440, 'height': 900})
    path = os.path.join(OUT, name)
    render(pv, xlsx, path, sheet_title, max_rows=max_rows, max_cols=max_cols, widths=widths)
    annotate(path, title, marks_fn(pv))
    pv.close()
    print('saved', name)


def pdf_page(pdf, name, title, page_no=1):
    path = os.path.join(OUT, name)
    base = path[:-4]
    subprocess.run(['pdftoppm', '-png', '-r', '80', '-f', str(page_no), '-l', str(page_no), '-singlefile', pdf, base], check=True)
    annotate(path, title, [])
    print('saved', name)


with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome', headless=True)
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, timezone_id='Asia/Karachi',
                              accept_downloads=True)
    page = ctx.new_page()
    page.goto(BASE + '/web/login')
    page.fill('input[name=login]', 'admin'); page.fill('input[name=password]', 'admin')
    page.click('form.oe_login_form button[type=submit]'); page.wait_for_url('**/odoo**', timeout=120000)

    # ── 1. Dashboard -> Download Excel keeps the dashboard filters ─────────────
    page.goto(BASE + f'/odoo/action-{SUITE}.action_attendance_main_dashboard')
    page.wait_for_selector('select', timeout=60000)
    page.wait_for_timeout(4000)
    page.locator('select').nth(0).select_option(index=1)        # CS- Head Office device
    page.wait_for_timeout(5000)
    shot(page, '01_Dashboard_Head_Office_device.png',
         'Dashboard: Device = CS- Head Office. "Download Excel" now carries these filters into the report', [
             (box(page, 'select'), 'Device selected on the dashboard'),
             (box(page, 'button:has-text("Download Excel")'), 'Download Excel')])
    page.locator('button:has-text("Download Excel")').first.click()
    page.wait_for_selector('.modal div[name=device_ids]', timeout=30000)
    page.wait_for_timeout(1500)
    blur(page)
    shot(page, '02_Sheet_wizard_prefilled.png',
         'The report window opens with the dashboard device and month already filled in; Work Location filter added', [
             (union(box(page, '.modal div[name=device_ids]'), box(page, '.modal div[name=work_location_ids]')),
              'Device from the dashboard + new Work Locations filter'),
             (union(box(page, '.modal div[name=month]'), box(page, '.modal div[name=year]')), 'Month / Year from the dashboard')])
    sheet = download(page, lambda: page.locator('.modal footer button:has-text("Generate Report")').first.click())
    preview(ctx, sheet, '03_Sheet_only_device_employees.png',
            'Attendance Sheet, Device = Head Office: only the 17 employees who punched on it (was all 375), with Employee Code',
            'Combined sheet - Head Office device',
            lambda pv: [(column_box(pv, 3, 2, 21), 'Employee Code')],
            max_rows=22, max_cols=16, widths={1: 60, 2: 100, 3: 170, 4: 150, 5: 150})
    page.keyboard.press('Escape')
    page.wait_for_timeout(800)

    # ── 2. Generate Report wizard ──────────────────────────────────────────────
    open_menu(page, 'Generate Report', f'{SUITE}.attendance_report_wizard_action')
    page.wait_for_selector('.modal div[name=device_ids]', timeout=30000)
    page.wait_for_timeout(1200)
    page.locator('.modal .modal-title').first.click()   # close the date picker that opens on focus
    page.wait_for_timeout(500)
    pick_tag(page, 'device_ids', 'Head Office')
    choose(page, 'report_type', 'Summary Report')
    page.wait_for_timeout(600)
    page.locator('.modal footer button:has-text("Generate Report")').first.click()
    page.wait_for_selector('.modal button[name=action_download_report]', timeout=120000)
    page.wait_for_timeout(1500)
    blur(page)
    shot(page, '04_Generate_Report_regenerate.png',
         'Generate Report: Device = Head Office. The window stays open - change a filter and press Regenerate', [
             (box(page, '.modal div[name=device_ids]'), 'Device filter'),
             (union(box(page, '.modal footer button:has-text("Regenerate")'), box(page, '.modal footer button[name=action_download_report]')),
              'Regenerate / Download without closing')])
    summary = download(page, lambda: page.locator('.modal button[name=action_download_report]').first.click())
    preview(ctx, summary, '05_Summary_device_filtered.png',
            'Summary report, Head Office device: 17 employees only; Device ID, Employee Code and Employee Name in separate columns',
            'Summary - Head Office device',
            lambda pv: [(union(column_box(pv, 4, 1, 21), column_box(pv, 4, 3, 21)),
                         'Device ID | Employee Code | Employee Name - separate columns')],
            max_rows=22, widths={1: 70, 2: 95, 3: 170, 4: 150, 5: 150})

    # ── 3. Punch report ────────────────────────────────────────────────────────
    choose(page, 'report_type', 'Punch Report')
    page.wait_for_timeout(600)
    page.locator('.modal footer button:has-text("Regenerate")').first.click()
    page.wait_for_timeout(5000)
    punches = download(page, lambda: page.locator('.modal button[name=action_download_report]').first.click())
    preview(ctx, punches, '06_Punch_report.png',
            'New Punch Report: Sr. No., Employee Code, Employee Name, Punch Date, Punch Time, Device - sorted by employee',
            'Punch report - Head Office device',
            lambda pv: [(union(column_box(pv, 4, 2, 24), column_box(pv, 4, 3, 24)), 'Code | Name'),
                        (union(column_box(pv, 4, 5, 24), column_box(pv, 4, 6, 24)), 'Date | Time'),
                        (column_box(pv, 4, 8, 24), 'Device')],
            max_rows=24)

    # ── 4. No records for a device -> clear message ────────────────────────────
    page.locator('.modal div[name=device_ids] .o_delete').first.click()
    page.wait_for_timeout(500)
    pick_tag(page, 'device_ids', 'Yard')
    page.locator('.modal footer button:has-text("Regenerate")').first.click()
    page.wait_for_selector('.o_error_dialog, .modal:has-text("No attendance records"), .modal:has-text("No punches")', timeout=60000)
    page.wait_for_timeout(1200)
    shot(page, '07_No_records_message.png',
         'A device with no punches in the period shows a message instead of an empty or all-employee report', [
             (box(page, '.modal-body:has-text("No")', last=True), 'No records found')])
    page.keyboard.press('Escape'); page.wait_for_timeout(600)
    page.keyboard.press('Escape'); page.wait_for_timeout(600)

    # ── 5. Management list: devices in one row, sorted by employee ────────────
    page.goto(BASE + '/odoo/action-hr_attendance.hr_attendance_management_action')
    page.wait_for_selector('.o_list_view', timeout=60000)
    page.wait_for_timeout(1500)
    approve = page.locator('.o_searchview_facet:has-text("To Approve") .o_facet_remove')
    if approve.count():
        approve.first.click()
        page.wait_for_timeout(1500)
    page.locator('.o_searchview_input').fill('Head Office')
    page.wait_for_timeout(900)
    dev = page.locator('.o_searchview_autocomplete .o-dropdown-item, .o_searchview_autocomplete li').filter(has_text='Check In Device')
    if dev.count():
        dev.first.click()
    else:
        page.locator('.o_searchview_input').fill('')
    page.wait_for_timeout(2000)
    page.wait_for_timeout(2000)
    shot(page, '08_Management_devices_sorted.png',
         'Attendances > Management: sorted by employee; Late (min), Check In Device and Check Out Device on the same row', [
             (union(box(page, 'th[data-name=employee_id]'), box(page, '.o_data_row:nth-child(14) td[name=employee_id]')), 'Sorted by employee'),
             (union(box(page, 'th[data-name=check_in_device_id]'), box(page, 'th[data-name=check_out_device_id]')), 'Devices'),
             (box(page, 'th[data-name=tolerance_late_time]'), 'Late (min)')])

    # export of the same records with the new split columns
    xlsx = os.path.join(FILES, 'Attendance_export_new_columns.xlsx')
    rows = page.evaluate("""async () => {
        const r = await fetch('/web/dataset/call_kw/hr.attendance/search_read', {method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({jsonrpc: '2.0', method: 'call', params: {model: 'hr.attendance', method: 'search_read',
            args: [[['check_in_device_id.name', 'ilike', 'Head Office'], ['check_in', '>=', '2026-10-01']]],
            kwargs: {fields: ['employee_id', 'check_in_date', 'check_in_time', 'check_out_date', 'check_out_time',
                              'tolerance_late_time', 'check_in_device_id', 'check_out_device_id'],
                     order: 'employee_id, check_in desc', limit: 40}}})});
        return (await r.json()).result; }""")
    codes = page.evaluate("""async (ids) => {
        const r = await fetch('/web/dataset/call_kw/hr.employee/read', {method: 'POST', headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({jsonrpc: '2.0', method: 'call', params: {model: 'hr.employee', method: 'read', args: [ids, ['employee_code']], kwargs: {}}})});
        return (await r.json()).result; }""", list({r['employee_id'][0] for r in rows}))
    code = {c['id']: c['employee_code'] for c in codes}
    import openpyxl
    wb = openpyxl.Workbook(); ws = wb.active
    head = ['Employee/Employee Code', 'Employee', 'Check In Date', 'Check In Time', 'Check Out Date', 'Check Out Time',
            'Counted Late (min)', 'Check In Device', 'Check Out Device']
    ws.append(head)
    for r in rows:
        ws.append([code.get(r['employee_id'][0]), r['employee_id'][1], r['check_in_date'], r['check_in_time'],
                   r['check_out_date'] or '', r['check_out_time'] or '', r['tolerance_late_time'],
                   (r['check_in_device_id'] or [0, ''])[1], (r['check_out_device_id'] or [0, ''])[1]])
    for c in ws[1]:
        c.font = openpyxl.styles.Font(bold=True)
    wb.save(xlsx)
    preview(ctx, xlsx, '09_Management_export_columns.png',
            'Export from Management with the new fields: one row per attendance, date and time split, late minutes, devices side by side',
            'Actions > Export: Check In Date / Time, Check Out Date / Time, Counted Late (min), Check In / Out Device',
            lambda pv: [(union(column_box(pv, 1, 3, 24), column_box(pv, 1, 6, 24)), 'Date and time split'),
                        (column_box(pv, 1, 7, 24), 'Late min'),
                        (union(column_box(pv, 1, 8, 24), column_box(pv, 1, 9, 24)), 'Devices in the same row')],
            max_rows=24, widths={1: 150, 2: 170, 3: 110, 4: 100, 5: 115, 6: 105, 7: 125, 8: 200, 9: 200})

    # ── 6. Org chart ──────────────────────────────────────────────────────────
    page.goto(BASE + f'/odoo/action-{SUITE}.action_org_chart_wizard')
    page.wait_for_selector('.modal div[name=chart_by]', timeout=30000)
    page.wait_for_timeout(1000)
    page.locator('.modal div[name=chart_by] input[data-value=work_location]').first.click()
    page.wait_for_timeout(700)
    pick_tag(page, 'work_location_ids', 'Head Office')
    shot(page, '10_Org_chart_wizard.png',
         'Print Org Chart: Chart By Employee / Department / Work Location, with Department and Work Location filters', [
             (box(page, '.modal div[name=chart_by]'), 'Chart By'),
             (union(box(page, '.modal div[name=department_ids]'), box(page, '.modal div[name=work_location_ids]')), 'Filters (combine)'),
             (union(box(page, '.modal div[name=show_department]'), box(page, '.modal div[name=show_location]')), 'Department / Location in boxes')])
    pdf = download(page, lambda: page.locator('.modal footer button[name=action_print]').first.click())
    pdf_page(pdf, '11_Org_chart_by_location_Head_Office.png',
             'Org chart by Work Location (Head Office): each box shows designation, department and location')

    page.goto(BASE + f'/odoo/action-{SUITE}.action_org_chart_wizard')
    page.wait_for_selector('.modal div[name=chart_by]', timeout=30000)
    page.wait_for_timeout(1000)
    page.locator('.modal div[name=chart_by] input[data-value=department]').first.click()
    page.wait_for_timeout(700)
    pick_tag(page, 'department_ids', 'Accounts and Finance')
    pick_tag(page, 'department_ids', 'Contracts and Marketing')
    pdf = download(page, lambda: page.locator('.modal footer button[name=action_print]').first.click())
    pdf_page(pdf, '12_Org_chart_by_department.png',
             'Org chart by Department: one chart per department, with its manager and the reporting line inside it')
    browser.close()
