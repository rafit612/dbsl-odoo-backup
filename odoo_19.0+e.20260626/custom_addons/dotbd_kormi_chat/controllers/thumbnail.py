# -*- coding: utf-8 -*-
"""A PDF or video preview the browser could not render must not become an
error popup.

When Discuss or a chatter shows a PDF or a video, the browser draws a preview
and sends it to /mail/attachment/update_thumbnail (Odoo 19 and 20). If it
could not draw one, what it sends is not an image and Odoo answers with
"This file could not be decoded as an image file." — a popup in front of a
file that opens perfectly well. Fall back to Odoo's own generic file icon
instead, which is what Odoo does when no preview is sent at all.
"""
from odoo import http
from odoo.exceptions import UserError
from odoo.http import request

try:
    from odoo.addons.mail.controllers.attachment import AttachmentController
except ImportError:                                  # pragma: no cover
    AttachmentController = None

if AttachmentController is not None and hasattr(AttachmentController,
                                                'mail_attachement_update_thumbnail'):

    class KormiAttachmentThumbnail(AttachmentController):

        @http.route()
        def mail_attachement_update_thumbnail(self, attachment_id, thumbnail=None,
                                              access_token=None, **kwargs):
            parent = super().mail_attachement_update_thumbnail
            if not thumbnail:
                return parent(attachment_id, thumbnail=thumbnail, access_token=access_token)
            try:
                with request.env.cr.savepoint():
                    return parent(attachment_id, thumbnail=thumbnail, access_token=access_token)
            except UserError:
                # Not an image (or not a PDF/video at all: then this raises again).
                return parent(attachment_id, thumbnail=None, access_token=access_token)
