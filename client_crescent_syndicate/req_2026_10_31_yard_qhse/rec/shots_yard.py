"""Marked screenshots of the Yard and QHSE fixes (crescent_prod on :8069)."""
import json, os, subprocess, sys
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec')
from playwright.sync_api import sync_playwright
from annotate import annotate
HERE = os.path.dirname(os.path.abspath(__file__))
S = json.load(open(os.path.join(HERE, 'seed.json')))
BASE = 'http://127.0.0.1:8069'
OUT = os.path.expanduser('~/Downloads/Crescent_Yard_QHSE_Fixes_31_October/screenshots')
FILES = os.path.join(OUT, '..', 'files')
os.makedirs(OUT, exist_ok=True); os.makedirs(FILES, exist_ok=True)
GM = 'dev_garage_management'

def box(page, s, last=False):
    l = page.locator(s); l = l.last if last else l.first
    return l.bounding_box() if l.count() else None

def union(*b):
    b = [x for x in b if x]
    if not b: return None
    x0 = min(i['x'] for i in b); y0 = min(i['y'] for i in b)
    x1 = max(i['x'] + i['width'] for i in b); y1 = max(i['y'] + i['height'] for i in b)
    return {'x': x0, 'y': y0, 'width': x1 - x0, 'height': y1 - y0}

def shot(page, name, title, marks):
    p = os.path.join(OUT, name); page.mouse.move(720, 12); page.wait_for_timeout(400)
    page.screenshot(path=p); annotate(p, title, marks); print('saved', name, flush=True)

def go(page, path, wait='.o_form_view'):
    page.goto(BASE + path); page.wait_for_selector(wait, timeout=60000); page.wait_for_timeout(1500)

def tab(page, name):
    page.locator(f'.o_notebook a.nav-link:text-is("{name}")').first.click(); page.wait_for_timeout(800)

def click(page, name):
    page.locator(f'button[name={name}]').first.click(); page.wait_for_timeout(1800)

def download(page, fn):
    with page.expect_download(timeout=180000) as d:
        fn()
    p = os.path.join(FILES, d.value.suggested_filename); d.value.save_as(p); return p

def rpc(page, model, method, args, kwargs=None):
    return page.evaluate("""async ([m, f, a, k]) => { const r = await fetch('/web/dataset/call_kw/' + m + '/' + f, {method:'POST',headers:{'Content-Type':'application/json'},
      body: JSON.stringify({jsonrpc:'2.0',method:'call',params:{model:m,method:f,args:a,kwargs:k||{}}})}); return (await r.json()).result; }""", [model, method, args, kwargs or {}])

