# -*- coding: utf-8 -*-
#############################################################################
#
#    Dot BD Solutions Limited
#
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit (<https://www.dotbdsolutions.com>)
#
#    You can modify it under the terms of the Odoo Proprietary License
#    (OPL-1). See <https://www.odoo.com/documentation/master/legal/licenses.html>
#    for more details.
#
#############################################################################
import hashlib

from odoo.addons.http_routing.tests.common import MockRequest
from odoo.tests.common import TransactionCase


class TestTikTokPixelUtils(TransactionCase):
    """Unit tests for PII hashing utilities."""

    def test_hash_email_normalises_and_hashes(self):
        from dotbd_tiktok_pixel_eapi.utils import hash_email
        expected = hashlib.sha256('user@example.com'.encode()).hexdigest()
        self.assertEqual(hash_email('  User@Example.COM  '), expected)

    def test_hash_email_returns_none_for_empty(self):
        from dotbd_tiktok_pixel_eapi.utils import hash_email
        self.assertIsNone(hash_email(''))
        self.assertIsNone(hash_email(None))

    def test_hash_phone_e164_format(self):
        from dotbd_tiktok_pixel_eapi.utils import hash_phone
        expected = hashlib.sha256('+15551234567'.encode()).hexdigest()
        self.assertEqual(hash_phone('+1 (555) 123-4567'), expected)

    def test_hash_phone_adds_plus_prefix(self):
        from dotbd_tiktok_pixel_eapi.utils import hash_phone
        expected = hashlib.sha256('+8801711234567'.encode()).hexdigest()
        self.assertEqual(hash_phone('8801711234567'), expected)

    def test_hash_phone_returns_none_for_empty(self):
        from dotbd_tiktok_pixel_eapi.utils import hash_phone
        self.assertIsNone(hash_phone(''))
        self.assertIsNone(hash_phone(None))

    def test_hash_external_id(self):
        from dotbd_tiktok_pixel_eapi.utils import hash_external_id
        expected = hashlib.sha256('42'.encode()).hexdigest()
        self.assertEqual(hash_external_id(42), expected)
        self.assertEqual(hash_external_id('42'), expected)

    def test_extract_ttclid_from_url(self):
        from dotbd_tiktok_pixel_eapi.utils import extract_ttclid_from_url
        url = 'https://example.com/product?ttclid=E.C.P.AbCdEf&other=1'
        self.assertEqual(extract_ttclid_from_url(url), 'E.C.P.AbCdEf')

    def test_extract_ttclid_returns_none_when_absent(self):
        from dotbd_tiktok_pixel_eapi.utils import extract_ttclid_from_url
        self.assertIsNone(extract_ttclid_from_url('https://example.com/product'))
        self.assertIsNone(extract_ttclid_from_url(None))


class TestTikTokPixelSettings(TransactionCase):
    """Tests for Settings model — config parameter persistence."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ICP = cls.env['ir.config_parameter'].sudo()

    def setUp(self):
        super().setUp()
        self.ICP.set_param('dotbd_tiktok_pixel_eapi.tiktok_tracking', False)
        self.ICP.set_param('dotbd_tiktok_pixel_eapi.pixel_id', False)

    def test_settings_persist_values(self):
        settings = self.env['res.config.settings'].create({
            'tiktok_tracking': True,
            'tiktok_pixel_id': 'D8ATSE3C77U6KT5BQCSG',
        })
        settings.execute()

        self.assertEqual(
            self.ICP.get_param('dotbd_tiktok_pixel_eapi.tiktok_tracking'),
            'True',
        )
        self.assertEqual(
            self.ICP.get_param('dotbd_tiktok_pixel_eapi.pixel_id'),
            'D8ATSE3C77U6KT5BQCSG',
        )

    def test_get_values_reads_true_correctly(self):
        self.ICP.set_param('dotbd_tiktok_pixel_eapi.tiktok_tracking', 'True')
        settings = self.env['res.config.settings'].create({})
        self.assertTrue(settings.tiktok_tracking)

    def test_get_values_false_string_does_not_enable_tracking(self):
        # 'False' string must not be treated as truthy
        self.ICP.set_param('dotbd_tiktok_pixel_eapi.tiktok_tracking', 'False')
        settings = self.env['res.config.settings'].create({})
        self.assertFalse(settings.tiktok_tracking)

    def test_onchange_clears_credentials_when_disabled(self):
        settings = self.env['res.config.settings'].new({
            'tiktok_tracking': True,
            'tiktok_pixel_id': 'D8ATSE3C77U6KT5BQCSG',
            'tiktok_access_token': 'secret_token',
        })
        settings.tiktok_tracking = False
        settings._onchange_tiktok_tracking()

        self.assertEqual(settings.tiktok_pixel_id, '')
        self.assertEqual(settings.tiktok_access_token, '')


class TestTikTokPixelTemplate(TransactionCase):
    """Integration tests for QWeb template injection."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.website = cls.env.ref('website.default_website')
        cls.ICP = cls.env['ir.config_parameter'].sudo()
        cls.test_view = cls.env['ir.ui.view'].create({
            'name': 'tiktok pixel test page',
            'type': 'qweb',
            'key': 'dotbd_tiktok_pixel_eapi.test_page',
            'arch_db': '''
                <t t-name="dotbd_tiktok_pixel_eapi.test_page">
                    <t t-call="website.layout">
                        <div id="wrap">
                            <div class="oe_structure"/>
                        </div>
                    </t>
                </t>
            ''',
        })

    def setUp(self):
        super().setUp()
        self.ICP.set_param('dotbd_tiktok_pixel_eapi.tiktok_tracking', False)
        self.ICP.set_param('dotbd_tiktok_pixel_eapi.pixel_id', False)

    def _render_page(self):
        with MockRequest(self.env, website=self.website):
            return str(
                self.env['ir.qweb']._render(
                    self.test_view.id,
                    website_id=self.website.id,
                )
            )

    def test_pixel_renders_when_tracking_enabled(self):
        self.ICP.set_param('dotbd_tiktok_pixel_eapi.tiktok_tracking', 'True')
        self.ICP.set_param('dotbd_tiktok_pixel_eapi.pixel_id', 'D8ATSE3C77U6KT5BQCSG')

        rendered = self._render_page()

        self.assertIn('TiktokAnalyticsObject', rendered)
        self.assertIn('D8ATSE3C77U6KT5BQCSG', rendered)
        self.assertIn("ttq.page", rendered)
        self.assertIn('_ttPixelConfig', rendered)

    def test_pixel_hidden_when_tracking_disabled(self):
        self.ICP.set_param('dotbd_tiktok_pixel_eapi.tiktok_tracking', False)
        self.ICP.set_param('dotbd_tiktok_pixel_eapi.pixel_id', 'D8ATSE3C77U6KT5BQCSG')

        rendered = self._render_page()

        self.assertNotIn('TiktokAnalyticsObject', rendered)
        self.assertNotIn('D8ATSE3C77U6KT5BQCSG', rendered)

    def test_pixel_hidden_when_pixel_id_missing(self):
        self.ICP.set_param('dotbd_tiktok_pixel_eapi.tiktok_tracking', 'True')
        self.ICP.set_param('dotbd_tiktok_pixel_eapi.pixel_id', False)

        rendered = self._render_page()

        self.assertNotIn('TiktokAnalyticsObject', rendered)
