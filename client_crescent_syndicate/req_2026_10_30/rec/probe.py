import sys, os
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/pakistan garments/tools/rec')
from playwright.sync_api import sync_playwright
BASE = 'http://127.0.0.1:8069'
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True)
    ctx = b.new_context(viewport={'width': 1440, 'height': 900}, timezone_id='Asia/Karachi', accept_downloads=True)
    page = ctx.new_page()
    page.goto(BASE + '/web/login'); page.fill('input[name=login]', 'admin'); page.fill('input[name=password]', 'admin')
    page.click('form.oe_login_form button[type=submit]'); page.wait_for_url('**/odoo**', timeout=120000)
    page.goto(BASE + '/odoo/action-dotbd_hr_zk_attendance_suite.action_attendance_main_dashboard')
    page.wait_for_timeout(6000)
    page.screenshot(path='p1.png')
    sels = page.locator('select').all()
    print('selects', len(sels), [s.evaluate("e => [...e.options].map(o => o.text).slice(0,4).join('|')") for s in sels])
    b.close()