with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True)
    ctx = b.new_context(viewport={'width': 1440, 'height': 900}, timezone_id='Asia/Karachi', accept_downloads=True)
    page = ctx.new_page()
    page.goto(BASE + '/web/login'); page.fill('input[name=login]', 'admin'); page.fill('input[name=password]', 'admin')
    page.click('form.oe_login_form button[type=submit]'); page.wait_for_url('**/odoo**', timeout=120000)

    # 1 attendees
    for key, action, label, n1, n2 in (('yard_meeting', f'{GM}.action_yard_meeting_calendar', 'Yard', '01', '02'),
                                        ('qhse_meeting', 'dev_garage_workshop.action_qhsc_meeting_calendar', 'QHSE', '03', '04')):
        go(page, f'/odoo/action-{action}/{S[key]}')
        page.locator('button:has-text("EMAIL")').first.click(); page.wait_for_timeout(2500)
        shot(page, f'{n1}_{label}_meeting_attendees_on_email.png', f'{label} Meeting: every staff member selected is now on the meeting email', [
            (box(page, '.modal .o_field_many2many_tags_email, .modal div[name=partner_ids]'), 'All attendees')])
        page.locator('.modal button:has-text("Discard"), .modal .btn-close').first.click(); page.wait_for_timeout(1000)
        click(page, 'action_create_job_card'); page.wait_for_selector('.o_form_view div[name=desc]'); page.wait_for_timeout(1200)
        shot(page, f'{n2}_{label}_create_request_opens_job_card.png', f'{label} Meeting: Create Request no longer shows "Contacts require a name"; the job card opens', [
            (box(page, 'div[name=desc]'), 'Job card from the meeting'), (box(page, 'div[name=customer_id]'), 'Customer: the company')])
    # 2 expense
    go(page, f'/odoo/action-{GM}.action_yard_expense/{S["expense"]}')
    shot(page, '05_Yard_expense_fields_removed.png', 'Yard Expense: Account and Expense Type removed', [
        (union(box(page, 'div[name=vendor_id]'), box(page, 'div[name=bill_id]')), 'No Account'), (union(box(page, 'div[name=date]'), box(page, 'div[name=job_id]')), 'No Expense Type')])
    for n in ('action_confirm', 'action_to_approve', 'action_approve', 'action_create_vendor_bill'):
        click(page, n)
    rec = rpc(page, 'yard.expense', 'read', [[S['expense']], ['bill_id', 'sr_no']])[0]
    go(page, f'/odoo/action-account.action_move_in_invoice_type/{rec["bill_id"][0]}')
    shot(page, '06_Bill_reference_and_lines.png', f'Vendor bill: Bill Reference {rec["sr_no"]}; lines carry the quantity and price from the expense', [
        (box(page, 'div[name=ref]'), 'Expense number'), (box(page, '.o_field_widget[name=invoice_line_ids]'), 'Lines with amounts')])
    click(page, 'action_post'); page.wait_for_timeout(800)
    tab(page, 'Journal Items')
    shot(page, '07_Bill_posted_not_paid.png', 'Confirmed bill: real debit and credit, and it stays Not Paid', [
        (box(page, '.o_field_widget[name=line_ids]'), 'Debit / Credit'), (box(page, '.ribbon, .o_widget_web_ribbon'), '')])
    go(page, f'/odoo/action-dev_vehicle_incident.action_qhsc_expense/{S["qhse_expense"]}')
    for n in ('action_confirm', 'action_to_approve', 'action_approve', 'action_create_vendor_bill'):
        if page.locator(f'button[name={n}]').count(): click(page, n)
    rec = rpc(page, 'qhsc.expense', 'read', [[S['qhse_expense']], ['bill_id', 'sr_no']])[0]
    go(page, f'/odoo/action-account.action_move_in_invoice_type/{rec["bill_id"][0]}')
    shot(page, '08_QHSE_bill_reference.png', f'QHSE Expense: Bill Reference {rec["sr_no"]}', [(box(page, 'div[name=ref]'), 'QHSE expense number')])
    # 3 job card
    go(page, f'/odoo/action-{GM}.action_machine_repair_request_1/{S["card"]}')
    shot(page, '09_Job_card_analytic_no_project.png', 'Job Card: Analytic Account added; Project and Close Date are no longer required', [
        (box(page, 'div[name=analytic_account_id]'), 'Analytic Account'), (box(page, 'div[name=project_id]'), 'Project: optional'), (box(page, 'div[name=close_date]'), 'Close Date: open')])
    click(page, 'action_assign_request'); click(page, 'action_confirm_request'); click(page, 'action_process_request')
    shot(page, '10_Job_card_starts_without_project.png', 'Assign, Confirm and Process work with no Project and no Close Date', [
        (box(page, '.o_statusbar_status'), 'In Process'), (box(page, 'div[name=close_date]'), 'Still editable')])
    tab(page, 'Consume Parts')
    page.locator('.o_field_widget[name=product_lines] thead').evaluate("e => e.scrollIntoView({block:'center'})"); page.wait_for_timeout(500)
    shot(page, '11_Consume_parts_no_prices.png', 'Consume Parts: prices hidden', [(box(page, '.o_field_widget[name=product_lines] thead'), 'No Price or Subtotal')])
    tab(page, 'Service Charge')
    page.locator('.o_field_widget[name=service_product_lines] a:has-text("Add a line")').first.click(); page.wait_for_timeout(800)
    i = page.locator('.o_field_widget[name=service_product_lines] td[name=product_id] input').first
    i.fill('Service'); page.wait_for_timeout(1500)
    shot(page, '12_Service_charge_search.png', 'Service Charge: searching "Service" now finds the service products', [(box(page, '.o-autocomplete--dropdown-menu'), 'Results')])
    page.locator('.o-autocomplete--dropdown-item').first.click(); page.wait_for_timeout(800)
    page.locator('.o_field_widget[name=service_product_lines] td[name=price] input').first.fill('5000'); page.wait_for_timeout(300)
    page.locator('.o_form_button_save').first.click(); page.wait_for_timeout(1800)
    click(page, 'action_create_diagnostic'); click(page, 'action_create_workorder'); click(page, 'action_done_request'); page.wait_for_timeout(1500)
    shot(page, '13_Job_card_done_cost_items_reset.png', 'Done job card: costs posted to the analytic account; an administrator can reset it', [
        (box(page, 'button[name=action_view_analytic_lines]'), 'Cost Items'), (box(page, 'button[name=action_reset_done_request]'), 'Reset Job Card')])
    click(page, 'action_view_analytic_lines'); page.wait_for_selector('.o_list_view'); page.wait_for_timeout(1200)
    shot(page, '14_Analytic_cost_items.png', 'Cost items on the job card analytic account: parts and services', [(box(page, '.o_list_table'), 'Cost centre items')])
    # 4 report
    def report(mode):
        page.goto(BASE + f'/odoo/action-{GM}.action_consumed_parts_report_wizard'); page.wait_for_selector('.modal div[name=group_by]'); page.wait_for_timeout(1000)
        if page.locator('.o_datetime_picker').count():
            page.locator('.modal .modal-title, .modal header').first.click(); page.wait_for_timeout(300)
        page.locator(f'.modal div[name=group_by] input[data-value={mode}]').first.click(); page.wait_for_timeout(400)
    report('vehicle')
    shot(page, '15_Consumed_parts_wizard.png', 'Yard Management > Reporting > Consumed Parts: by Job Card or by Vehicle, as PDF or Excel', [(box(page, '.modal div[name=group_by]'), 'Report By'), (box(page, '.modal footer'), 'PDF / Excel')])
    pdf = download(page, lambda: page.locator('.modal footer button[name=action_print_pdf]').first.click())
    subprocess.run(['pdftoppm','-png','-r','130','-f','1','-l','1','-singlefile',pdf,os.path.join(OUT,'16_Consumed_parts_by_vehicle')],check=True)
    annotate(os.path.join(OUT,'16_Consumed_parts_by_vehicle.png'),'Consumed parts by vehicle: job card history, with the parts used on each card',[]); print('saved 16')
    os.rename(pdf, os.path.join(FILES, 'Consumed_Parts_by_Vehicle.pdf'))
    report('job_card')
    pdf = download(page, lambda: page.locator('.modal footer button[name=action_print_pdf]').first.click())
    subprocess.run(['pdftoppm','-png','-r','130','-f','1','-l','1','-singlefile',pdf,os.path.join(OUT,'17_Consumed_parts_by_job_card')],check=True)
    annotate(os.path.join(OUT,'17_Consumed_parts_by_job_card.png'),'Consumed parts by job card: job card number and the parts consumed',[]); print('saved 17')
    os.rename(pdf, os.path.join(FILES, 'Consumed_Parts_by_Job_Card.pdf'))
    download(page, lambda: page.locator('.modal footer button[name=action_print_excel]').first.click())
    b.close()
