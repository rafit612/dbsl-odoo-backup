# -*- coding: utf-8 -*-
"""Send SMS from the softphone contact card (was dotbd_voip_sms).

For a known contact the SMS is posted in their chatter; for an unknown number
it is sent to the number. Uses whatever SMS gateway Odoo is set up with.
"""
from odoo import _, api, models


class DotbdVoipCall(models.Model):
    _inherit = 'dotbd.voip.call'

    @api.model
    def _dotbd_voip_card_tools(self, phone_number, partner):
        tools = super()._dotbd_voip_card_tools(phone_number, partner)
        if 'sms.composer' in self.env and (phone_number or partner.phone):
            tools.append({'key': 'sms', 'label': _('Send SMS'), 'icon': 'chat_bubble'})
        return tools

    @api.model
    def _dotbd_voip_run_card_tool(self, key, phone_number, partner):
        if key != 'sms':
            return super()._dotbd_voip_run_card_tool(key, phone_number, partner)
        if partner and partner.phone:
            # Posted in the contact's chatter, like any SMS sent from Odoo.
            context = {
                'default_composition_mode': 'comment',
                'default_res_model': 'res.partner',
                'default_res_id': partner.id,
                'default_number_field_name': 'phone',
            }
        else:
            context = {'default_composition_mode': 'numbers', 'default_numbers': phone_number}
        return {
            'type': 'ir.actions.act_window',
            'name': _('Send SMS'),
            'res_model': 'sms.composer',
            'views': [[False, 'form']],
            'target': 'new',
            'context': context,
        }
