# -*- coding: utf-8 -*-
"""Selenium walkthrough of the softphone against a running Odoo and a real PBX.

Not part of the Odoo test runner (it drives an ordinary running server, like
a user would). Usage:

    pip install selenium
    python selenium_walkthrough.py --url http://127.0.0.1:8195 --db voip19apps \\
        --login admin --password admin --ws ws://127.0.0.1:8088/ws \\
        --extension 1001 --secret test-1001 --echo-number 600 --shots /tmp/shots

The PBX needs the extension (webrtc=yes) and an echo number that answers.
Chrome's fake microphone is used, so no sound card is needed. The script
exits non-zero on the first failed check and saves a screenshot per step.
"""
import argparse
import os
import sys
import time
import xmlrpc.client
from urllib.parse import urlparse

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


class Walkthrough:
    def __init__(self, args):
        self.args = args
        os.makedirs(args.shots, exist_ok=True)
        self.step_no = 0
        common = xmlrpc.client.ServerProxy(f'{args.url}/xmlrpc/2/common')
        self.uid = common.authenticate(args.db, args.login, args.password, {})
        if not self.uid:
            sys.exit('Cannot log in over XML-RPC; check --db/--login/--password.')
        self.rpc = xmlrpc.client.ServerProxy(f'{args.url}/xmlrpc/2/object', allow_none=True)
        options = webdriver.ChromeOptions()
        if not args.show:
            options.add_argument('--headless=new')
        for flag in ('--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream',
                     '--autoplay-policy=no-user-gesture-required', '--window-size=1400,900'):
            options.add_argument(flag)
        options.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
        self.driver = webdriver.Chrome(options=options)
        self.wait = WebDriverWait(self.driver, 30)

    # -- helpers ---------------------------------------------------------
    def call(self, model, method, *args, **kwargs):
        return self.rpc.execute_kw(self.args.db, self.uid, self.args.password, model, method, list(args), kwargs)

    def step(self, name):
        self.step_no += 1
        path = os.path.join(self.args.shots, f'{self.step_no:02d}_{name}.png')
        self.driver.save_screenshot(path)
        print(f'  ok  {self.step_no:02d} {name}')

    def css(self, selector, clickable=False):
        condition = EC.element_to_be_clickable if clickable else EC.visibility_of_element_located
        return self.wait.until(condition((By.CSS_SELECTOR, selector)))

    def click(self, selector):
        self.css(selector, clickable=True).click()

    def text_in(self, selector, text):
        self.wait.until(EC.text_to_be_present_in_element((By.CSS_SELECTOR, selector), text))

    def check_console(self):
        errors = [entry['message'] for entry in self.driver.get_log('browser')
                  if entry['level'] == 'SEVERE' and 'favicon' not in entry['message']]
        if errors:
            raise AssertionError('Browser console errors:\n' + '\n'.join(errors))

    # -- data ------------------------------------------------------------
    def prepare(self):
        a = self.args
        provider = self.call('dotbd.voip.provider', 'search', [('name', '=', 'Selenium PBX')])
        values = {'name': 'Selenium PBX', 'mode': 'prod', 'sequence': 1, 'ws_server': a.ws,
                  'pbx_domain': urlparse(a.ws).hostname, 'recording_policy': 'user'}
        if provider:
            self.call('dotbd.voip.provider', 'write', provider, values)
            provider = provider[0]
        else:
            provider = self.call('dotbd.voip.provider', 'create', values)
        self.call('res.users', 'write', [self.uid], {
            'dotbd_voip_provider_id': provider, 'dotbd_voip_username': a.extension,
            'dotbd_voip_secret': a.secret, 'dotbd_voip_call_method': 'softphone',
            'dotbd_voip_dnd': False, 'dotbd_voip_mobile_method': 'voip'})
        self.partner_id = self.call('res.partner', 'create', {
            'name': f'Selenium Customer {int(time.time())}', 'phone': a.echo_number})
        self.partner_name = self.call('res.partner', 'read', [self.partner_id], ['name'])[0]['name']

    # -- the walkthrough -------------------------------------------------
    def run(self):
        a = self.args
        d = self.driver
        print('Selenium walkthrough of dotbd_voip')
        self.prepare()

        d.get(f'{a.url}/web/login?db={a.db}')
        self.css('input[name=login]').send_keys(a.login)
        self.css('input[name=password]').send_keys(a.password)
        self.click('form.oe_login_form button[type=submit]')
        self.css('.o_main_navbar')
        self.step('logged_in')

        # The softphone registers to the PBX.
        self.click('.o_dotbd_voip_systray button')
        self.text_in('.o_dotbd_softphone .badge', 'Online')
        self.step('softphone_online')

        # Microphone and devices: Chrome's fake microphone must be listed.
        self.click('.o_dotbd_devices_toggle')
        self.click('.o_dotbd_allow_mic') if d.find_elements(By.CSS_SELECTOR, '.o_dotbd_allow_mic') else None
        self.text_in('.o_dotbd_device_menu', 'Microphone allowed')
        # The device list loads just after the permission check.
        self.wait.until(lambda drv: len(drv.find_elements(By.CSS_SELECTOR, '#o_dotbd_input option')) > 1)
        options = [o.text for o in d.find_elements(By.CSS_SELECTOR, '#o_dotbd_input option')]
        assert any('Fake' in o or 'fake' in o for o in options), f'fake microphone not listed: {options}'
        self.step('devices_menu')
        self.click('.o_dotbd_devices_toggle')
        self.click('.o_dotbd_softphone_header button[title=Close]')

        # Call from the contact form's phone field.
        d.get(f'{a.url}/odoo/res.partner/{self.partner_id}')
        self.click('.o_field_phone input')
        self.click('.o_field_phone .o_phone_form_link')
        self.text_in('.o_dotbd_call_view h4', self.partner_name)
        self.text_in('.o_dotbd_call_status', '00:0')
        self.step('real_call_connected')
        time.sleep(3)  # talk to the echo for a moment
        self.click(".o_dotbd_call_view button[title='Hang up']")
        self.text_in('.o_dotbd_call_status', 'Call ended')
        self.step('call_ended')

        # Outcome and note, then check the contact's chatter.
        for tag in d.find_elements(By.CSS_SELECTOR, '.o_dotbd_outcome'):
            if tag.text.strip() == 'Resolved':
                tag.click()
                break
        self.css('.o_dotbd_call_view textarea').send_keys('Selenium: customer confirmed the fix')
        self.step('summary_filled')
        for button in d.find_elements(By.CSS_SELECTOR, '.o_dotbd_call_view button'):
            if button.text.strip() == 'Save':
                button.click()
                break
        self.css('.o_dotbd_softphone_tabs')
        messages = self.call('mail.message', 'search_read',
                             [('model', '=', 'res.partner'), ('res_id', '=', self.partner_id)],
                             fields=['body'])
        bodies = ' '.join(m['body'] for m in messages)
        assert 'Outgoing call' in bodies, 'call summary missing from the chatter'
        assert 'Selenium: customer confirmed the fix' in bodies, 'note missing from the chatter'
        assert 'Resolved' in bodies, 'outcome missing from the chatter'
        d.refresh()
        self.css('.o-mail-Chatter')
        self.text_in('.o-mail-Chatter', 'Outgoing call')
        self.step('chatter_shows_call')

        # Contact card: create an opportunity for this customer.
        self.click('.o_dotbd_voip_systray button')
        self.click(".o_dotbd_softphone_tabs button[title='Contacts']")
        search = self.css('.o_dotbd_softphone_search')
        search.clear()
        search.send_keys(self.partner_name)
        # Wait for the search result, then open exactly this customer.
        row = self.wait.until(EC.element_to_be_clickable((
            By.XPATH, f"//div[contains(@class,'o_dotbd_softphone_row')]"
                      f"[.//div[normalize-space()='{self.partner_name}']]//div[contains(@class,'cursor-pointer')]")))
        row.click()
        self.text_in('.o_dotbd_contact_card', 'Call history')
        self.step('contact_card')
        create = [b for b in d.find_elements(By.CSS_SELECTOR, '.o_dotbd_card_create') if 'Opportunity' in b.text]
        if create:
            create[0].click()
            name = self.css(".o_form_view .o_field_widget[name='name'] textarea")
            self.wait.until(lambda drv: self.partner_name in (name.get_attribute('value') or ''))
            name.send_keys(Keys.CONTROL, 'a')
            name.send_keys('Selenium follow-up')
            self.click('.o_form_button_save')
            self.css('.o_form_saved')
            leads = self.call('crm.lead', 'search_read', [('partner_id', '=', self.partner_id)], fields=['name'])
            assert [l['name'] for l in leads] == ['Selenium follow-up'], f'unexpected leads: {leads}'
            self.step('opportunity_created')
        else:
            print('  --  CRM not installed: opportunity step skipped')

        calls = self.call('dotbd.voip.call', 'search_read', [('partner_id', '=', self.partner_id)],
                          fields=['state', 'duration', 'tag_ids'])
        assert calls and calls[0]['state'] == 'terminated' and calls[0]['duration'] > 0, calls
        self.check_console()
        print(f'All checks passed ({self.step_no} steps). Screenshots in {a.shots}')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--url', required=True)
    parser.add_argument('--db', required=True)
    parser.add_argument('--login', default='admin')
    parser.add_argument('--password', default='admin')
    parser.add_argument('--ws', required=True, help='PBX WebSocket URL')
    parser.add_argument('--extension', required=True)
    parser.add_argument('--secret', required=True)
    parser.add_argument('--echo-number', default='600')
    parser.add_argument('--shots', default='selenium_shots')
    parser.add_argument('--show', action='store_true', help='show the browser window')
    args = parser.parse_args()
    walkthrough = Walkthrough(args)
    try:
        walkthrough.run()
    except Exception as error:  # noqa: BLE001 - report and keep the evidence
        walkthrough.driver.save_screenshot(os.path.join(args.shots, 'FAILED.png'))
        print(f'FAILED at step {walkthrough.step_no + 1}: {error}')
        sys.exit(1)
    finally:
        walkthrough.driver.quit()


if __name__ == '__main__':
    main()
