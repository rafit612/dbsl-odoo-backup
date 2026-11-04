import os, sys
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec')
from playwright.sync_api import sync_playwright
from annotate import annotate
BASE = 'http://127.0.0.1:8069'
OUT = os.path.expanduser('~/Downloads/Crescent_Attendance_Enhancements_30_October/screenshots')
A = 'dev_employee_training.action_dev_employee_training'
def box(page, s):
    l = page.locator(s).first
    return l.bounding_box() if l.count() else None
def shot(page, name, title, marks):
    p = os.path.join(OUT, name); page.mouse.move(720, 12); page.wait_for_timeout(400)
    page.screenshot(path=p); annotate(p, title, marks); print('saved', name)
def pick(page, field, text):
    i = page.locator(f'.o_form_view div[name={field}] input').first
    i.click(); i.fill(text); page.wait_for_timeout(900)
    page.locator('.o-autocomplete--dropdown-item').filter(has_text=text).first.click(); page.wait_for_timeout(500)
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True)
    page = b.new_context(viewport={'width': 1440, 'height': 900}, timezone_id='Asia/Karachi').new_page()
    page.goto(BASE + '/web/login'); page.fill('input[name=login]', 'admin'); page.fill('input[name=password]', 'admin')
    page.click('form.oe_login_form button[type=submit]'); page.wait_for_url('**/odoo**', timeout=120000)
    page.goto(BASE + f'/odoo/action-{A}/new'); page.wait_for_selector('.o_form_view div[name=employee_ids]'); page.wait_for_timeout(800)
    page.locator('.o_form_view div[name=name] input').first.fill('Decision Making Workshop')
    for n in ('Abdul Ghani', 'Arsalan Saeed', 'Bakht Imran'): pick(page, 'employee_ids', n)
    pick(page, 'program_id', 'Soft Skills'); pick(page, 'course_id', 'Decision')
    shot(page, '13_Training_multiple_employees.png', 'Employee Training: select several employees on a new training', [(box(page, '.o_form_view div[name=employee_ids]'), 'Several employees')])
    page.locator('.o_form_button_save').first.click(); page.wait_for_timeout(1500)
    page.locator('button[name=action_view_session]').first.click(); page.wait_for_selector('.o_data_row'); page.wait_for_timeout(1000)
    shot(page, '14_Training_one_record_per_employee.png', 'One training record per employee; each status tracked separately', [(box(page, 'th[data-name=state]'), 'Status per employee')])
    page.goto(BASE + f'/odoo/action-{A}/new'); page.wait_for_selector('.o_form_view div[name=employee_ids]'); page.wait_for_timeout(800)
    page.locator('.o_form_view div[name=name] input').first.fill('Decision Making Workshop')
    pick(page, 'employee_ids', 'Abdul Ghani'); pick(page, 'program_id', 'Soft Skills'); pick(page, 'course_id', 'Decision')
    page.locator('.o_form_button_save').first.click(); page.wait_for_selector('.modal-body:has-text("already assigned")', timeout=15000); page.wait_for_timeout(800)
    shot(page, '15_Training_duplicate_blocked.png', 'The same training cannot be assigned to the same employee twice', [(box(page, '.modal-body:has-text("already assigned")'), 'Blocked')])
    b.close()
