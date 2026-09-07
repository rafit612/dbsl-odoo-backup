# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError


class HotelFolioSplit(models.TransientModel):
    """Move some charges onto a second guest bill.

    Groups routinely settle in parts: the company pays the rooms, the
    individuals pay their own bar tabs. Rather than inventing a second billing
    concept, the charges are moved to another bill on the same booking and each
    bill invoices its own partner.
    """

    _name = 'hotel.folio.split'
    _description = 'Split Bill'

    folio_id = fields.Many2one(
        'hotel.folio', string='Guest Bill', required=True, readonly=True,
    )
    booking_id = fields.Many2one(related='folio_id.booking_id', readonly=True)
    currency_id = fields.Many2one(related='folio_id.currency_id', readonly=True)

    split_mode = fields.Selection(
        [
            ('by_lines', 'Pick the charges to move'),
            ('by_guest', 'Everything belonging to one guest'),
            ('by_room', 'Everything belonging to one room'),
            ('by_type', 'Everything of one charge type'),
        ],
        default='by_lines', required=True,
    )
    line_ids = fields.Many2many(
        'hotel.folio.line', string='Charges to Move',
        domain="[('folio_id', '=', folio_id), "
               "('payment_state', '=', 'to_invoice')]",
    )
    guest_id = fields.Many2one(
        'hotel.booking.guest', string='Guest',
        domain="[('booking_id', '=', booking_id)]",
    )
    room_id = fields.Many2one(
        'hotel.room', string='Room',
        domain="[('id', 'in', room_domain_ids)]",
    )
    room_domain_ids = fields.Many2many(
        'hotel.room', compute='_compute_room_domain',
    )
    charge_type = fields.Selection(
        selection=lambda self: self.env['hotel.folio.line']._fields[
            'charge_type'
        ].selection,
        string='Charge Type',
    )

    target_partner_id = fields.Many2one(
        'res.partner', string='Bill the Split Charges To', required=True,
        help="Who settles the charges being moved.",
    )
    resolved_line_ids = fields.Many2many(
        'hotel.folio.line', 'hotel_folio_split_resolved_rel',
        compute='_compute_resolved_lines', string='Will Move',
    )
    resolved_amount = fields.Monetary(compute='_compute_resolved_lines')

    @api.depends('booking_id')
    def _compute_room_domain(self):
        for wizard in self:
            wizard.room_domain_ids = wizard.booking_id.room_ids

    @api.depends('split_mode', 'line_ids', 'guest_id', 'room_id',
                 'charge_type', 'folio_id')
    def _compute_resolved_lines(self):
        for wizard in self:
            pending = wizard.folio_id.line_ids.filtered(
                lambda l: l.payment_state == 'to_invoice'
            )
            mode = wizard.split_mode
            if mode == 'by_lines':
                selected = wizard.line_ids
            elif mode == 'by_guest':
                selected = pending.filtered(
                    lambda l, g=wizard.guest_id: l.guest_id == g
                ) if wizard.guest_id else pending.browse()
            elif mode == 'by_room':
                selected = pending.filtered(
                    lambda l, r=wizard.room_id: l.room_id == r
                ) if wizard.room_id else pending.browse()
            else:
                selected = pending.filtered(
                    lambda l, t=wizard.charge_type: l.charge_type == t
                ) if wizard.charge_type else pending.browse()
            wizard.resolved_line_ids = selected
            wizard.resolved_amount = sum(selected.mapped('price_total'))

    def action_split(self):
        self.ensure_one()
        lines = self.resolved_line_ids
        if not lines:
            raise UserError(self.env._(
                "Nothing was selected to move."
            ))
        invoiced = lines.filtered(lambda l: l.payment_state != 'to_invoice')
        if invoiced:
            raise UserError(self.env._(
                "%(count)s of the selected charges have already been invoiced "
                "and cannot be moved.", count=len(invoiced),
            ))
        if lines == self.folio_id.line_ids:
            raise UserError(self.env._(
                "That would move every charge and leave the original bill "
                "empty. Change who the existing bill is billed to instead."
            ))

        new_folio = self.env['hotel.folio'].create({
            'booking_id': self.booking_id.id,
            'partner_id': self.target_partner_id.id,
            'note': self.env._(
                "Split from bill %(ref)s by %(user)s.",
                ref=self.folio_id.name, user=self.env.user.name,
            ),
        })
        lines.write({'folio_id': new_folio.id})

        self.folio_id.message_post(body=self.env._(
            "%(count)s charge(s) totalling %(amount)s moved to bill "
            "%(new)s, billed to %(partner)s.",
            count=len(lines), amount=self.resolved_amount,
            new=new_folio.name, partner=self.target_partner_id.display_name,
        ))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("New Bill"),
            'res_model': 'hotel.folio',
            'res_id': new_folio.id,
            'view_mode': 'form',
        }
