# -*- coding: utf-8 -*-
from odoo import fields, models, _


class CrmLead(models.Model):
    _name = 'crm.lead'
    _inherit = ['crm.lead', 'dotbd.voip.queue.mixin']

    dotbd_voip_quotation_count = fields.Integer(
        string='VoIP Quotations', compute='_compute_dotbd_voip_quotation_count')

    def _compute_dotbd_voip_quotation_count(self):
        Request = self.env['dotbd.voip.request']
        for lead in self:
            if not lead.id:  # a lead still being created has no quotations
                lead.dotbd_voip_quotation_count = 0
                continue
            requests = Request.search([
                ('crm_lead_ref', '=', f'crm.lead,{lead.id}'),
                ('sale_order_ref', '!=', False),
            ])
            order_ids = {order.id for order in requests.mapped('sale_order_ref')
                         if order and order._name == 'sale.order'}
            if ('sale.order' in self.env
                    and 'opportunity_id' in self.env['sale.order']._fields):
                order_ids.update(self.env['sale.order'].search([('opportunity_id', '=', lead.id)]).ids)
            lead.dotbd_voip_quotation_count = len(order_ids)

    def action_view_dotbd_voip_quotations(self):
        self.ensure_one()
        requests = self.env['dotbd.voip.request'].search([
            ('crm_lead_ref', '=', f'crm.lead,{self.id}'),
            ('sale_order_ref', '!=', False),
        ])
        if 'sale.order' not in self.env:
            return {'type': 'ir.actions.act_window_close'}
        orders = self.env['sale.order']
        for order in requests.mapped('sale_order_ref'):
            if order and order._name == 'sale.order':
                orders |= order
        if 'opportunity_id' in self.env['sale.order']._fields:
            orders |= self.env['sale.order'].search([('opportunity_id', '=', self.id)])
        return {
            'type': 'ir.actions.act_window', 'name': _('VoIP Quotations'),
            'res_model': 'sale.order', 'view_mode': 'list,form',
            'domain': [('id', 'in', orders.ids)],
        }
