"""Walkthrough of the 30 October changes, recorded like a person showing them on a call:
the voice runs continuously, things happen while it talks, and waits for loading are shortened afterwards."""
import base64, os, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REC = '/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec'
sys.path.insert(0, HERE)
sys.path.insert(0, REC)
os.environ.setdefault('GP_BASE', 'http://127.0.0.1:8069')
from rec import *  # noqa: F401,F403
from xlsx_preview import render, column_box
import narrate_cs  # noqa: F401  (voice)
import narrate

RAW = os.path.join(HERE, 'raw_30oct')
OUT_DIR = os.path.expanduser('~/Downloads/Crescent_Attendance_Enhancements_30_October')
OUT = os.path.join(OUT_DIR, 'Crescent_Attendance_Enhancements_30_October.mp4')
FILES = os.path.join(HERE, 'video_files')
SUITE = 'dotbd_hr_zk_attendance_suite'
TRAINING = 'dev_employee_training.action_dev_employee_training'
shutil.rmtree(RAW, ignore_errors=True)
os.makedirs(FILES, exist_ok=True)


def blur(page):
    """Close the date picker that opens when a date field takes the focus."""
    page.wait_for_timeout(700)
    if page.locator('.o_datetime_picker').count():
        page.locator('.modal .modal-title, .modal header').first.click()
        page.wait_for_timeout(300)


def dashboard(page):
    page.goto(BASE + f'/odoo/action-{SUITE}.action_attendance_main_dashboard')
    page.wait_for_selector('select', timeout=60000)
    page.wait_for_timeout(2500)


def wizard(page, action):
    page.goto(BASE + f'/odoo/action-{action}')
    page.wait_for_selector('.modal .o_form_view', timeout=30000)
    page.wait_for_timeout(800)
    blur(page)


def pick(page, h, scope, field, text):
    inp = page.locator(f'{scope} div[name={field}] input').first
    h.click(inp, after=250)
    h.type(text)
    page.wait_for_timeout(800)
    h.click(page.locator('.o-autocomplete--dropdown-item').filter(has_text=text).first, after=500)


def choose(page, h, field, label):
    h.click(page.locator(f'.modal div[name={field}] input').first, after=450)
    h.click(page.locator('.o_select_menu_item').filter(has_text=label).first, after=500)


def download(page, h, locator):
    with page.expect_download(timeout=180000) as dl:
        h.click(locator, after=600)
    d = dl.value
    path = os.path.join(FILES, d.suggested_filename)
    d.save_as(path)
    return path


def show_sheet(page, h, xlsx, title, boxes, say, rows=22, widths=None):
    """Open the downloaded file as a sheet in the same tab, and talk over it."""
    h.finish_voice()
    render(page, xlsx, os.path.join(FILES, 'preview.png'), title, max_rows=rows, widths=widths)
    page.evaluate(CURSOR_JS)
    h.sub(say)
    for (r, c, last, note) in boxes:
        b = column_box(page, r, c, last)
        if b:
            page.evaluate("""([b, note]) => {
                const d = document.createElement('div'); d.className = 'pv-box';
                d.style.cssText = `position:fixed;left:${b.x-4}px;top:${b.y-4}px;width:${b.width+8}px;height:${b.height+8}px;border:3px solid #e53935;border-radius:4px;pointer-events:none`;
                document.body.appendChild(d);
                if (note) { const n = document.createElement('div'); n.className = 'pv-box'; n.textContent = note;
                  n.style.cssText = 'position:fixed;background:#fff;color:#c62828;border:2px solid #e53935;font:600 17px Roboto,Arial;padding:4px 9px;border-radius:5px';
                  document.body.appendChild(n);
                  n.style.left = Math.min(b.x, window.innerWidth - n.offsetWidth - 8) + 'px';
                  n.style.top = (b.y + b.height + 10) + 'px'; } }""", [b, note])
            h.move(b['x'] + b['width'] / 2, b['y'] + min(b['height'] / 2, 140))
            page.wait_for_timeout(500)
    h.finish_voice()


