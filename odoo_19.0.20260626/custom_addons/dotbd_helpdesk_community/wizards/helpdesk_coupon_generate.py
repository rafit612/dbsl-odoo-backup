# -- coding: utf-8 --
from odoo import models, fields, api, _
from odoo.exceptions import UserError


class HelpdeskCouponGenerate(models.TransientModel):
    _name = 'helpdesk.coupon.generate'
    _description = 'Generate Coupon from Helpdesk Ticket'

    ticket_id = fields.Many2one('helpdesk.ticket', string='Ticket', required=True)
    program_type = fields.Selection([
        ('coupons', 'Coupon'),
        ('gift_card', 'Gift Card'),
    ], string='Type', required=True, default='coupons')
    program_id = fields.Many2one(
        'loyalty.program', string='Program', required=True,
        domain="[('program_type', '=', program_type)]",
    )
    points = fields.Float(string='Value / Points', default=1.0)
    expiration_date = fields.Date(string='Valid Until')

    @api.onchange('program_type')
    def _onchange_program_type(self):
        self.program_id = False

    def action_generate(self):
        self.ensure_one()
        ticket = self.ticket_id
        if not ticket.partner_id:
            raise UserError(_('Set a customer on the ticket before generating a coupon.'))
        card = self.env['loyalty.card'].create({
            'program_id': self.program_id.id,
            'partner_id': ticket.partner_id.id,
            'points': self.points,
            'expiration_date': self.expiration_date,
            'helpdesk_ticket_id': ticket.id,
        })
        label = _('Gift card') if self.program_type == 'gift_card' else _('Coupon')
        ticket.message_post(
            body=_('%(label)s generated for %(partner)s: <strong>%(code)s</strong>',
                   label=label, partner=ticket.partner_id.name, code=card.code),
            message_type='notification',
        )
        return {'type': 'ir.actions.act_window_close'}
