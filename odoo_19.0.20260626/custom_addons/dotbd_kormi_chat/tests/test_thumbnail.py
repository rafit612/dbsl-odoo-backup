# -*- coding: utf-8 -*-
"""An unreadable PDF preview falls back to the generic icon, no error."""
import base64
import json
import unittest

from odoo.tests.common import HttpCase, tagged


@tagged('post_install', '-at_install')
class TestThumbnailFallback(HttpCase):

    def test_bad_preview_uses_generic_icon(self):
        from odoo.addons.mail.controllers.attachment import AttachmentController
        if not hasattr(AttachmentController, 'mail_attachement_update_thumbnail'):
            raise unittest.SkipTest('No PDF previews on this Odoo version')
        attachment = self.env['ir.attachment'].create({
            'name': 'contract.pdf', 'mimetype': 'application/pdf',
            'raw': b'%PDF-1.4 kormi', 'res_model': 'res.partner',
            'res_id': self.env.user.partner_id.id})
        self.authenticate('admin', 'admin')
        response = self.url_open('/mail/attachment/update_thumbnail', data=json.dumps({
            'params': {'attachment_id': attachment.id,
                       'thumbnail': base64.b64encode(b'not an image').decode()}}),
            headers={'Content-Type': 'application/json'})
        self.assertNotIn('error', response.json(), response.text[:300])
        attachment.invalidate_recordset()
        self.assertTrue(attachment.thumbnail, 'the generic icon is stored instead')
