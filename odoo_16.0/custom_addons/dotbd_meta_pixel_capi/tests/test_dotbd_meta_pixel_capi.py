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
from odoo.tests.common import HttpCase, TransactionCase, tagged


class TestMetaPixelTracking(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ir_config_parameter = cls.env['ir.config_parameter'].sudo()

    def setUp(self):
        super().setUp()
        self.ir_config_parameter.set_param('dotbd_meta_pixel_capi.meta_tracking', False)
        self.ir_config_parameter.set_param('dotbd_meta_pixel_capi.pixel_id', False)

    def test_settings_persist_values_in_namespaced_parameters(self):
        settings = self.env['res.config.settings'].create({
            'meta_tracking': True,
            'pixel_id': '1234567890',
        })

        settings.execute()

        self.assertEqual(
            self.ir_config_parameter.get_param('dotbd_meta_pixel_capi.meta_tracking'),
            'True',
        )
        self.assertEqual(
            self.ir_config_parameter.get_param('dotbd_meta_pixel_capi.pixel_id'),
            '1234567890',
        )

        new_settings = self.env['res.config.settings'].create({})
        self.assertTrue(new_settings.meta_tracking)
        self.assertEqual(new_settings.pixel_id, '1234567890')

    def test_onchange_clears_pixel_id_when_tracking_disabled(self):
        settings = self.env['res.config.settings'].new({
            'meta_tracking': True,
            'pixel_id': '1234567890',
        })

        settings.meta_tracking = False
        settings._onchange_meta_tracking()

        self.assertEqual(settings.pixel_id, '')

    def test_pageview_tracker_returns_uuid_event_id(self):
        event_id = self.env['meta.pixel.tracker'].get_pageview_event_id()
        self.assertTrue(event_id)
        self.assertEqual(len(event_id), 36)  # canonical UUID4 string

    def test_capi_pii_hashing_normalization(self):
        from ..utils import hash_email, hash_phone, hash_city, hash_zip
        import hashlib

        def sha(v):
            return hashlib.sha256(v.encode()).hexdigest()

        self.assertEqual(hash_email('  User@Example.COM  '), sha('user@example.com'))
        self.assertEqual(hash_phone('+1 (555) 123-4567'), sha('15551234567'))
        self.assertEqual(hash_city('New York'), sha('newyork'))
        self.assertEqual(hash_zip('SW1A 1AA'), sha('sw1a1aa'))
        self.assertIsNone(hash_email(''))
        self.assertIsNone(hash_phone('abc'))


@tagged('post_install', '-at_install')
class TestMetaPixelTemplate(HttpCase):
    """Render the real website homepage over HTTP to verify pixel injection."""

    def _set_params(self, tracking, pixel_id):
        # No CAPI access token is configured, so get_pageview_event_id()
        # returns a UUID without firing any network request.
        ICP = self.env['ir.config_parameter'].sudo()
        ICP.set_param('dotbd_meta_pixel_capi.meta_tracking', tracking)
        ICP.set_param('dotbd_meta_pixel_capi.pixel_id', pixel_id)

    def test_pixel_template_renders_only_when_tracking_enabled(self):
        self._set_params('True', '1234567890')

        html = self.url_open('/').text

        self.assertIn("fbq('init', '1234567890');", html)
        self.assertIn("fbq('track', 'PageView', {}, {eventID: window._fbPageViewId});", html)
        self.assertIn('https://www.facebook.com/tr?id=1234567890&amp;ev=PageView&amp;noscript=1', html)
        self.assertIn('/dotbd_meta_pixel_capi/static/src/js/meta_pixel.js', html)

    def test_pixel_template_is_hidden_when_tracking_disabled(self):
        self._set_params(False, '1234567890')

        html = self.url_open('/').text

        self.assertNotIn("fbq('init'", html)
        self.assertNotIn('facebook.com/tr?id=1234567890', html)
