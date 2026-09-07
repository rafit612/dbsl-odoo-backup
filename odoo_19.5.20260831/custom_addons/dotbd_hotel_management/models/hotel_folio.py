# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

CHARGE_TYPES = [
    ('room', 'Room'),
    ('restaurant', 'Restaurant & bar'),
    ('laundry', 'Laundry'),
    ('transport', 'Transport'),
    ('facility', 'Facilities'),
    ('venue', 'Venue hire'),
    ('spa', 'Spa & Wellness'),
    ('activity', 'Activities & Tickets'),
    ('minibar', 'Minibar & kit'),
    ('late_checkout', 'Late checkout'),
    ('lost_item', 'Lost or damaged item'),
    ('misc', 'Other'),
]


class HotelFolio(models.Model):
    """The guest's running bill.

    Every charge the stay generates lands here regardless of which department
    raised it, which is the only way the final bill can honestly show what is
    already paid and what is still owed. Services that take payment on the spot
    still write a line, marked as invoiced, so nothing is invisible at checkout.
    """

    _name = 'hotel.folio'
    _description = "Guest Bill"
    _inherit = ['mail.thread']
    _order = 'id desc'

    name = fields.Char(
        required=True, copy=False, readonly=True, index=True, default='New',
    )
    booking_id = fields.Many2one(
        'hotel.booking', required=True, index=True, ondelete='cascade',
    )
    property_id = fields.Many2one(
        related='booking_id.property_id', store=True, index=True,
    )
    company_id = fields.Many2one(
        related='booking_id.company_id', store=True, index=True,
    )
    currency_id = fields.Many2one(
        related='booking_id.currency_id', readonly=True,
    )
    partner_id = fields.Many2one(
        'res.partner', string='Billed To', index=True, tracking=True,
    )
    guest_name = fields.Char(related='booking_id.guest_name', store=True)
    guest_mobile = fields.Char(related='booking_id.guest_mobile', store=True)
    room_names = fields.Char(related='booking_id.room_names', store=True)
    booking_state = fields.Selection(
        related='booking_id.state', string='Booking Status',
        store=True, index=True,
    )
    arrival = fields.Datetime(related='booking_id.arrival', store=True)
    departure = fields.Datetime(related='booking_id.departure', store=True)

    line_ids = fields.One2many('hotel.folio.line', 'folio_id', string='Charges')

    # --- totals -----------------------------------------------------------
    amount_untaxed = fields.Monetary(compute='_compute_amounts', store=True)
    amount_tax = fields.Monetary(compute='_compute_amounts', store=True)
    amount_total = fields.Monetary(compute='_compute_amounts', store=True)
    amount_invoiced = fields.Monetary(
        compute='_compute_amounts', store=True,
        help="Total of charges already carried onto an invoice.",
    )
    amount_to_invoice = fields.Monetary(
        compute='_compute_amounts', store=True,
        help="Charges still waiting to be billed. This is what the guest owes "
             "at checkout on top of anything already settled.",
    )
    amount_paid = fields.Monetary(compute='_compute_payment', store=True)
    balance_due = fields.Monetary(compute='_compute_payment', store=True)

    state = fields.Selection(
        [
            ('open', 'Open'),
            ('invoiced', 'Invoiced'),
            ('settled', 'Settled'),
            ('closed', 'Closed'),
        ],
        default='open', required=True, tracking=True, index=True,
    )
    invoice_ids = fields.Many2many(
        'account.move', relation='hotel_folio_account_move_rel',
        column1='folio_id', column2='move_id',
        string='Invoices', copy=False,
    )
    invoice_count = fields.Integer(compute='_compute_invoice_count')
    note = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hotel.folio'
                ) or 'New'
        return super().create(vals_list)

    @api.depends('line_ids.price_subtotal', 'line_ids.price_tax',
                 'line_ids.price_total', 'line_ids.payment_state')
    def _compute_amounts(self):
        for folio in self:
            lines = folio.line_ids
            folio.amount_untaxed = sum(lines.mapped('price_subtotal'))
            folio.amount_tax = sum(lines.mapped('price_tax'))
            folio.amount_total = sum(lines.mapped('price_total'))
            billed = lines.filtered(lambda l: l.payment_state != 'to_invoice')
            folio.amount_invoiced = sum(billed.mapped('price_total'))
            folio.amount_to_invoice = folio.amount_total - folio.amount_invoiced

    @api.depends('invoice_ids.amount_residual', 'invoice_ids.state',
                 'invoice_ids.amount_total', 'amount_total',
                 'booking_id.invoice_ids.amount_residual')
    def _compute_payment(self):
        for folio in self:
            # Deposit invoices sit on the booking, service invoices on the
            # folio; the guest experiences one balance, so both are counted.
            moves = folio.invoice_ids | folio.booking_id.invoice_ids
            posted = moves.filtered(
                lambda m: m.state == 'posted' and m.move_type == 'out_invoice'
            )
            refunds = moves.filtered(
                lambda m: m.state == 'posted' and m.move_type == 'out_refund'
            )
            paid = sum(m.amount_total - m.amount_residual for m in posted)
            paid -= sum(m.amount_total - m.amount_residual for m in refunds)
            folio.amount_paid = paid
            folio.balance_due = folio.amount_total - paid

    @api.depends('invoice_ids')
    def _compute_invoice_count(self):
        for folio in self:
            folio.invoice_count = len(folio.invoice_ids)

    # ------------------------------------------------------------------
    # Invoicing
    # ------------------------------------------------------------------
    def action_create_invoice(self):
        """Bill every outstanding charge on one invoice.

        Deliberately one invoice for the whole folio rather than one per
        department: the guest is handed a single bill at the desk, and the
        already-settled services appear on it as history rather than as charges.
        """
        self.ensure_one()
        pending = self.line_ids.filtered(
            lambda l: l.payment_state == 'to_invoice'
        )
        if not pending:
            raise UserError(self.env._(
                "Every charge on %(name)s has already been invoiced.",
                name=self.name,
            ))

        partner = self.partner_id or self.booking_id._get_invoice_partner()
        move = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': partner.id,
            'invoice_origin': self.name,
            'invoice_date': fields.Date.context_today(self),
            'currency_id': self.currency_id.id,
            'narration': self.env._(
                "Folio %(folio)s for booking %(booking)s, guest %(guest)s, "
                "room(s) %(rooms)s.",
                folio=self.name, booking=self.booking_id.name,
                guest=self.guest_name or '-', rooms=self.room_names or '-',
            ),
            'invoice_line_ids': [
                (0, 0, line._prepare_invoice_line_vals()) for line in pending
            ],
        })

        for line in pending:
            matching = move.invoice_line_ids.filtered(
                lambda l, src=line: l.name == src.name
                and l.product_id == src.product_id
            )[:1]
            line.write({
                'payment_state': 'invoiced',
                'invoice_id': move.id,
                'invoice_line_id': matching.id if matching else False,
            })

        self.invoice_ids = [(4, move.id)]
        self.booking_id.invoice_ids = [(4, move.id)]
        self.state = 'invoiced'
        self.message_post(body=self.env._(
            "Invoice %(ref)s raised for %(count)s charge(s).",
            ref=move.name or move.display_name, count=len(pending),
        ))
        return move

    def action_view_invoices(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Invoices"),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.invoice_ids.ids)],
        }

    def action_split(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Split Bill"),
            'res_model': 'hotel.folio.split',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_folio_id': self.id},
        }

    def action_close(self):
        for folio in self:
            if folio.amount_to_invoice > 0.01:
                raise UserError(self.env._(
                    "%(name)s still has %(amount)s of uninvoiced charges.",
                    name=folio.name, amount=folio.amount_to_invoice,
                ))
        self.write({'state': 'closed'})
        for folio in self:
            if folio.booking_id.state == 'checked_out':
                folio.booking_id.state = 'done'
        return True

    # ------------------------------------------------------------------
    # Lookups used by the front desk and the point of sale
    # ------------------------------------------------------------------
    @api.model
    def find_open_for_room(self, room):
        """The live folio for a room, if a guest is in it."""
        if not room:
            return self.browse()
        return self.search([
            ('booking_state', '=', 'checked_in'),
            ('booking_id.room_ids', 'in', room.ids),
        ], limit=1)

    @api.model
    def find_open_for_mobile(self, mobile):
        """Live folios matching a mobile number, guest list included.

        Guests routinely give the number they booked with, the number of the
        person who booked for them, or their own. All three are searched.
        """
        if not mobile:
            return self.browse()
        mobile = mobile.strip()
        return self.search([
            ('booking_state', '=', 'checked_in'),
            '|',
            ('guest_mobile', '=', mobile),
            ('booking_id.guest_ids.mobile', '=', mobile),
        ])


