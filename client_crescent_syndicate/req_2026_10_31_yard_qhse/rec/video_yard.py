"""Walkthrough of the Yard and QHSE fixes, recorded like a person showing them on a call."""
import base64, json, os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/client_crescent_syndicate/req_2026_10_30/rec')
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec')
os.environ.setdefault('GP_BASE', 'http://127.0.0.1:8069')
from rec import *  # noqa: F401,F403
import narrate_cs  # noqa: F401  (voice)
import narrate

S = json.load(open(os.path.join(HERE, 'seed.json')))
RAW = os.path.join(HERE, 'raw')
OUT_DIR = os.path.expanduser('~/Downloads/Crescent_Yard_QHSE_Fixes_31_October')
OUT = os.path.join(OUT_DIR, 'Crescent_Yard_QHSE_Fixes_31_October.mp4')
FILES = os.path.join(HERE, 'video_files')
GM = 'dev_garage_management'
shutil.rmtree(RAW, ignore_errors=True)
os.makedirs(FILES, exist_ok=True)


def go(page, path, wait='.o_form_view'):
    page.goto(BASE + path)
    page.wait_for_selector(wait, timeout=60000)
    page.wait_for_timeout(1000)


def tab(page, h, name):
    h.click(page.locator(f'.o_notebook a.nav-link:text-is("{name}")').first, after=500)


def btn(page, h, name, after=1200):
    h.click(page.locator(f'button[name={name}]').first, after=after)


def rpc(page, model, method, args):
    return page.evaluate("""async ([m, f, a]) => { const r = await fetch('/web/dataset/call_kw/' + m + '/' + f, {method:'POST',headers:{'Content-Type':'application/json'},
      body: JSON.stringify({jsonrpc:'2.0',method:'call',params:{model:m,method:f,args:a,kwargs:{}}})}); return (await r.json()).result; }""", [model, method, args])