def show_pdf(page, h, pdf, say):
    h.finish_voice()
    png = pdf[:-4]
    subprocess.run(['pdftoppm', '-png', '-r', '90', '-f', '1', '-l', '1', '-singlefile', pdf, png], check=True)
    data = base64.b64encode(open(png + '.png', 'rb').read()).decode()
    page.set_content('<html><body style="margin:0;background:#525659;text-align:center">'
                     '<img style="margin-top:10px;max-width:96%%;box-shadow:0 2px 12px #000" '
                     'src="data:image/png;base64,%s"></body></html>' % data)
    page.wait_for_timeout(300)
    page.evaluate(CURSOR_JS)
    h.sub(say)
    h.move(720, 240)
    page.wait_for_timeout(900)
    h.move(760, 420)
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

    # ── Dashboard -> Attendance Sheet ─────────────────────────────────────────
    dashboard(page)
    h.move(620, 300)
    h.sub("Hi, let me walk you through the changes. This is the attendance dashboard, and I'll pick the Head Office device from this list.")
    h.to(page.locator('select').first)
    page.wait_for_timeout(1500)
    page.locator('select').first.select_option(index=1)
    page.wait_for_timeout(1500)
    h.move(1340, 548)
    h.sub("Now when I click Download Excel, the report window opens with the same device and month already filled in.")
    h.click(page.locator('button:has-text("Download Excel")').first, after=900)
    blur(page)
    h.box('.modal div[name=device_ids]', 'From the dashboard', 'below')
    h.to(page.locator('.modal div[name=device_ids]').first)
    h.finish_voice()
    h.clear()
    h.sub("So I'll just generate it.")
    sheet = download(page, h, page.locator('.modal footer button:has-text("Generate Report")').first)
    show_sheet(page, h, sheet, 'Combined sheet - Head Office device', [(3, 2, 21, 'Employee Code')],
               "Here's the file. Only the 17 employees who punched on this device are listed, not all 375, and the employee code has its own column.",
               widths={1: 60, 2: 100, 3: 170, 4: 150, 5: 150})
    page.evaluate("document.querySelectorAll('.pv-box').forEach(e => e.remove()); window.scrollTo({left: document.body.scrollWidth, behavior: 'smooth'})")
    h.sub("And over on the right, the totals show real numbers for present, absent, late and worked hours.")
    h.move(1100, 330)
    page.wait_for_timeout(800)
    h.move(860, 420)
    h.finish_voice()

    # ── Generate Report ───────────────────────────────────────────────────────
    wizard(page, f'{SUITE}.attendance_report_wizard_action')
    h.sub("Next is the Generate Report window. I'll choose the Head Office device and generate the summary for October.")
    pick(page, h, '.modal', 'device_ids', 'Head Office')
    h.click(page.locator('.modal footer button:has-text("Generate Report")').first, after=1200)
    blur(page)
    h.box('.modal footer button:has-text("Regenerate")', 'The window stays open', 'below')
    h.sub("Notice the window stays open, so you can change a filter and press Regenerate without starting again.")
    h.to(page.locator('.modal footer button:has-text("Regenerate")').first)
    h.finish_voice()
    h.clear()
    summary = download(page, h, page.locator('.modal button[name=action_download_report]').first)
    show_sheet(page, h, summary, 'Summary - Head Office device',
               [(4, 1, 21, ''), (4, 2, 21, 'Code'), (4, 3, 21, 'Name')],
               "Device ID, employee code and name are in separate columns now, and it's sorted by name.",
               widths={1: 70, 2: 95, 3: 170, 4: 150, 5: 150})

    wizard(page, f'{SUITE}.attendance_report_wizard_action')
    h.sub("There's also a new report type called the Punch Report, so let me select that.")
    pick(page, h, '.modal', 'device_ids', 'Head Office')
    choose(page, h, 'report_type', 'Punch Report')
    h.click(page.locator('.modal footer button:has-text("Generate Report")').first, after=1200)
    blur(page)
    punches = download(page, h, page.locator('.modal button[name=action_download_report]').first)
    show_sheet(page, h, punches, 'Punch report - Head Office device',
               [(4, 2, 24, 'Code'), (4, 3, 24, 'Name'), (4, 5, 24, 'Date'), (4, 6, 24, 'Time'), (4, 8, 24, 'Device')],
               "You get one row for every punch, with the code, name, date, time and device each in their own column.",
               rows=24)

    wizard(page, f'{SUITE}.attendance_report_wizard_action')
    h.sub("Now let me try the Yard device, which has no punches in October.")
    pick(page, h, '.modal', 'device_ids', 'Yard')
    h.click(page.locator('.modal footer button:has-text("Generate Report")').first, after=1000)
    h.sub("Instead of listing everyone, it clearly tells you that no records were found.")
    h.box('.modal-body:has-text("No attendance records")', '', 'below', last=True)
    h.finish_voice()
    h.clear()

    # ── Management ────────────────────────────────────────────────────────────
    page.goto(BASE + '/odoo/action-hr_attendance.hr_attendance_management_action')
    page.wait_for_selector('.o_list_view', timeout=60000)
    page.wait_for_timeout(800)
    h.sub("Now over to Attendances, Management. I'll search for the Head Office device.")
    approve = page.locator('.o_searchview_facet:has-text("To Approve") .o_facet_remove')
    if approve.count():
        h.click(approve.first, after=800)
    h.click(page.locator('.o_searchview_input').first, after=200)
    h.type('Head Office')
    page.wait_for_timeout(600)
    h.click(page.locator('.o_searchview_autocomplete .o-dropdown-item, .o_searchview_autocomplete li').filter(has_text='Check In Device').first, after=800)
    h.sub("The records are sorted by employee now, so all of one person's days stay together.")
    h.box('th[data-name=employee_id]', 'Sorted by employee', 'below')
    h.to(page.locator('.o_data_row td[name=employee_id]').nth(3))
    page.wait_for_timeout(700)
    h.to(page.locator('.o_data_row td[name=employee_id]').nth(9))
    h.finish_voice()
    h.clear()
    h.sub("Here you've got the late minutes from your late policy, and the check-in and check-out device on the same row.")
    h.box('th[data-name=tolerance_late_time]', 'Late (min)', 'below')
    h.to(page.locator('th[data-name=tolerance_late_time]').first)
    page.wait_for_timeout(1200)
    h.box('th[data-name=check_in_device_id]', '', 'below')
    h.box('th[data-name=check_out_device_id]', 'Devices', 'below')
    h.to(page.locator('th[data-name=check_in_device_id]').first)
    h.finish_voice()
    h.clear()
    h.sub("And from this menu you can turn on separate date and time columns for check-in and check-out. They come through in the export too.")
    h.click(page.locator('.o_optional_columns_dropdown_toggle, .o_list_view .o-dropdown.o_optional_columns_dropdown button').first, after=800)
    h.to(page.locator('.o-dropdown--menu .dropdown-item:has-text("Check In Date"), .o-dropdown--menu label:has-text("Check In Date")').first)
    h.finish_voice()
    page.keyboard.press('Escape')

    # ── Org chart ─────────────────────────────────────────────────────────────
    wizard(page, f'{SUITE}.action_org_chart_wizard')
    h.sub("Now the organization chart. You can print it by department or by work location, so I'll choose work location and pick Head Office.")
    h.click(page.locator('.modal div[name=chart_by] input[data-value=work_location]').first, after=600)
    pick(page, h, '.modal', 'work_location_ids', 'Head Office')
    pdf = download(page, h, page.locator('.modal footer button[name=action_print]').first)
    show_pdf(page, h, pdf, "Everyone based there appears with their reporting line, and each box shows the department and location.")
    wizard(page, f'{SUITE}.action_org_chart_wizard')
    h.sub("Let me do the same by department, and I'll pick Accounts and Finance.")
    h.click(page.locator('.modal div[name=chart_by] input[data-value=department]').first, after=600)
    pick(page, h, '.modal', 'department_ids', 'Accounts and Finance')
    pdf = download(page, h, page.locator('.modal footer button[name=action_print]').first)
    show_pdf(page, h, pdf, "You get one chart per department, with its manager named at the top. If someone's manager sits in another department, the box says who they report to.")

    # ── Employee training ─────────────────────────────────────────────────────
    page.goto(BASE + f'/odoo/action-{TRAINING}/new')
    page.wait_for_selector('.o_form_view div[name=employee_ids]', timeout=30000)
    page.wait_for_timeout(800)
    h.sub("Last one, employee training. On a new training you can now select several employees at once.")
    h.click(page.locator('.o_form_view div[name=name] input').first, after=200)
    h.type('Decision Making Workshop')
    for name in ('Abdul Ghani', 'Arsalan Saeed', 'Bakht Imran'):
        pick(page, h, '.o_form_view', 'employee_ids', name)
    pick(page, h, '.o_form_view', 'program_id', 'Soft Skills')
    pick(page, h, '.o_form_view', 'course_id', 'Decision')
    h.finish_voice()
    h.sub("When I save, each person gets their own training record.")
    h.click(page.locator('.o_form_button_save').first, after=1200)
    h.box('button[name=action_view_session]', 'Participants', 'below')
    h.to(page.locator('button[name=action_view_session]').first)
    h.finish_voice()
    h.clear()
    h.sub("Here are all three, and each person's status is tracked separately.")
    h.click(page.locator('button[name=action_view_session]').first, after=1200)
    h.to(page.locator('.o_data_row td[name=state]').nth(1))
    h.finish_voice()
    h.sub("So I can start one person's training without touching the others.")
    h.click(page.locator('.o_data_row td[name=employee_id]').nth(1), after=1000)
    h.click(page.locator('button[name=start_training]').first, after=900)
    h.click(page.locator('.o_breadcrumb a, .breadcrumb-item a').last, after=1000)
    h.to(page.locator('.o_data_row td[name=state]').nth(1))
    h.finish_voice()
    h.sub("And assigning the same training to someone twice is blocked. That's everything for this round. Let me know if you'd like anything adjusted.")
    h.finish_voice()
    h.sub('')
    page.wait_for_timeout(400)
    events = list(h.events)
    ctx.close()
    browser.close()

# ── Edit: keep the speech, shorten the quiet stretches (page loads, downloads) ────
TRIM, KEEP_GAP = 2.0, 0.45
raw = os.path.join(RAW, sorted(f for f in os.listdir(RAW) if f.endswith('.webm'))[0])
speech = sorted((at - TRIM, at - TRIM + narrate.duration(path), path) for at, path in events)
total = narrate.duration(raw) - TRIM
segments, cursor = [], 0.0          # (start, end, speed)
mapped, out_t = [], 0.0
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
speech_total = sum(e - s for s, e, _ in speech)
print('saved', OUT, 'speech %.0fs of %.0fs' % (speech_total, narrate.duration(OUT)))
