"""Purchase without a job card: screenshots and a short walkthrough."""
import json, os, shutil, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/client_crescent_syndicate/req_2026_10_30/rec')
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec')
os.environ.setdefault('GP_BASE', 'http://127.0.0.1:8069')
from rec import *  # noqa: F401,F403
from annotate import annotate
import narrate_cs  # noqa: F401
import narrate
S = json.load(open(os.path.join(HERE, 'seed2.json')))
RAW = os.path.join(HERE, 'raw2')
OUT_DIR = os.path.expanduser('~/Downloads/Crescent_Purchase_Job_Card_Optional_31_October')
SHOTS = os.path.join(OUT_DIR, 'screenshots')
OUT = os.path.join(OUT_DIR, 'Crescent_Purchase_Job_Card_Optional_31_October.mp4')
shutil.rmtree(RAW, ignore_errors=True); os.makedirs(SHOTS, exist_ok=True)
def bx(p, s):
    l = p.locator(s).first
    return l.bounding_box() if l.count() else None
def still(p, n, t, m):
    f = os.path.join(SHOTS, n); p.screenshot(path=f); annotate(f, t, m); print('saved', n, flush=True)
LOADS = []
def load(p, h, path, sel):
    """Page loads are the only part of the recording that gets shortened."""
    h.finish_voice()
    t0 = time.time() - h.t0
    p.goto(BASE + path); p.wait_for_selector(sel, timeout=60000); p.wait_for_timeout(700)
    LOADS.append((t0, time.time() - h.t0))
def add_line(p, h, field, link):
    h.click(p.locator(f'.o_field_widget[name={field}] a:has-text("{link}")').first, after=500)
    h.type('Emery'); p.wait_for_timeout(800)
    h.click(p.locator('.o-autocomplete--dropdown-item').first, after=600)
def pick(p, h, field, text):
    h.click(p.locator(f'.o_form_view div[name={field}] input').first, after=200)
    h.type(text); p.wait_for_timeout(800)
    h.click(p.locator('.o-autocomplete--dropdown-item').filter(has_text=text).first, after=500)
