from playwright.sync_api import sync_playwright
BASE = 'http://127.0.0.1:8069'
with sync_playwright() as p:
    b = p.chromium.launch(channel='chrome', headless=True)
    ctx = b.new_context(viewport={'width': 1440, 'height': 900}, timezone_id='Asia/Karachi')
    page = ctx.new_page()
    page.goto(BASE + '/web/login'); page.fill('input[name=login]', 'admin'); page.fill('input[name=password]', 'admin')
    page.click('form.oe_login_form button[type=submit]'); page.wait_for_url('**/odoo**', timeout=120000)
    page.goto(BASE + '/odoo/action-dotbd_hr_zk_attendance_suite.attendance_report_wizard_action')
    page.wait_for_timeout(4000)
    print(page.locator('.modal div[name=report_type]').inner_html()[:800])
    print('---', page.locator('.modal div[name=device_ids]').inner_html()[:600])
    page.goto(BASE + '/odoo/action-dotbd_hr_zk_attendance_suite.action_org_chart_wizard')
    page.wait_for_timeout(4000)
    print('---', page.locator('.modal div[name=chart_by]').inner_html()[:900])
    b.close()