class HotelFolioLine(models.Model):
    """One charge on a folio, whatever produced it.

    The generic ``source_model`` / ``source_id`` pair points back at the laundry
    order, transport request or point of sale order that caused the charge, so a
    disputed line on the bill can always be traced to its document without every
    service needing its own column here.
    """

    _name = 'hotel.folio.line'
    _description = "Bill Charge"
    _inherit = ['hotel.discount.mixin']
    _order = 'folio_id, charge_date, id'

    folio_id = fields.Many2one(
        'hotel.folio', string='Guest Bill', required=True, index=True,
        ondelete='cascade',
    )
    booking_id = fields.Many2one(
        'hotel.booking', index=True, ondelete='cascade',
    )
    booking_line_id = fields.Many2one(
        'hotel.booking.line', index=True, ondelete='set null',
    )
    property_id = fields.Many2one(
        related='folio_id.property_id', store=True, index=True,
    )
    company_id = fields.Many2one(
        related='folio_id.company_id', store=True, index=True,
    )
    currency_id = fields.Many2one(related='folio_id.currency_id', readonly=True)

    room_id = fields.Many2one('hotel.room', index=True)
    guest_id = fields.Many2one(
        'hotel.booking.guest', index=True, ondelete='set null',
        help="Set when a charge belongs to one member of the party rather than "
             "the room, which is what makes a split bill possible.",
    )
    product_id = fields.Many2one('product.product', required=True)
    name = fields.Char(required=True)
    charge_date = fields.Date(
        required=True, index=True,
        default=lambda self: fields.Date.context_today(self),
    )
    charge_type = fields.Selection(
        CHARGE_TYPES, default='misc', required=True, index=True,
    )

    quantity = fields.Float(default=1.0, required=True)
    uom_id = fields.Many2one(related='product_id.uom_id', readonly=True)
    price_unit = fields.Monetary(required=True)
    discount = fields.Float(string='Discount %')
    tax_ids = fields.Many2many(
        'account.tax', string='Taxes',
        domain="[('type_tax_use', '=', 'sale')]",
    )
    price_subtotal = fields.Monetary(compute='_compute_amounts', store=True)
    price_tax = fields.Monetary(compute='_compute_amounts', store=True)
    price_total = fields.Monetary(compute='_compute_amounts', store=True)

    entitlement_id = fields.Many2one(
        'hotel.entitlement', string='Entitlement', readonly=True,
        help="Set when the charge was covered by a package inclusion. The line "
             "is kept at a full discount rather than dropped, so the guest can "
             "see what they received for free.",
    )

    payment_state = fields.Selection(
        [
            ('to_invoice', 'To invoice'),
            ('invoiced', 'Invoiced'),
            ('paid', 'Paid'),
        ],
        default='to_invoice', required=True, index=True, readonly=True,
        help="'To invoice' means the charge is riding on the room bill. "
             "'Paid' means the department already took the money.",
    )
    invoice_id = fields.Many2one('account.move', readonly=True, index=True)
    invoice_line_id = fields.Many2one('account.move.line', readonly=True)

    source_model = fields.Char(readonly=True, index=True)
    source_id = fields.Integer(readonly=True, index=True)
    note = fields.Char()

    _quantity_nonzero = models.Constraint(
        'CHECK (quantity != 0)',
        'A folio charge cannot have a zero quantity.',
    )

    @api.depends('quantity', 'price_unit', 'discount', 'tax_ids',
                 'product_id', 'folio_id.partner_id')
    def _compute_amounts(self):
        for line in self:
            gross = line.price_unit * (1.0 - (line.discount or 0.0) / 100.0)
            if line.tax_ids:
                res = line.tax_ids.compute_all(
                    gross, currency=line.currency_id,
                    quantity=line.quantity, product=line.product_id,
                    partner=line.folio_id.partner_id or None,
                )
                line.price_subtotal = res['total_excluded']
                line.price_tax = res['total_included'] - res['total_excluded']
                line.price_total = res['total_included']
            else:
                subtotal = gross * line.quantity
                line.price_subtotal = subtotal
                line.price_tax = 0.0
                line.price_total = subtotal

    @api.onchange('product_id')
    def _onchange_product_id(self):
        for line in self:
            if not line.product_id:
                continue
            if not line.name:
                line.name = line.product_id.display_name
            if not line.price_unit:
                line.price_unit = line.product_id.lst_price
            if not line.tax_ids:
                company = line.company_id or line.env.company
                line.tax_ids = line.product_id.taxes_id.filtered(
                    lambda t: not t.company_id or t.company_id == company
                )

    @api.constrains('discount')
    def _check_discount(self):
        for line in self:
            if not 0.0 <= line.discount <= 100.0:
                raise ValidationError(self.env._(
                    "A charge discount must be between 0 and 100 percent."
                ))

    def write(self, vals):
        locked = self.filtered(lambda l: l.payment_state != 'to_invoice')
        protected = {'quantity', 'price_unit', 'discount', 'product_id', 'tax_ids'}
        if locked and protected & set(vals):
            raise UserError(self.env._(
                "%(count)s charge(s) have already been invoiced and cannot be "
                "repriced. Raise a credit note instead.",
                count=len(locked),
            ))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_invoiced(self):
        for line in self:
            if line.payment_state != 'to_invoice':
                raise UserError(self.env._(
                    "%(name)s has been invoiced and cannot be deleted.",
                    name=line.name,
                ))

    def _prepare_invoice_line_vals(self):
        self.ensure_one()
        # Drop any tax belonging to another company; Odoo's company check
        # rejects the whole invoice otherwise, and the charge is the same.
        company = self.company_id or self.env.company
        taxes = self.tax_ids.filtered(
            lambda t: not t.company_id or t.company_id == company
        )
        return {
            'product_id': self.product_id.id,
            'name': self.name,
            'quantity': self.quantity,
            'price_unit': self.price_unit,
            'discount': self.discount,
            'tax_ids': [(6, 0, taxes.ids)],
        }

    def action_open_source(self):
        """Jump to the document that created this charge."""
        self.ensure_one()
        if not self.source_model or not self.source_id:
            raise UserError(self.env._(
                "This charge was entered by hand and has no source document."
            ))
        return {
            'type': 'ir.actions.act_window',
            'res_model': self.source_model,
            'res_id': self.source_id,
            'view_mode': 'form',
        }
