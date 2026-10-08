# -*- coding: utf-8 -*-
from odoo import fields, models

# Enterprise's voip.call has no "ringing" state.
STATE_MAP = {'ringing': 'calling'}


class DotbdVoipCall(models.Model):
    _inherit = 'dotbd.voip.call'

    voip_call_id = fields.Many2one('voip.call', string='Enterprise Call', readonly=True,
                                   ondelete='set null', copy=False)

    def _external_sync(self):
        """Mirror desk-phone calls into Enterprise's call history, so the
        Enterprise softphone's Recent tab lists them too."""
        super()._external_sync()
        for call in self.sudo().filtered(lambda c: c.source == 'desk_phone'):
            values = {
                'state': STATE_MAP.get(call.state, call.state),
                'start_date': call.start_date,
                'end_date': call.end_date,
                'partner_id': call.partner_id.id,
            }
            if call.voip_call_id:
                call.voip_call_id.write(values)
            else:
                call.voip_call_id = self.env['voip.call'].sudo().create({
                    **values,
                    'phone_number': call.phone_number,
                    'direction': call.direction,
                    'user_id': call.user_id.id,
                    'activity_name': call.activity_name,
                })
