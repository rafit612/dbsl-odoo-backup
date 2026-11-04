"""Walkthrough of the analytic account on purchase orders and the Management export."""
import json, os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/client_crescent_syndicate/req_2026_10_30/rec')
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec')
os.environ.setdefault('GP_BASE', 'http://127.0.0.1:8069')
from rec import *  # noqa: F401,F403
from xlsx_preview import render, column_box
import narrate_cs  # noqa: F401
import narrate

S = json.load(open(os.path.join(HERE, 'seed.json')))
RAW = os.path.join(HERE, 'raw')
OUT_DIR = os.path.expanduser('~/Downloads/Crescent_Analytic_Export_Fix_31_October')
OUT = os.path.join(OUT_DIR, 'Crescent_Analytic_Export_Fix_31_October.mp4')
shutil.rmtree(RAW, ignore_errors=True)


def rpc(page, model, method, args, kwargs=None):
    return page.evaluate("""async ([m, f, a, k]) => { const r = await fetch('/web/dataset/call_kw/' + m + '/' + f, {method:'POST',headers:{'Content-Type':'application/json'},
      body: JSON.stringify({jsonrpc:'2.0',method:'call',params:{model:m,method:f,args:a,kwargs:k||{}}})}); return (await r.json()).result; }""", [model, method, args, kwargs or {}])


with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome', headless=True)
    ctx = browser.new_context(viewport=SIZE, timezone_id='Asia/Karachi')
    page = ctx.new_page()
    page.goto(BASE + '/web/login')
    page.fill('input[name=login]', 'admin'); page.fill('input[name=password]', 'admin')
    page.click('form.oe_login_form button[type=submit]'); page.wait_for_url('**/odoo**', timeout=120000)
    state = ctx.storage_state()
    ctx.close()
    ctx = browser.new_context(viewport=SIZE, storage_state=state, record_video_dir=RAW, record_video_size=SIZE,
                              accept_downloads=True, timezone_id='Asia/Karachi')
    ctx.add_init_script(CURSOR_JS)
    page = ctx.new_page()
    h = Human(page, voice=True)

    page.goto(BASE + f'/odoo/action-dev_employee_purchase_request.action_purchase_request/{S["request"]}')
    page.wait_for_selector('.o_form_view', timeout=60000)
    page.wait_for_timeout(1000)
    h.move(620, 320)
    h.sub("Hi, these are the points from your messages. First, this part request came from a job card, and it now shows the job card's analytic account.")
    h.box('div[name=job_analytic_account_id]', 'Analytic account', 'below')
    h.to(page.locator('div[name=job_analytic_account_id]').first)
    h.finish_voice()
    h.clear()
    h.sub("I'll create the request for quotation and choose the vendor.")
    h.click(page.locator('button[name=create_purchase_order]').first, after=800)
    h.click(page.locator('.modal div[name=partner_id] input').first, after=200)
    h.type('PETRO TRADE')
    page.wait_for_timeout(800)
    h.click(page.locator('.o-autocomplete--dropdown-item').first, after=400)
    h.click(page.locator('.modal footer button[name=create_purchase_order]').first, after=1500)
    h.finish_voice()
    po = rpc(page, 'purchase.order', 'search_read', [[['repair_request_id', '!=', False]]], {'fields': ['id'], 'order': 'id desc', 'limit': 1})[0]
    page.goto(BASE + f'/odoo/action-purchase.purchase_rfq/{po["id"]}')
    page.wait_for_selector('.o_form_view', timeout=60000)
    page.wait_for_timeout(800)
    h.sub("On the purchase order, the analytic account comes through, on the order and on every line. So the bill will carry it too.")
    h.box('div[name=job_analytic_account_id]', 'From the job card', 'below')
    h.to(page.locator('div[name=job_analytic_account_id]').first)
    page.wait_for_timeout(1200)
    h.box('th[data-name=analytic_distribution]', '', 'below')
    h.to(page.locator('.o_field_widget[name=order_line] td[name=analytic_distribution]').first)
    h.finish_voice()
    h.clear()

    page.goto(BASE + f'/odoo/action-dev_garage_management.action_yard_expense/{S["expense"]}')
    page.wait_for_selector('.o_form_view', timeout=60000)
    page.wait_for_timeout(800)
    h.sub("Next, Yard Expenses. When I choose the job card, its analytic account fills in on the expense, and on every line below.")
    h.click(page.locator('div[name=job_id] input').first, after=200)
    h.type(S['card_name'])
    page.wait_for_timeout(700)
    h.click(page.locator('.o-autocomplete--dropdown-item').first, after=900)
    h.box('div[name=analytic_account_id]', 'From the job card', 'below')
    h.to(page.locator('div[name=analytic_account_id]').first)
    page.wait_for_timeout(900)
    h.box('th[data-name=analytic_account_id]', '', 'below')
    h.to(page.locator('.o_field_widget[name=yard_expense_line_ids] td[name=analytic_account_id]').first)
    h.finish_voice()
    h.clear()
    h.sub("I'll take it through approval and create the bill, and the bill lines carry the same analytic account.")
    h.click(page.locator('.o_form_button_save').first, after=600)
    for n in ('action_confirm', 'action_to_approve', 'action_approve', 'action_create_vendor_bill'):
        h.click(page.locator(f'button[name={n}]').first, after=700)
    bill = rpc(page, 'yard.expense', 'read', [[S['expense']], ['bill_id']])[0]['bill_id'][0]
    h.finish_voice()
    page.goto(BASE + f'/odoo/action-account.action_move_in_invoice_type/{bill}')
    page.wait_for_selector('.o_form_view', timeout=60000)
    page.wait_for_timeout(800)
    h.sub("Here it is on the vendor bill.")
    h.to(page.locator('.o_field_widget[name=invoice_line_ids] td[name=analytic_distribution]').first)
    h.finish_voice()

    page.goto(BASE + '/odoo/action-hr_attendance.hr_attendance_management_action')
    page.wait_for_selector('.o_list_view', timeout=60000)
    page.wait_for_timeout(800)
    h.sub("Last, the Management export. I'll filter for the Head Office device, the same way you do.")
    a = page.locator('.o_searchview_facet:has-text("To Approve") .o_facet_remove')
    if a.count():
        h.click(a.first, after=700)
    h.click(page.locator('.o_searchview_input').first, after=200)
    h.type('Head Office')
    page.wait_for_timeout(500)
    h.click(page.locator('.o_searchview_autocomplete .o-dropdown-item, .o_searchview_autocomplete li').filter(has_text='Check In Device').first, after=800)
    h.finish_voice()
    h.sub("The list is sorted by employee, with the code, date and time in their own columns.")
    h.to(page.locator('.o_data_row td[name=dotbd_employee_code]').nth(4))
    page.wait_for_timeout(700)
    h.to(page.locator('.o_data_row td[name=check_in_time]').nth(4))
    h.finish_voice()
    h.sub("Now I select everything and export with your saved template. You don't need to change anything, the template is already updated.")
    page.locator('thead .o_list_record_selector input').first.check(force=True)
    page.wait_for_timeout(500)
    h.click(page.locator('.o_selection_box button, .o_list_selection_box button, .o_list_select_domain, a').filter(has_text='Select all').first, after=500)
    h.click(page.locator('.o_cp_action_menus button').first, after=400)
    h.click(page.locator('.o-dropdown--menu .dropdown-item:has-text("Export")').first, after=900)
    page.locator('.modal .o_exported_lists_select').select_option(label='Attdance Reports')
    page.wait_for_timeout(800)
    h.to(page.locator('.modal .o_fields_list').first)
    h.finish_voice()
    with page.expect_download(timeout=120000) as d:
        h.click(page.locator('.modal footer button:has-text("Export")').first, after=400)
    path = os.path.join(HERE, 'export.xlsx')
    d.value.save_as(path)
    render(page, path, os.path.join(HERE, 'preview.png'), 'Management > Export > Attdance Reports', max_rows=32)
    page.evaluate(CURSOR_JS)
    h.sub("Here's the file. There's one row per attendance and no blank rows, and each person's records stay together.")
    b = column_box(page, 1, 2, 30)
    h.move(b['x'] + 60, b['y'] + 180)
    page.wait_for_timeout(1200)
    h.finish_voice()
    h.sub("Check-in and check-out have separate date and time columns, then the late minutes from your late policy.")
    b = column_box(page, 1, 4, 30)
    h.move(b['x'] + 40, b['y'] + 220)
    page.wait_for_timeout(900)
    b = column_box(page, 1, 7, 30)
    h.move(b['x'] + 40, b['y'] + 260)
    h.finish_voice()
    page.evaluate("window.scrollTo({left: document.body.scrollWidth, behavior: 'smooth'})")
    h.sub("And the check-in and check-out device sit side by side on the same row. Please check it on your side and let me know.")
    h.move(1150, 320)
    h.finish_voice()
    h.sub('')
    page.wait_for_timeout(400)
    events = list(h.events)
    ctx.close()
    browser.close()