with sync_playwright() as pw:
    b = pw.chromium.launch(channel='chrome', headless=True)
    c = b.new_context(viewport=SIZE, timezone_id='Asia/Karachi'); page = c.new_page()
    page.goto(BASE + '/web/login'); page.fill('input[name=login]', 'admin'); page.fill('input[name=password]', 'admin')
    page.click('form.oe_login_form button[type=submit]'); page.wait_for_url('**/odoo**', timeout=120000)
    state = c.storage_state(); c.close()
    ctx = b.new_context(viewport=SIZE, storage_state=state, record_video_dir=RAW, record_video_size=SIZE, timezone_id='Asia/Karachi')
    ctx.add_init_script(CURSOR_JS); page = ctx.new_page(); h = Human(page, voice=True)
    load(page, h, '/odoo/action-purchase.purchase_rfq/new', '.o_form_view div[name=repair_request_id]')
    h.move(600, 300)
    h.sub("Okay, the job card is optional in Purchase now. Here's a new purchase order. First I'll choose the vendor.")
    pick(page, h, 'partner_id', 'PETRO TRADE')
    h.finish_voice()
    h.sub("Then I'll add a product.")
    add_line(page, h, 'order_line', 'Add a product')
    h.finish_voice()
    h.sub("I'm leaving the job card empty, and saving the order.")
    h.to(page.locator('div[name=repair_request_id]').first)
    page.wait_for_timeout(900)
    h.click(page.locator('.o_form_button_save').first, after=900)
    h.finish_voice()
    page.mouse.move(720, 12); page.wait_for_timeout(300)
    still(page, '01_PO_without_job_card.png', 'Purchase Order with no job card: nothing is required', [(bx(page, 'div[name=repair_request_id]'), 'Job Card: optional')])
    h.sub("It confirms without asking for anything.")
    h.click(page.locator('button[name=button_confirm]').first, after=1200)
    h.finish_voice()
    load(page, h, '/odoo/action-purchase.purchase_rfq/new', '.o_form_view div[name=repair_request_id]')
    h.sub("Now an order that is for a job. Again, I'll choose the vendor and add a product.")
    pick(page, h, 'partner_id', 'PETRO TRADE')
    add_line(page, h, 'order_line', 'Add a product')
    h.finish_voice()
    h.sub("This time I'll select the job card, here in this field.")
    pick(page, h, 'repair_request_id', S['card'])
    h.finish_voice()
    h.sub("Its analytic account appears right here on the order.")
    h.box('div[name=job_analytic_account_id]', 'From the job card', 'below')
    h.to(page.locator('div[name=job_analytic_account_id]').first)
    h.finish_voice()
    h.clear()
    h.sub("I'll save it, and you can see the same analytic account on the product line.")
    h.click(page.locator('.o_form_button_save').first, after=900)
    h.box('th[data-name=analytic_distribution]', 'On the line', 'below')
    h.to(page.locator('.o_field_widget[name=order_line] td[name=analytic_distribution]').first)
    h.finish_voice()
    h.clear()
    page.mouse.move(720, 12); page.wait_for_timeout(300)
    still(page, '02_PO_with_job_card.png', 'Choose a job card when the order is for a job: its analytic account comes onto the lines', [
        (bx(page, 'div[name=repair_request_id]'), 'Job Card'), (bx(page, 'th[data-name=analytic_distribution]'), 'Analytic')])
    load(page, h, '/odoo/action-dev_garage_management.view_dev_part_issue_action/new', '.o_form_view div[name=job_card_id]')
    if page.locator('.o_datetime_picker').count():
        page.locator('.o_form_sheet').first.click()
    h.sub("Part Issue works the same way. Vehicle and Job are both optional, so I'm leaving them empty.")
    h.to(page.locator('div[name=new_vehicle_id]').first)
    page.wait_for_timeout(900)
    h.to(page.locator('div[name=job_card_id]').first)
    h.finish_voice()
    h.sub("I'll set the date, add a part, and save.")
    i = page.locator('.o_form_view div[name=date] input').first; h.click(i, after=200); i.fill('10/31/2026'); i.press('Enter'); page.wait_for_timeout(300)
    page.mouse.click(700, 150)
    add_line(page, h, 'part_issue_ids', 'Add a line')
    h.click(page.locator('.o_form_button_save').first, after=900)
    h.finish_voice()
    h.sub("It saves, and the part stays on the line.")
    h.to(page.locator('.o_field_widget[name=part_issue_ids] .o_data_row').first)
    h.finish_voice()
    page.mouse.move(720, 12); page.wait_for_timeout(300)
    still(page, '03_Part_issue_without_job.png', 'Part Issue with no Job and no Vehicle: it saves, and the part stays on the line', [
        (bx(page, 'div[name=new_vehicle_id]'), ''), (bx(page, 'div[name=job_card_id]'), 'Optional')])
    h.sub("Yard Expenses and job cards still need the analytic account. Let me know if this works for you.")
    h.move(700, 420); h.finish_voice(); h.sub(''); page.wait_for_timeout(300)
    events = list(h.events); ctx.close(); b.close()
TRIM = 2.0
raw = os.path.join(RAW, sorted(f for f in os.listdir(RAW) if f.endswith('.webm'))[0])
total = narrate.duration(raw) - TRIM
seg, cur = [], 0.0
for a_, e_ in LOADS:
    a_, e_ = max(a_ - TRIM, cur), e_ - TRIM
    if e_ <= a_:
        continue
    if a_ > cur:
        seg.append((cur, a_, 1.0))
    seg.append((a_, e_, max((e_ - a_) / 0.3, 1.0)))
    cur = e_
seg.append((cur, total, 1.0))
def to_out(t):
    out = 0.0
    for a_, e_, sp in seg:
        if t >= e_:
            out += (e_ - a_) / sp
        elif t > a_:
            out += (t - a_) / sp
    return out
mapped = [(to_out(at - TRIM), pa) for at, pa in events]
speech = [(at, at + narrate.duration(pa), pa) for at, pa in events]
pr, lab = [], ''
for i, (a, e, sp) in enumerate(seg):
    pr.append(f'[0:v]trim=start={a + TRIM:.3f}:end={e + TRIM:.3f},setpts=(PTS-STARTPTS)/{sp:.4f}[v{i}]'); lab += f'[v{i}]'
pr.append(f'{lab}concat=n={len(seg)}:v=1:a=0,fps=30[out]')
silent = os.path.join(RAW, 'silent.mp4')
subprocess.run(['ffmpeg','-v','error','-y','-i',raw,'-filter_complex',';'.join(pr),'-map','[out]','-c:v','libx264','-pix_fmt','yuv420p','-crf','21','-movflags','+faststart',silent],check=True)
narrate.mix(silent, mapped, OUT, trim=0)
print('saved', OUT, 'speech %.0fs of %.0fs' % (sum(e - s for s, e, _ in speech), narrate.duration(OUT)))
