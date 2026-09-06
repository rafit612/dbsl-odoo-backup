# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit

################################################################################
from odoo import http
from odoo.http import request


class ExternalVideoPlaybackProgress(http.Controller):
    """Stores 'resume where you left off' positions for video lessons.

    Kept deliberately small: the player posts its position every few seconds,
    so this must stay cheap and must never raise for an anonymous viewer.
    """

    @http.route('/elearning/video/save_position', type='jsonrpc', auth='public', website=True)
    def save_position(self, slide_id, position, duration=0):
        user = request.env.user
        if user._is_public():
            # Anonymous previews have no partner to store progress against.
            return {'stored': False}

        slide = request.env['slide.slide'].sudo().browse(int(slide_id)).exists()
        if not slide:
            return {'stored': False}
        # Only store for people actually entitled to watch this lesson.
        if not slide.is_preview and not slide.channel_id.sudo(False).with_user(user).is_member:
            return {'stored': False}

        try:
            position = max(0.0, float(position))
            duration = max(0.0, float(duration))
        except (TypeError, ValueError):
            return {'stored': False}

        partner = user.partner_id
        SlidePartner = request.env['slide.slide.partner'].sudo()
        record = SlidePartner.search([
            ('slide_id', '=', slide.id), ('partner_id', '=', partner.id),
        ], limit=1)
        vals = {'resume_position': position, 'watched_duration': duration}
        if record:
            record.write(vals)
        else:
            SlidePartner.create(dict(vals, slide_id=slide.id, partner_id=partner.id))
        return {'stored': True}
