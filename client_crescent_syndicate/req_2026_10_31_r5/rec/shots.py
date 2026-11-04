import json, os, sys
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec')
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/client_crescent_syndicate/req_2026_10_30/rec')
from playwright.sync_api import sync_playwright
from annotate import annotate
from xlsx_preview import render, column_box
HERE = os.path.dirname(os.path.abspath(__file__))
S = json.load(open(os.path.join(HERE, 'seed.json')))
BASE = 'http://127.0.0.1:8069'
OUT = os.path.expanduser('~/Downloads/Crescent_Analytic_Export_Fix_31_October/screenshots')
FILES = os.path.join(OUT, '..', 'files')
os.makedirs(OUT, exist_ok=True); os.makedirs(FILES, exist_ok=True)
def box(p, s):
    l = p.locator(s).first
    return l.bounding_box() if l.count() else None
def shot(p, n, t, m):
    f = os.path.join(OUT, n); p.mouse.move(720, 12); p.wait_for_timeout(400); p.screenshot(path=f); annotate(f, t, m); print('saved', n, flush=True)
with sync_playwright() as pw:
    b = pw.chromium.launch(channel='chrome', headless=True)
    ctx = b.new_context(viewport={'width': 1440, 'height': 900}, timezone_id='Asia/Karachi', accept_downloads=True)
    page = ctx.new_page()
    page.goto(BASE + '/web/login'); page.fill('input[name=login]', 'admin'); page.fill('input[name=password]', 'admin')
    page.click('form.oe_login_form button[type=submit]'); page.wait_for_url('**/odoo**', timeout=120000)
    # part request -> PO
    page.goto(BASE + f'/odoo/action-dev_employee_purchase_request.action_purchase_request/{S["request"]}')
    page.wait_for_selector('.o_form_view', timeout=60000); page.wait_for_timeout(1500)
    shot(page, '01_Part_request_analytic.png', 'Part Request from a job card shows the job card analytic account', [(box(page, 'div[name=job_analytic_account_id]'), 'Analytic account')])
    page.locator('button[name=create_purchase_order]').first.click(); page.wait_for_selector('.modal div[name=partner_id]'); page.wait_for_timeout(800)
    i = page.locator('.modal div[name=partner_id] input').first; i.click(); i.fill('PETRO TRADE'); page.wait_for_timeout(1000)
    page.locator('.o-autocomplete--dropdown-item').first.click(); page.wait_for_timeout(500)
    page.locator('.modal footer button[name=create_purchase_order]').first.click(); page.wait_for_timeout(2500)
    po = page.evaluate("""async (id) => { const r = await fetch('/web/dataset/call_kw/purchase.request.products/search_read',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({jsonrpc:'2.0',method:'call',params:{model:'purchase.order',method:'search_read',args:[[['repair_request_id','!=',false]]],kwargs:{fields:['id','name','repair_request_id'],order:'id desc',limit:1}}})}); return (await r.json()).result; }""", S['request'])[0]
    print('PO', po, flush=True)
    page.goto(BASE + f'/odoo/action-purchase.purchase_rfq/{po["id"]}'); page.wait_for_selector('.o_form_view', timeout=60000); page.wait_for_timeout(1500)
    shot(page, '02_Purchase_order_analytic.png', 'Purchase Order: the job card analytic account comes through, on the order and on every line', [
        (box(page, 'div[name=job_analytic_account_id]'), 'Job Card Analytic Account'), (box(page, 'th[data-name=analytic_distribution]'), 'Analytic on lines')])
    # yard expense
    page.goto(BASE + f'/odoo/action-dev_garage_management.action_yard_expense/{S["expense"]}')
    page.wait_for_selector('.o_form_view', timeout=60000); page.wait_for_timeout(1500)
    i = page.locator('div[name=job_id] input').first; i.click(); i.fill(S['card_name']); page.wait_for_timeout(1000)
    page.locator('.o-autocomplete--dropdown-item').first.click(); page.wait_for_timeout(1200)
    shot(page, '03_Yard_expense_analytic_from_job.png', 'Yard Expense: choose the Job, and its Analytic Account fills in on the expense and on every line', [
        (box(page, 'div[name=analytic_account_id]'), 'From the job card'), (box(page, 'th[data-name=analytic_account_id]'), 'On every line')])
    page.locator('.o_form_button_save').first.click(); page.wait_for_timeout(1000)
    for n in ('action_confirm', 'action_to_approve', 'action_approve', 'action_create_vendor_bill'):
        page.locator(f'button[name={n}]').first.click(); page.wait_for_timeout(1300)
    bill = page.evaluate("""async (id) => { const r = await fetch('/web/dataset/call_kw/yard.expense/read',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({jsonrpc:'2.0',method:'call',params:{model:'yard.expense',method:'read',args:[[id],['bill_id']],kwargs:{}}})}); return (await r.json()).result[0].bill_id[0]; }""", S['expense'])
    page.goto(BASE + f'/odoo/action-account.action_move_in_invoice_type/{bill}'); page.wait_for_selector('.o_form_view', timeout=60000); page.wait_for_timeout(1500)
    shot(page, '04_Yard_bill_analytic.png', 'The vendor bill lines carry the same analytic account', [(box(page, 'th[data-name=analytic_distribution]'), 'Analytic')])
    # export
    page.goto(BASE + '/odoo/action-hr_attendance.hr_attendance_management_action'); page.wait_for_selector('.o_list_view', timeout=60000); page.wait_for_timeout(1500)
    a = page.locator('.o_searchview_facet:has-text("To Approve") .o_facet_remove')
    if a.count(): a.first.click(); page.wait_for_timeout(1200)
    page.locator('.o_searchview_input').fill('Head Office'); page.wait_for_timeout(800)
    page.locator('.o_searchview_autocomplete .o-dropdown-item, .o_searchview_autocomplete li').filter(has_text='Check In Device').first.click(); page.wait_for_timeout(2000)
    shot(page, '05_Management_list.png', 'Attendances > Management: Employee Code, Check In Date and Time, Check Out Date and Time, devices, Late (min), sorted by employee', [
        (box(page, 'th[data-name=dotbd_employee_code]'), 'Code'), (box(page, 'th[data-name=check_in_date]'), 'Date'), (box(page, 'th[data-name=check_in_time]'), 'Time')])
    page.locator('thead .o_list_record_selector input').first.check(force=True); page.wait_for_timeout(800)
    page.screenshot(path=os.path.join(HERE,'dbg.png'))
    page.locator('.o_selection_box button, .o_list_selection_box button, .o_list_select_domain, a').filter(has_text='Select all').first.click(); page.wait_for_timeout(900)
    page.locator('.o_cp_action_menus button').first.click(); page.wait_for_timeout(600)
    page.locator('.o-dropdown--menu .dropdown-item:has-text("Export")').first.click(); page.wait_for_selector('.modal .o_exported_lists_select, .modal select'); page.wait_for_timeout(1000)
    print('dialog', page.locator('.modal select').evaluate_all("s=>s.map(x=>[...x.options].map(o=>o.text))"), flush=True)
    sel = page.locator('.modal .o_exported_lists_select')
    sel.select_option(label='Attdance Reports'); page.wait_for_timeout(1500)
    shot(page, '06_Export_template.png', 'Export with the saved template: the columns are already updated', [(box(page, '.modal .o_fields_list'), 'Date, time, late minutes, devices')])
    with page.expect_download(timeout=120000) as d:
        page.locator('.modal footer button:has-text("Export")').first.click()
    path = os.path.join(FILES, 'Attendance_Export_Head_Office.xlsx'); d.value.save_as(path)
    pv = ctx.new_page(); pv.set_viewport_size({'width': 1440, 'height': 900})
    f = os.path.join(OUT, '07_Exported_file.png')
    render(pv, path, f, 'Management > Export > Attdance Reports (all Head Office records selected)', max_rows=30)
    annotate(f, 'The exported file: one row per attendance, no blank rows, date and time separate, late minutes, sorted by employee', [
        (column_box(pv, 1, 2, 30), 'Sorted'), (column_box(pv, 1, 7, 30), 'Late min')])
    print('saved 07', flush=True)
    b.close()
import openpyxl
ws = openpyxl.load_workbook(path).active
rows = list(ws.iter_rows(values_only=True))
print('HEAD', rows[0]); print('ROWS', len(rows)-1, 'blank rows', sum(1 for r in rows[1:] if not r[0] and not r[1]))
names = [r[1] for r in rows[1:]]
changes = sum(1 for a, c in zip(names, names[1:]) if a != c); print('distinct', len(set(names)), 'name changes', changes)
print(rows[1]); print(rows[2])