def show_pdf(page, h, locator, say):
    h.finish_voice()
    with page.expect_download(timeout=180000) as dl:
        h.click(locator, after=500)
    pdf = os.path.join(FILES, 'report.pdf')
    dl.value.save_as(pdf)
    subprocess.run(['pdftoppm', '-png', '-r', '90', '-f', '1', '-l', '1', '-singlefile', pdf, pdf[:-4]], check=True)
    data = base64.b64encode(open(pdf[:-4] + '.png', 'rb').read()).decode()
    page.set_content('<html><body style="margin:0;background:#525659;text-align:center"><img style="margin-top:10px;height:880px;box-shadow:0 2px 12px #000" '
                     'src="data:image/png;base64,%s"></body></html>' % data)
    page.wait_for_timeout(300)
    page.evaluate(CURSOR_JS)
    h.sub(say)
    h.move(720, 300)
    page.wait_for_timeout(1000)
    h.move(760, 460)
    h.finish_voice()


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

    # ── Meeting ───────────────────────────────────────────────────────────────
    go(page, f'/odoo/action-{GM}.action_yard_meeting_calendar/{S["yard_meeting"]}')
    h.move(700, 420)
    h.sub("Hi, here are the Yard and QHSE fixes. I'll start with a Yard meeting. These three staff members were selected as attendees.")
    h.to(page.locator('div[name=employee_ids]').first)
    h.finish_voice()
    h.sub("When I open the meeting email, all of them are on it now, along with the organizer.")
    h.click(page.locator('button:has-text("EMAIL")').first, after=1500)
    h.box('.modal .o_field_many2many_tags_email, .modal div[name=partner_ids]', 'All attendees', 'below')
    h.finish_voice()
    h.clear()
    page.locator('.modal button:has-text("Discard")').first.click()
    page.wait_for_timeout(600)
    h.sub("Create Request used to stop with an error about contacts needing a name. Now it just opens the job card.")
    btn(page, h, 'action_create_job_card', after=1500)
    h.to(page.locator('div[name=desc]').first)
    h.finish_voice()
    go(page, f'/odoo/action-dev_garage_workshop.action_qhsc_meeting_calendar/{S["qhse_meeting"]}')
    h.sub("QHSE meetings use the same screen, so they get both fixes too.")
    h.to(page.locator('div[name=employee_ids]').first)
    h.finish_voice()

    # ── Expense ───────────────────────────────────────────────────────────────
    go(page, f'/odoo/action-{GM}.action_yard_expense/{S["expense"]}')
    h.sub("Next, Yard Expenses. The Account and Expense Type fields are gone, as you asked.")
    h.to(page.locator('div[name=vendor_id]').first)
    page.wait_for_timeout(800)
    h.to(page.locator('div[name=date]').first)
    h.finish_voice()
    h.sub("I'll take this one through approval and create the vendor bill.")
    for n in ('action_confirm', 'action_to_approve', 'action_approve', 'action_create_vendor_bill'):
        btn(page, h, n, after=800)
    h.finish_voice()
    rec = rpc(page, 'yard.expense', 'read', [[S['expense']], ['bill_id']])[0]
    go(page, f'/odoo/action-account.action_move_in_invoice_type/{rec["bill_id"][0]}')
    h.sub("On the bill, the Bill Reference now shows the expense number, and the lines carry the quantity and price from the expense.")
    h.box('div[name=ref]', 'Expense number', 'below')
    h.to(page.locator('div[name=ref]').first)
    page.wait_for_timeout(1500)
    h.to(page.locator('.o_field_widget[name=invoice_line_ids] .o_data_row').first)
    h.finish_voice()
    h.clear()
    h.sub("And when I confirm it, the journal items have real amounts, and it stays not paid until someone actually pays it.")
    btn(page, h, 'action_post', after=800)
    tab(page, h, 'Journal Items')
    h.to(page.locator('.o_field_widget[name=line_ids] .o_data_row').first)
    h.finish_voice()

    # ── Job card ──────────────────────────────────────────────────────────────
    go(page, f'/odoo/action-{GM}.action_machine_repair_request_1/{S["card"]}')
    h.sub("Now the job card. This one has no project and no close date, and there's a new Analytic Account field.")
    h.box('div[name=analytic_account_id]', 'Analytic Account', 'right')
    h.to(page.locator('div[name=project_id]').first)
    page.wait_for_timeout(800)
    h.to(page.locator('div[name=analytic_account_id]').first)
    h.finish_voice()
    h.clear()
    h.sub("It still goes through Assign, Confirm and Process without asking for either of them.")
    for n in ('action_assign_request', 'action_confirm_request', 'action_process_request'):
        btn(page, h, n, after=800)
    h.finish_voice()
    h.sub("In Consume Parts, the prices are hidden.")
    tab(page, h, 'Consume Parts')
    h.to(page.locator('.o_field_widget[name=product_lines] .o_data_row').first)
    h.finish_voice()
    h.sub("And in Service Charge, searching for a service product works now.")
    tab(page, h, 'Service Charge')
    h.click(page.locator('.o_field_widget[name=service_product_lines] a:has-text("Add a line")').first, after=500)
    h.type('Service')
    page.wait_for_timeout(900)
    h.click(page.locator('.o-autocomplete--dropdown-item').first, after=500)
    page.locator('.o_field_widget[name=service_product_lines] td[name=price] input').first.fill('5000')
    h.click(page.locator('.o_form_button_save').first, after=900)
    h.finish_voice()
    h.sub("When the card is Done, its part and service costs post to the analytic account. Here they are.")
    for n in ('action_create_diagnostic', 'action_create_workorder', 'action_done_request'):
        btn(page, h, n, after=900)
    page.wait_for_selector('button[name=action_view_analytic_lines]')
    btn(page, h, 'action_view_analytic_lines', after=900)
    h.to(page.locator('.o_list_table .o_data_row').first)
    h.finish_voice()
    h.sub("Bills from Yard Expenses linked to a card post to the same account. Back on the card, an administrator can now reset a Done job card to make changes.")
    go(page, f'/odoo/action-{GM}.action_machine_repair_request_1/{S["card"]}')
    h.box('button[name=action_reset_done_request]', 'Reset Job Card', 'below')
    h.to(page.locator('button[name=action_reset_done_request]').first)
    h.finish_voice()
    h.clear()

    # ── Report ────────────────────────────────────────────────────────────────
    go(page, f'/odoo/action-{GM}.action_consumed_parts_report_wizard', '.modal div[name=group_by]')
    if page.locator('.o_datetime_picker').count():
        page.locator('.modal .modal-title, .modal header').first.click()
    h.sub("Last, the new Consumed Parts report under Reporting. You can run it by job card or by vehicle, as a PDF or in Excel. I'll choose vehicle.")
    h.click(page.locator('.modal div[name=group_by] input[data-value=vehicle]').first, after=500)
    show_pdf(page, h, page.locator('.modal footer button[name=action_print_pdf]').first,
             "You get each vehicle with its job card history, and the parts consumed on each card.")
    h.sub("That's everything in this round. Let me know if you'd like anything adjusted.")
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
