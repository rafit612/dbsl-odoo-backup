# -*- coding: utf-8 -*-
"""Token minting. Every assertion here corresponds to a Phase 0 finding."""
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestKormiToken(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        groups_field = ('group_ids' if 'group_ids' in cls.env['res.users']._fields
                        else 'groups_id')
        cls.portal_user = cls.env['res.users'].create({
            'name': 'Kormi Token Test',
            'login': 'kormi.token.test@example.com',
            groups_field: [(6, 0, [cls.env.ref('base.group_portal').id])],
        })

    def test_token_is_minted_on_the_target_user(self):
        """The Phase 0 trap: a plain .sudo()._generate() mints on uid 1
        (OdooBot) with no error raised. _enrol must use with_user()."""
        device, key = self.env['kormi.device']._enrol(
            self.portal_user, label='Test Phone')
        self.assertEqual(device.user_id, self.portal_user)
        self.assertEqual(device.apikey_id.user_id, self.portal_user,
                         'token was minted on the wrong account')
        self.assertNotEqual(device.apikey_id.user_id.id, 1,
                            'token minted on OdooBot')
        self.assertTrue(key)
        self.assertEqual(device.key_index, key[:8])

    def test_token_scope_is_rpc(self):
        """scope must be exactly 'rpc' or _check_credentials never matches it.
        19.5 additionally makes scope required=True."""
        device, _key = self.env['kormi.device']._enrol(
            self.portal_user, label='Test Phone')
        self.assertEqual(device.apikey_id.scope, 'rpc')

    def test_minted_token_validates(self):
        _device, key = self.env['kormi.device']._enrol(
            self.portal_user, label='Test Phone')
        uid = self.env['res.users.apikeys'].sudo()._check_credentials(
            scope='rpc', key=key)
        self.assertEqual(uid, self.portal_user.id)

    def test_revoke_kills_the_token(self):
        device, key = self.env['kormi.device']._enrol(
            self.portal_user, label='Test Phone')
        device._revoke(reason='test')
        uid = self.env['res.users.apikeys'].sudo()._check_credentials(
            scope='rpc', key=key)
        self.assertNotEqual(uid, self.portal_user.id,
                            'revoked token still authenticates')
        self.assertTrue(device.revoked)

    def test_device_limit_revokes_oldest(self):
        cfg = self.env['kormi.config'].get_singleton()
        cfg.max_devices_per_user = 2
        d1, _ = self.env['kormi.device']._enrol(self.portal_user, label='Phone 1')
        d2, _ = self.env['kormi.device']._enrol(self.portal_user, label='Phone 2')
        d3, _ = self.env['kormi.device']._enrol(self.portal_user, label='Phone 3')
        self.assertTrue(d1.revoked, 'oldest device should have been revoked')
        self.assertFalse(d2.revoked)
        self.assertFalse(d3.revoked)

    def test_default_token_is_lifetime(self):
        """Access is controlled by revoking, not by expiry. A fresh install
        must mint tokens with no expiration date at all."""
        cfg = self.env['kormi.config'].get_singleton()
        self.assertEqual(cfg.token_lifetime_days, 0,
                         'default should be lifetime tokens')
        device, _key = self.env['kormi.device']._enrol(
            self.portal_user, label='Test Phone')
        self.assertFalse(device.expires_on,
                         'lifetime token minted with an expiry date')
        self.assertFalse(device.needs_refresh(),
                         'a lifetime token never needs refreshing')

    def test_rotate_keeps_same_device_row(self):
        """Refresh must not create a new device — same row, new key."""
        device, old_key = self.env['kormi.device']._enrol(
            self.portal_user, label='Test Phone')
        device_id_before = device.id

        new_key = device._rotate()

        self.assertEqual(device.id, device_id_before,
                         'rotate created a new device instead of reusing one')
        self.assertNotEqual(new_key, old_key)

        old_uid = self.env['res.users.apikeys'].sudo()._check_credentials(
            scope='rpc', key=old_key)
        self.assertNotEqual(old_uid, self.portal_user.id,
                            'old token still works after rotate')

        new_uid = self.env['res.users.apikeys'].sudo()._check_credentials(
            scope='rpc', key=new_key)
        self.assertEqual(new_uid, self.portal_user.id)

    def test_rotate_refuses_on_revoked_device(self):
        from odoo.exceptions import UserError
        device, _key = self.env['kormi.device']._enrol(
            self.portal_user, label='Test Phone')
        device._revoke(reason='test')
        with self.assertRaises(UserError):
            device._rotate()

    def test_needs_refresh_respects_configured_expiry(self):
        """When an admin DOES opt into expiry, needs_refresh must fire inside
        the threshold and not before."""
        from datetime import timedelta
        from odoo import fields as odoo_fields
        cfg = self.env['kormi.config'].get_singleton()
        cfg.token_lifetime_days = 30
        device, _key = self.env['kormi.device']._enrol(
            self.portal_user, label='Test Phone')
        self.assertTrue(device.expires_on)
        self.assertFalse(device.needs_refresh(threshold_days=14),
                         '30-day token should not need refresh yet')

        device.sudo().write({
            'expires_on': odoo_fields.Datetime.now() + timedelta(days=5)})
        self.assertTrue(device.needs_refresh(threshold_days=14),
                        'token expiring in 5 days should need refresh at a 14-day threshold')

    def test_source_module_never_calls_public_generate(self):
        """19.5 gates the public generate()/revoke() behind an ICP setting.
        Using them would work on 18/19 and break on 19.5."""
        import os
        from odoo.addons import dotbd_kormi_hr
        root = os.path.dirname(dotbd_kormi_hr.__file__)
        offenders = []
        for dirpath, _dirs, files in os.walk(root):
            if 'tests' in dirpath:
                continue
            for name in files:
                if not name.endswith('.py'):
                    continue
                path = os.path.join(dirpath, name)
                with open(path, encoding='utf-8') as fh:
                    for lineno, line in enumerate(fh, 1):
                        if '.generate(' in line and '_generate(' not in line:
                            offenders.append('%s:%s' % (path, lineno))
        self.assertFalse(
            offenders,
            'Use _generate(), not the public generate() — 19.5 gates it: %s'
            % offenders)