TRIM, KEEP_GAP = 2.0, 0.45
raw = os.path.join(RAW, sorted(f for f in os.listdir(RAW) if f.endswith('.webm'))[0])
speech = sorted((at - TRIM, at - TRIM + narrate.duration(path), path) for at, path in events)
total = narrate.duration(raw) - TRIM
segments, cursor, mapped, out_t = [], 0.0, [], 0.0
for start, end, path in speech:
    if start > cursor:
        gap = start - cursor
        speed = max(gap / KEEP_GAP, 1.0) if cursor else max(gap / 0.3, 1.0)
        segments.append((cursor, start, speed))
        out_t += gap / speed
    mapped.append((out_t, path))
    segments.append((start, end, 1.0))
    out_t += end - start
    cursor = end
if total > cursor:
    segments.append((cursor, min(total, cursor + 0.5), 1.0))
parts, labels = [], ''
for i, (a, b, speed) in enumerate(segments):
    parts.append(f'[0:v]trim=start={a + TRIM:.3f}:end={b + TRIM:.3f},setpts=(PTS-STARTPTS)/{speed:.4f}[v{i}]')
    labels += f'[v{i}]'
parts.append(f'{labels}concat=n={len(segments)}:v=1:a=0,fps=30[out]')
silent = os.path.join(RAW, 'silent.mp4')
subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', raw, '-filter_complex', ';'.join(parts), '-map', '[out]',
                '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '21', '-movflags', '+faststart', silent], check=True)
os.makedirs(OUT_DIR, exist_ok=True)
narrate.mix(silent, mapped, OUT, trim=0)
print('saved', OUT, 'speech %.0fs of %.0fs' % (sum(e - s for s, e, _ in speech), narrate.duration(OUT)))
