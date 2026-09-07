# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError


class HotelChargeMixin(models.AbstractModel):
    """Shared settlement behaviour for anything a guest can be billed for.

    Every service in the hotel faces the same fork: the guest pays the
    department now, or the charge rides on the room bill. Both must end in an
    invoice and both must leave a folio line, otherwise the bill at checkout is
    incomplete. Putting that once in a mixin means laundry, transport, the pool
    desk and the lost-property drawer cannot drift apart.

    Implementers must provide:

    * ``booking_id``, ``property_id``, ``currency_id``
    * ``_charge_type()`` returning a ``hotel.folio.line`` charge type
    * ``_charge_lines()`` returning a list of dicts with ``product_id``,
      ``name``, ``quantity``, ``price_unit`` and optionally ``tax_ids``,
      ``guest_id``, ``room_id``, ``discount``, ``entitlement_id``
    """

    _name = 'hotel.charge.mixin'
    _description = 'Hotel Chargeable Document'

    # Declared here because the Monetary field below needs a currency on the
    # model that defines it. Every concrete model overrides this with a related
    # field pointing at its property's currency.
    currency_id = fields.Many2one('res.currency', string='Currency')

    settlement = fields.Selection(
        [
            ('room', 'Charge to the room'),
            ('now', 'Paid to the department'),
        ],
        default='room', required=True,
        help="Charging the room defers the amount to the guest's bill at "
             "checkout. Paying now raises an invoice straight away.",
    )
    folio_id = fields.Many2one(
        'hotel.folio', string='Guest Bill', readonly=True, copy=False,
    )
    folio_line_ids = fields.One2many(
        'hotel.folio.line', 'source_id', string='Bill Charges',
        domain=lambda self: [('source_model', '=', self._name)],
        readonly=True,
    )
    invoice_id = fields.Many2one(
        'account.move', string='Invoice', readonly=True, copy=False,
    )
    is_charged = fields.Boolean(
        readonly=True, copy=False,
        help="Set once the charge has been pushed to a guest bill or an "
             "invoice, so it cannot be billed twice.",
    )
    amount_total = fields.Monetary(compute='_compute_amount_total', store=True)

    # ------------------------------------------------------------------
    # To be implemented
    # ------------------------------------------------------------------
    def _charge_type(self):
        raise NotImplementedError

    def _charge_lines(self):
        raise NotImplementedError

    def _charge_reference(self):
        """Label used on the invoice and the folio note."""
        self.ensure_one()
        return self.display_name

    def _compute_amount_total(self):
        """Fallback total, summed from the charge lines.

        Every concrete model overrides this with a real ``@api.depends`` on its
        own fields; this exists so the field is defined for the abstract case.
        """
        for record in self:
            record.amount_total = sum(
                line.get('quantity', 1.0) * line.get('price_unit', 0.0)
                * (1.0 - line.get('discount', 0.0) / 100.0)
                for line in record._charge_lines()
            )

    # ------------------------------------------------------------------
    # Settlement
    # ------------------------------------------------------------------
    def _guard_chargeable(self):
        for record in self:
            if record.is_charged:
                raise UserError(record.env._(
                    "%(ref)s has already been billed.",
                    ref=record._charge_reference(),
                ))
            if not record._charge_lines():
                raise UserError(record.env._(
                    "%(ref)s has nothing to bill.",
                    ref=record._charge_reference(),
                ))

    def action_charge_to_room(self):
        """Push the charge onto the guest's folio."""
        self._guard_chargeable()
        FolioLine = self.env['hotel.folio.line']
        for record in self:
            booking = record.booking_id
            if not booking:
                raise UserError(record.env._(
                    "%(ref)s is not linked to a booking, so there is no room "
                    "to charge. Take payment instead.",
                    ref=record._charge_reference(),
                ))
            if booking.state not in ('confirmed', 'checked_in'):
                raise UserError(record.env._(
                    "Booking %(name)s is %(state)s. Only a confirmed or "
                    "checked-in guest can have charges added to the room.",
                    name=booking.name, state=booking.state,
                ))
            folio = booking._ensure_folio()
            record.folio_id = folio
            FolioLine.create([
                dict(
                    vals,
                    folio_id=folio.id,
                    booking_id=booking.id,
                    charge_type=record._charge_type(),
                    source_model=record._name,
                    source_id=record.id,
                    payment_state='to_invoice',
                )
                for vals in record._charge_lines()
            ])
            record.is_charged = True
            record.settlement = 'room'
        # folio_line_ids is a One2many keyed on a plain Integer
        # (hotel.folio.line.source_id, not a Many2one — the different source
        # models are too heterogeneous to share one relational field), so the
        # ORM has no way to know the lines just created above belong to
        # these records and never invalidates the cache on its own. Without
        # this, code running later in the same transaction — the checkout
        # settlement report generated right after a same-request settle,
        # for one — would see stale, empty `folio_line_ids` even though the
        # lines are already in the database.
        self.invalidate_recordset(['folio_line_ids'])
        return True

    def action_pay_now(self):
        """Invoice the guest immediately and still record it on the folio.

        The folio line is written as already paid rather than skipped. The point
        is that the bill handed over at checkout lists what was settled on the
        spot alongside what is still owed, instead of pretending those charges
        never happened.
        """
        self._guard_chargeable()
        FolioLine = self.env['hotel.folio.line']
        moves = self.env['account.move']
        for record in self:
            partner = record._charge_partner()
            move = self.env['account.move'].create({
                'move_type': 'out_invoice',
                'partner_id': partner.id,
                'invoice_origin': record._charge_reference(),
                'invoice_date': fields.Date.context_today(record),
                'currency_id': record.currency_id.id,
                'invoice_line_ids': [
                    (0, 0, {
                        'product_id': vals['product_id'],
                        'name': vals['name'],
                        'quantity': vals.get('quantity', 1.0),
                        'price_unit': vals.get('price_unit', 0.0),
                        'discount': vals.get('discount', 0.0),
                        'tax_ids': vals.get('tax_ids', [(6, 0, [])]),
                    })
                    for vals in record._charge_lines()
                ],
            })
            record.invoice_id = move
            moves |= move

            booking = record.booking_id
            if booking:
                folio = booking._ensure_folio()
                record.folio_id = folio
                FolioLine.create([
                    dict(
                        vals,
                        folio_id=folio.id,
                        booking_id=booking.id,
                        charge_type=record._charge_type(),
                        source_model=record._name,
                        source_id=record.id,
                        payment_state='paid',
                        invoice_id=move.id,
                    )
                    for vals in record._charge_lines()
                ])
            record.is_charged = True
            record.settlement = 'now'
        self.invalidate_recordset(['folio_line_ids'])
        return moves

    def _charge_partner(self):
        """Who to invoice when the guest pays on the spot."""
        self.ensure_one()
        booking = self.booking_id
        if booking:
            return booking._get_invoice_partner()
        raise UserError(self.env._(
            "%(ref)s has no booking and no customer, so it cannot be "
            "invoiced. Link it to a booking or a contact first.",
            ref=self._charge_reference(),
        ))

    def action_settle(self):
        """Route to the right settlement based on the chosen method."""
        for record in self:
            if record.settlement == 'now':
                record.action_pay_now()
            else:
                record.action_charge_to_room()
        return True

    def action_view_invoice(self):
        self.ensure_one()
        if not self.invoice_id:
            raise UserError(self.env._("No invoice has been raised yet."))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': self.invoice_id.id,
            'view_mode': 'form',
        }

    def action_view_folio(self):
        self.ensure_one()
        if not self.folio_id:
            raise UserError(self.env._("This charge is not on a guest bill."))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hotel.folio',
            'res_id': self.folio_id.id,
            'view_mode': 'form',
        }
