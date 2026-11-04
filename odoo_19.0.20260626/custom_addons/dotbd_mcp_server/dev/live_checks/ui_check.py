"""Open every screen as admin and as a plain MCP user. Fails on an error dialog or a browser console error."""
import sys
from playwright.sync_api import sync_playwright
BASE, OUT = 'http://localhost:8182', sys.argv[1]
ADMIN_ACTIONS = ['action_mcp_connection_test', 'action_mcp_model', 'action_mcp_custom_tool', 'action_mcp_oauth_client',
                 'action_mcp_log', 'action_mcp_oauth_token', 'action_mcp_settings']
bad = []
def login(page, user, pw):
    page.goto(BASE + '/web/login', wait_until='domcontentloaded')
    page.fill('input[name=login]', user); page.fill('input[name=password]', pw); page.click('button[type=submit]')
    page.wait_for_selector('.o_web_client', timeout=60000)
def check(page, label, errors):
    page.wait_for_timeout(1200)
    dialog = page.query_selector('.o_error_dialog, .o_dialog .modal-title:has-text("Error")')
    if dialog or errors:
        bad.append((label, errors[:2], dialog.inner_text()[:200] if dialog else ''))
    print(('FAIL ' if dialog or errors else 'PASS ') + label)
    page.screenshot(path=f'{OUT}/{label}.png')
    errors.clear()
with sync_playwright() as p:
    browser = p.chromium.launch(channel='chrome', headless=True)
    for user, pw, actions in (('admin', 'admin', ADMIN_ACTIONS), ('mina', 'mina_pw_12345', ['action_mcp_oauth_token'])):
        ctx = browser.new_context(viewport={'width': 1400, 'height': 900}); page = ctx.new_page(); errors = []
        page.on('console', lambda m: errors.append(m.text[:200]) if m.type == 'error' else None)
        page.on('pageerror', lambda e: errors.append(str(e)[:200]))
        login(page, user, pw)
        for action in actions:
            page.goto(f'{BASE}/odoo/action-dotbd_mcp_server.{action}', wait_until='domcontentloaded')
            page.wait_for_selector('.o_action_manager .o_view_controller, .o_settings_container, .o_form_view', timeout=30000)
            check(page, f'{user}_{action}', errors)
        if user == 'admin':
            page.goto(f'{BASE}/odoo/action-dotbd_mcp_server.action_mcp_model/new', wait_until='domcontentloaded')
            page.wait_for_selector('.o_form_view', timeout=30000)
            check(page, 'admin_model_form', errors)
            page.goto(f'{BASE}/odoo/action-dotbd_mcp_server.action_mcp_model', wait_until='domcontentloaded')
            page.wait_for_selector('.o_list_view, .o_view_nocontent', timeout=30000)
            page.click('.o_data_row td.o_data_cell >> nth=1'); page.wait_for_selector('.o_form_view'); check(page, 'admin_model_open', errors)
            log_url = f'{BASE}/odoo/action-dotbd_mcp_server.action_mcp_log'
            page.goto(log_url, wait_until='domcontentloaded'); page.wait_for_selector('.o_data_row', timeout=30000)
            page.click('.o_data_row td.o_data_cell >> nth=1'); page.wait_for_selector('.o_form_view'); check(page, 'admin_log_open', errors)
            # wizards are dialogs: open via the menu tree
            for action, label in (('action_mcp_setup_wizard', 'admin_setup_wizard'), ('action_mcp_tool_tester', 'admin_tool_tester')):
                page.goto(f'{BASE}/odoo/action-dotbd_mcp_server.{action}', wait_until='domcontentloaded')
                page.wait_for_selector('.modal .o_form_view, .o_form_view', timeout=30000); check(page, label, errors)
        else:
            page.goto(f'{BASE}/odoo/action-dotbd_mcp_server.action_mcp_tool_tester', wait_until='domcontentloaded')
            page.wait_for_selector('.o_form_view', timeout=30000); check(page, 'mina_tool_tester', errors)
        page.goto(BASE + '/odoo', wait_until='domcontentloaded'); page.wait_for_selector('.o_user_menu', timeout=30000)
        page.click('.o_user_menu button'); page.wait_for_timeout(300)
        page.click('.dropdown-item:has-text("Preferences"), .dropdown-item:has-text("My Profile")')
        page.wait_for_selector('.o_form_view', timeout=30000); page.wait_for_timeout(800)
        page.click('.nav-link:has-text("Security")')
        visible = bool(page.query_selector('button[name=action_mcp_generate_key]'))
        check(page, f'{user}_profile_security', errors)
        print('   New MCP Key button visible:', visible)
        if user == 'mina':
            page.click('button[name=action_mcp_generate_key]')
            page.wait_for_selector('.modal button[name=make_key]', timeout=30000)
            check(page, 'mina_key_description', errors)
            page.click('.modal button[name=make_key]')
            page.wait_for_selector('.modal input[type=password]', timeout=30000)
            page.fill('.modal input[type=password]', pw)
            page.click('.modal button[name=run_check]')
            page.wait_for_selector('.modal [name=key] span, .modal [name=key] input', timeout=30000)
            node = page.query_selector('.modal [name=key] span') or page.query_selector('.modal [name=key] input')
            key = (node.inner_text() or node.input_value()).strip()
            open(f'{OUT}/browser_key', 'w').write(key)
            check(page, 'mina_key_shown', errors)
            print('   key created in the browser, length', len(key))
        ctx.close()
    browser.close()
print('UI ALL PASS' if not bad else ('UI FAILED', bad))
