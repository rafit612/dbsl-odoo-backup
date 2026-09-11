# -*- coding: utf-8 -*-
import secrets
import uuid

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError


class HotelActivityTicket(models.Model):
    """One purchase of tickets against one activity type.

    Like a spa appointment, this may have no ``booking_id`` at all — a local
    day visitor buying a water park pass online is a normal case, not an
    edge case, so ``partner_id`` stands in for the customer whenever there is
    no stay to bill it to.
    """

    _name = 'hotel.activity.ticket'
    _description = 'Activity Ticket'
    _inherit = ['mail.thread', 'hotel.charge.mixin', 'hotel.discount.mixin',
                'hotel.notification.mixin']
    _order = 'activity_date desc, id desc'

    name = fields.Char(
        required=True, copy=False, readonly=True, index=True, default='New',
    )
    ticket_type_id = fields.Many2one(
        'hotel.activity.ticket.type', required=True, index=True, tracking=True,
        domain="[('property_id', '=', property_id)]",
    )
    property_id = fields.Many2one(
        'hotel.property', required=True, index=True,
        default=lambda self: self.env['hotel.property'].search([], limit=1),
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    currency_id = fields.Many2one(
        related='property_id.currency_id', readonly=True,
    )
    booking_id = fields.Many2one(
        'hotel.booking', string='Guest Booking', index=True,
        help="Link to a stay when the guest is resident, so the tickets "
             "land on their bill.",
    )
    guest_id = fields.Many2one(
        'hotel.booking.guest', string='Guest',
        domain="[('booking_id', '=', booking_id)]",
    )
    partner_id = fields.Many2one(
        'res.partner', string='Customer',
        help="Required when there is no linked stay — a day visitor booked "
             "through the website, for instance.",
    )
    contact_name = fields.Char()
    contact_mobile = fields.Char(index=True)

    activity_date = fields.Date(
        required=True, default=lambda self: fields.Date.context_today(self),
    )
    quantity = fields.Integer(
        string='Tickets', default=1, required=True,
        help="Number of people covered by this purchase.",
    )
    price_unit = fields.Monetary(
        compute='_compute_from_type', store=True, readonly=False,
    )
    discount = fields.Float(string='Discount %')
    tax_ids = fields.Many2many('account.tax', string='Taxes')

    entitlement_id = fields.Many2one(
        'hotel.entitlement', string='Covered By', readonly=True, copy=False,
    )
    covered_at_confirm = fields.Integer(
        readonly=True, copy=False,
        help="Tickets the package allowance actually covered, frozen at "
             "confirmation so the price cannot drift once the entitlement's "
             "remaining count drops.",
    )
    billable_quantity = fields.Integer(
        compute='_compute_billable', store=True,
        help="Tickets actually charged, after any package allowance.",
    )

    ticket_code = fields.Char(
        readonly=True, copy=False, index=True,
        help="Shown to the guest and checked at the gate.",
    )
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('confirmed', 'Confirmed'),
            ('redeemed', 'Redeemed'),
            ('cancelled', 'Cancelled'),
        ],
        default='draft', required=True, tracking=True, index=True,
    )
    redeemed_at = fields.Datetime(readonly=True, copy=False)
    access_token = fields.Char(
        copy=False, readonly=True, default=lambda self: uuid.uuid4().hex,
        help="Lets a website visitor with no portal account see their own "
             "e-ticket.",
    )
    note = fields.Text()

    _quantity_positive = models.Constraint(
        'CHECK (quantity > 0)',
        'A ticket purchase must cover at least one person.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hotel.activity.ticket'
                ) or 'New'
        return super().create(vals_list)

    @api.depends('ticket_type_id')
    def _compute_from_type(self):
        for ticket in self:
            ticket.price_unit = ticket.ticket_type_id.price

    @api.depends('quantity', 'state', 'covered_at_confirm', 'entitlement_id',
                 'entitlement_id.qty_remaining')
    def _compute_billable(self):
        for ticket in self:
            if ticket.state in ('confirmed', 'redeemed'):
                # Frozen once confirmed, for the same reason facility usage
                # freezes its covered hours: consuming the entitlement drops
                # its remaining quantity to zero, which must not silently
                # re-price an already-settled purchase upward.
                covered = ticket.covered_at_confirm
            elif ticket.entitlement_id:
                covered = min(ticket.quantity, int(ticket.entitlement_id.qty_remaining))
            else:
                covered = 0
            ticket.billable_quantity = max(ticket.quantity - covered, 0)

    @api.depends('billable_quantity', 'price_unit', 'discount')
    def _compute_amount_total(self):
        for ticket in self:
            ticket.amount_total = (
                ticket.billable_quantity * ticket.price_unit
                * (1.0 - (ticket.discount or 0.0) / 100.0)
            )

    @api.onchange('ticket_type_id')
    def _onchange_ticket_type_id(self):
        for ticket in self:
            if ticket.ticket_type_id:
                ticket.tax_ids = ticket.ticket_type_id.product_id.taxes_id

    @api.onchange('booking_id')
    def _onchange_booking_id(self):
        for ticket in self:
            if ticket.booking_id:
                ticket.partner_id = (
                    ticket.booking_id.corporate_partner_id
                    or ticket.booking_id.partner_id
                )
                ticket.contact_name = ticket.booking_id.guest_name
                ticket.contact_mobile = ticket.booking_id.guest_mobile

    @api.onchange('booking_id', 'ticket_type_id', 'activity_date')
    def _onchange_claim_entitlement(self):
        for ticket in self:
            ticket._claim_entitlement()

    def _claim_entitlement(self):
        Entitlement = self.env['hotel.entitlement']
        for ticket in self:
            if not ticket.booking_id or not ticket.ticket_type_id.product_id:
                continue
            found = Entitlement.find_for_order(
                ticket.booking_id, ticket.ticket_type_id.product_id,
                ticket.activity_date, guest=ticket.guest_id or None,
            )
            ticket.entitlement_id = found

    @api.constrains('booking_id', 'partner_id')
    def _check_customer(self):
        for ticket in self:
            if not ticket.booking_id and not ticket.partner_id:
                raise ValidationError(self.env._(
                    "%(name)s needs either a linked stay or a customer, so "
                    "it can be invoiced.", name=ticket.name,
                ))

    @api.constrains('discount')
    def _check_discount(self):
        for ticket in self:
            if not 0.0 <= ticket.discount <= 100.0:
                raise ValidationError(self.env._(
                    "A discount must be between 0 and 100 percent."
                ))

    def action_confirm(self):
        """Issue the ticket: settle it, and cut the redemption code."""
        self._claim_entitlement()
        for ticket in self:
            covered = 0
            ent = ticket.entitlement_id
            if ent:
                covered = min(ticket.quantity, int(ent.qty_remaining))
            ticket.covered_at_confirm = covered
            ticket.state = 'confirmed'
            if not ticket.ticket_code:
                ticket.ticket_code = secrets.token_hex(4).upper()
            if ent and covered:
                ent.consume(
                    quantity=covered, source_model=ticket._name,
                    source_id=ticket.id, note=ticket.name,
                )
            if not ticket.is_charged and ticket.billable_quantity > 0:
                ticket.action_settle()
            elif not ticket.is_charged:
                ticket.is_charged = True
            ticket._hotel_send_notification(
                'activity_confirmed', ticket.property_id,
                email_to=ticket.partner_id.email,
                mobile_to=ticket.contact_mobile,
            )
        return True

    def action_redeem(self):
        for ticket in self:
            if ticket.state != 'confirmed':
                raise UserError(self.env._(
                    "%(name)s is %(state)s and cannot be redeemed.",
                    name=ticket.name, state=ticket.state,
                ))
        self.write({'state': 'redeemed', 'redeemed_at': fields.Datetime.now()})
        return True

    def action_cancel(self):
        for ticket in self:
            if ticket.is_charged:
                raise UserError(self.env._(
                    "%(name)s has been billed. Raise a credit note instead.",
                    name=ticket.name,
                ))
        self.write({'state': 'cancelled'})
        return True

    # --- charge mixin -------------------------------------------------
    def _charge_type(self):
        return 'activity'

    def _charge_reference(self):
        self.ensure_one()
        return self.name

    def _charge_partner(self):
        self.ensure_one()
        if self.booking_id:
            return super()._charge_partner()
        if self.partner_id:
            return self.partner_id
        raise UserError(self.env._(
            "%(name)s has no customer to invoice.", name=self.name,
        ))

    def _charge_lines(self):
        self.ensure_one()
        if self.billable_quantity <= 0:
            return []
        return [{
            'product_id': self.ticket_type_id.product_id.id,
            'name': self.env._(
                "%(activity)s, %(qty)s ticket(s) on %(date)s (%(ref)s)",
                activity=self.ticket_type_id.name, qty=self.billable_quantity,
                date=self.activity_date, ref=self.name,
            ),
            'quantity': self.billable_quantity,
            'price_unit': self.price_unit,
            'discount': self.discount,
            'tax_ids': [(6, 0, self.tax_ids.ids)],
            'guest_id': self.guest_id.id,
            'entitlement_id': self.entitlement_id.id,
            'charge_date': self.activity_date,
        }]
