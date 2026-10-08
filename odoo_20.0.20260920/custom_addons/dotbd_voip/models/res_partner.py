# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.fields import Domain

from .utils import digits_only, t9_encode


class ResPartner(models.Model):
    _name = 'res.partner'
    _inherit = ['res.partner', 'dotbd.voip.queue.mixin']

    dotbd_voip_marketing_call_consent = fields.Boolean(
        string='Consented to marketing calls', copy=False,
        help='Enable only when the contact has agreed to receive marketing calls.')
    dotbd_voip_marketing_call_opt_out = fields.Boolean(
        string='Do not call for marketing', copy=False,
        help='Suppress this contact from future voice marketing campaigns.')

    dotbd_voip_t9 = fields.Char(
        string='Keypad Search Key', compute='_compute_dotbd_voip_t9', store=True, index='trigram',
        help='The name spelled with keypad digits, for T9 search in the softphone.')
    dotbd_voip_call_count = fields.Integer(string='Calls', compute='_compute_dotbd_voip_call_count')

    @api.depends('name')
    def _compute_dotbd_voip_t9(self):
        for partner in self:
            partner.dotbd_voip_t9 = t9_encode(partner.name) or False

    def _compute_dotbd_voip_call_count(self):
        counts = dict(self.env['dotbd.voip.call']._read_group(
            [('partner_id', 'in', self.ids)], ['partner_id'], ['__count']))
        for partner in self:
            partner.dotbd_voip_call_count = counts.get(partner, 0)

    def action_dotbd_voip_view_calls(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_voip.action_dotbd_voip_call')
        action['domain'] = [('partner_id', '=', self.id)]
        action['context'] = {'create': False}
        return action

    @api.model
    def dotbd_voip_search_contacts(self, search='', offset=0, limit=30, t9=False):
        """Contacts with a phone number, for the softphone's Contacts tab.
        With `t9`, `search` is keypad digits: they match the start of a word
        of the name ("5646" finds John) or a part of the number."""
        domain = Domain('phone', '!=', False)
        if search and t9:
            digits = digits_only(search)
            if not digits:
                return []
            domain &= (Domain('dotbd_voip_t9', 'ilike', f' {digits}')
                       | Domain('phone_sanitized', 'ilike', digits) | Domain('phone', 'ilike', digits))
        elif search:
            domain &= (Domain('name', 'ilike', search) | Domain('phone', 'ilike', search)
                       | Domain('email', 'ilike', search) | Domain('parent_id.name', 'ilike', search))
        partners = self.search(domain, offset=offset, limit=limit, order='name, id')
        return [{
            'id': partner.id,
            'name': partner.name,
            'phone': partner.phone,
            'email': partner.email or False,
            'company_name': partner.parent_id.name or False,
            'function': partner.function or False,
        } for partner in partners]
