# -*- coding: utf-8 -*-
import logging

from odoo import fields, models

_logger = logging.getLogger(__name__)

# Enterprise's voip.call has no "ringing" state.
STATE_MAP = {'ringing': 'calling'}


class DotbdVoipCall(models.Model):
    _inherit = 'dotbd.voip.call'

    voip_call_id = fields.Many2one('voip.call', string='Enterprise Call', readonly=True,
                                   ondelete='set null', copy=False)

    def _external_sync(self):
        """Mirror desk-phone calls into Enterprise's call history, so the
        Enterprise softphone's Recent tab lists them too. Odoo 20 computes
        end_date from start_date + duration (seconds) and only accepts
        known state transitions, so a refused mirror is logged, never raised:
        it must not break the desk-phone call itself."""
        super()._external_sync()
        for call in self.sudo().filtered(lambda c: c.source == 'desk_phone'):
            values = {
                'state': STATE_MAP.get(call.state, call.state),
                'start_date': call.start_date,
                'duration': int(round(call.duration * 60)),
                'partner_id': call.partner_id.id,
            }
            try:
                with self.env.cr.savepoint():
                    if call.voip_call_id:
                        call.voip_call_id.write(values)
                    else:
                        call.voip_call_id = self.env['voip.call'].sudo().create({
                            **values,
                            'phone_number': call.phone_number,
                            'direction': call.direction,
                            'user_id': call.user_id.id,
                        })
            except Exception:  # noqa: BLE001 - mirroring is best effort
                _logger.exception('Could not mirror desk-phone call %s into voip.call', call.id)
