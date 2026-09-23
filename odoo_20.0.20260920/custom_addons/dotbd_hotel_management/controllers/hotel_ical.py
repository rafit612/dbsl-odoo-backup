# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request


class HotelIcalController(http.Controller):
    """Serves an availability calendar to a channel that polls for it.

    Public by necessity — the far end is a crawler with no Odoo account — and
    therefore authenticated by an unguessable token in the path rather than by
    a session. The response carries only dates: which nights are gone, never
    who is in the room, what they paid, or anything else about them.
    """

    @http.route('/hotel/ical/<int:channel_id>/<string:token>.ics',
                type='http', auth='public', methods=['GET'], csrf=False,
                sitemap=False)
    def hotel_ical_feed(self, channel_id, token, **kwargs):
        channel = request.env['hotel.ical.channel'].sudo().browse(
            channel_id
        ).exists()

        # One failure mode for a wrong id, a wrong token, an inactive channel
        # and an import-only channel: a poller learns nothing from the
        # difference between them.
        if (not channel
                or not channel.active
                or channel.direction != 'export'
                or not channel.access_token
                or channel.access_token != token):
            return request.not_found()

        body = channel.build_ical()
        filename = f"{channel.room_type_id.code or 'availability'}.ics"
        return request.make_response(body, headers=[
            ('Content-Type', 'text/calendar; charset=utf-8'),
            ('Content-Disposition', f'inline; filename="{filename}"'),
            # Channels poll frequently; a short cache spares the database
            # without letting a stale calendar oversell a room.
            ('Cache-Control', 'public, max-age=300'),
        ])
