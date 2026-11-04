from odoo.tests import HttpCase, tagged

WAIT = """
const wait = async (sel, ms = 10000) => {
    const end = Date.now() + ms;
    while (Date.now() < end) {
        const el = document.querySelector(sel);
        if (el) { return el; }
        await new Promise(r => setTimeout(r, 100));
    }
    throw new Error('not found: ' + sel);
};
"""


@tagged('post_install', '-at_install')
class TestOpenclawUi(HttpCase):
    """Every screen of the app opens in the browser without a client error."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.conn = cls.env['openclaw.connection'].create({
            'name': 'UI bot', 'user_id': cls.env['res.users'].create({'name': 'UI Bot', 'login': 'ui_bot'}).id,
        })

    def _open(self, xmlid, ready, suffix=''):
        action = self.env.ref(xmlid)
        self.browser_js(f'/odoo/action-{action.id}{suffix}', "console.log('test successful')",
                        ready=f"!!document.querySelector('{ready}')", login='admin')

    def test_screens_open(self):
        self._open('dotbd_openclaw_connector.openclaw_connection_action', '.o_list_view')
        self._open('dotbd_openclaw_connector.openclaw_connection_action', '.o_form_view', f'/{self.conn.id}')
        self._open('dotbd_openclaw_connector.openclaw_approval_action', '.o_list_view, .o_view_nocontent')
        self._open('dotbd_openclaw_connector.openclaw_audit_action', '.o_list_view, .o_view_nocontent')
        self._open('dotbd_openclaw_connector.openclaw_guide_action', '.o_openclaw_guide')
        self._open('dotbd_openclaw_connector.openclaw_settings_action', '.o_setting_box, .o_settings_container, [name=openclaw_disabled]')

    def test_token_window(self):
        action = self.env.ref('dotbd_openclaw_connector.openclaw_connection_action')
        code = WAIT + """
(async () => {
    const btn = [...document.querySelectorAll('.o_form_view button')].find(b => b.textContent.trim() === 'Generate Token');
    btn.click();
    const gen = await wait('.modal footer button.btn-primary');
    gen.click();
    await wait('.modal [name=token] .o_field_CopyClipboardChar, .modal div[name=token]');
    await wait('.modal [name=chat_message]');
    const token = document.querySelector('.modal div[name=token]').textContent;
    if (!token.includes('oc_')) { throw new Error('token not shown: ' + token); }
    console.log('test successful');
})().catch(e => console.error(e.message));
"""
        self.browser_js(f'/odoo/action-{action.id}/{self.conn.id}', code,
                        ready="!!document.querySelector('.o_form_view button')", login='admin')
        self.conn.invalidate_recordset()
        self.assertEqual(self.conn.token_state, 'active')
