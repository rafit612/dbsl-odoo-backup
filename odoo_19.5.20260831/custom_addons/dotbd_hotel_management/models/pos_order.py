# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError


class PosOrder(models.Model):
    _inherit = 'pos.order'

    hotel_booking_id = fields.Many2one(
        'hotel.booking', string='Hotel Booking', index=True,
    )
    hotel_room_id = fields.Many2one('hotel.room', string='Room', index=True)
    hotel_guest_id = fields.Many2one(
        'hotel.booking.guest', string='Guest',
        help="Set when one member of the party is picking up the bill, which "
             "matters for a split bill.",
    )
    hotel_folio_id = fields.Many2one(
        'hotel.folio', string='Guest Bill', readonly=True,
    )
    hotel_charge_to_room = fields.Boolean(
        string='Charged to Room',
        help="The guest signed for this rather than paying at the till.",
    )
    hotel_room_number = fields.Char(
        related='hotel_room_id.name', store=True, string='Room Number',
        help="Stored so it can be printed on the kitchen ticket without a "
             "join, and searched in the back office.",
    )
    hotel_folio_line_ids = fields.One2many(
        'hotel.folio.line', 'source_id', string='Bill Charges',
        domain=[('source_model', '=', 'pos.order')], readonly=True,
    )

    # No _load_pos_data_fields override here on purpose.
    #
    # pos.load.mixin._load_data_relations treats an EMPTY field list as "send
    # every field" and a non-empty one as "send exactly these". Core's pos.order
    # returns [], so appending our names would have narrowed the payload to just
    # them — `lines` among the casualties — and the client then died building
    # its data graph. The hotel fields below are ordinary fields on pos.order,
    # so the "send everything" default already carries them.

    # ------------------------------------------------------------------
    # Charging to the room
    # ------------------------------------------------------------------
    def _post_to_hotel_folio(self):
        """Write the order onto the guest's folio instead of taking cash.

        Runs after the order is saved, so a failure here cannot lose the order
        itself. Each order line becomes a folio line, keeping the product, the
        quantity and any entitlement discount, and the folio line points back at
        the order so a queried item on the bill can be traced to the till.
        """
        # Elevated deliberately. A cashier at a restaurant till is a
        # point-of-sale user, not a front-desk user, and should not need hotel
        # write rights to close a signed-for order. The authorisation happened
        # when the shop was allowed to charge rooms and the order was
        # validated; this is the system carrying out that decision, so the
        # discount ceiling in res.users is bypassed here on purpose too.
        FolioLine = self.env['hotel.folio.line'].sudo()
        for order in self.sudo():
            if not order.hotel_charge_to_room or order.hotel_folio_id:
                continue
            booking = order.hotel_booking_id
            if not booking:
                raise UserError(self.env._(
                    "Order %(name)s is marked as charged to a room but has no "
                    "booking attached.", name=order.name,
                ))
            if not (order.config_id.hotel_property_id
                    and order.config_id.hotel_allow_room_charge):
                raise UserError(self.env._(
                    "%(shop)s is not allowed to charge orders to a room.",
                    shop=order.config_id.name,
                ))
            # A room charge must not also collect real money: charging the
            # guest's room AND ringing up cash or a card for the same order
            # would bill it twice — once now at the till, once again on the
            # folio at checkout. The "Charge to Room" payment method is a
            # Customer Account (pay_later) method precisely so the till's own
            # paid-in-full check is satisfied without any money changing
            # hands; any other method on this order means someone actually
            # paid, so this must not also post to the folio.
            real_payment = order.payment_ids.filtered(
                lambda p: p.payment_method_id.type != 'pay_later'
                and p.amount
            )
            if real_payment:
                raise UserError(self.env._(
                    "Order %(name)s took a real payment (%(method)s) and is "
                    "also marked as charged to the room — that would bill "
                    "the guest twice. Remove that payment and use the "
                    "Charge to Room payment method instead.",
                    name=order.name,
                    method=', '.join(real_payment.mapped('payment_method_id.name')),
                ))

            folio = booking.sudo()._ensure_folio()
            order.hotel_folio_id = folio

            vals_list = []
            for line in order.lines:
                vals_list.append({
                    'folio_id': folio.id,
                    'booking_id': booking.id,
                    'room_id': order.hotel_room_id.id,
                    'guest_id': order.hotel_guest_id.id,
                    'product_id': line.product_id.id,
                    'name': self.env._(
                        "%(product)s x %(qty)s (%(shop)s, %(ref)s)",
                        product=line.full_product_name or line.product_id.display_name,
                        qty=line.qty, shop=order.config_id.name, ref=order.name,
                    ),
                    'quantity': line.qty,
                    'price_unit': line.price_unit,
                    'discount': line.discount,
                    'tax_ids': [(6, 0, line.tax_ids.ids)],
                    'charge_type': order.config_id.hotel_charge_department,
                    'charge_date': (
                        order.date_order.date() if order.date_order
                        else fields.Date.context_today(order)
                    ),
                    'entitlement_id': line.hotel_entitlement_id.id,
                    'source_model': 'pos.order',
                    'source_id': order.id,
                    'payment_state': 'to_invoice',
                })
            if vals_list:
                FolioLine.create(vals_list)
            order.lines.sudo()._consume_hotel_entitlements()
        return True

    def _generate_order_invoice(self):
        """A room-charge order gets its invoice from the folio, not from here.

        Core raises an invoice on its own for any order paid with a
        Customer Account (pay_later) method — correct for an ordinary tab,
        but this order's charge is already destined for the guest's folio
        and its one real invoice at checkout. Letting both happen would
        invoice the same charge twice, under two different documents.
        Always called on a single order (``_process_saved_order`` itself
        starts with ``self.ensure_one()``), so a plain guard is enough —
        no need to juggle a subset before handing off to super, which would
        break super's own ``ensure_one()`` on an empty recordset.
        """
        self.ensure_one()
        if self.hotel_charge_to_room:
            return
        return super()._generate_order_invoice()

    @api.model
    def sync_from_ui(self, orders):
        """Post room charges after the client's orders have been saved."""
        result = super().sync_from_ui(orders)
        order_ids = [o['id'] for o in result.get('pos.order', []) if o.get('id')]
        if order_ids:
            saved = self.browse(order_ids).exists()
            saved.filtered('hotel_charge_to_room')._post_to_hotel_folio()
        return result

    # ------------------------------------------------------------------
    # Front-desk / till lookups
    # ------------------------------------------------------------------
    @api.model
    def hotel_search_guest(self, query, config_id):
        """Find a checked-in guest by room number, name or mobile.

        Exposed to the point of sale client. The three keys are what a guest
        actually offers at a till: their room number, their name, or the mobile
        they booked with.
        """
        config = self.env['pos.config'].browse(config_id)
        if not config.hotel_property_id:
            return []
        query = (query or '').strip()
        if not query:
            return []

        bookings = self.env['hotel.booking'].search([
            ('property_id', '=', config.hotel_property_id.id),
            ('state', '=', 'checked_in'),
            '|', '|', '|',
            ('room_ids.name', '=ilike', query),
            ('guest_mobile', '=ilike', f"%{query}%"),
            ('guest_name', 'ilike', query),
            ('guest_ids.mobile', '=ilike', f"%{query}%"),
        ], limit=20)

        return [
            {
                'booking_id': b.id,
                'booking_name': b.name,
                'guest_name': b.guest_name,
                'guest_mobile': b.guest_mobile,
                'room_ids': b.room_ids.ids,
                'room_names': b.room_names,
                'folio_id': b.folio_id.id,
                'balance_due': b.balance_due,
                'entitlements': [
                    {
                        'id': e.id,
                        'product_id': e.product_id.id,
                        'name': e.name,
                        'guest_name': e.guest_name,
                        'qty_remaining': e.qty_remaining,
                        'discount_percent': e.discount_percent,
                    }
                    for e in b.entitlement_ids.filtered(
                        lambda e: e.service_date == fields.Date.context_today(self)
                        and e.state in ('available', 'partially_used')
                    )
                ],
            }
            for b in bookings
        ]


class PosOrderLine(models.Model):
    _inherit = 'pos.order.line'

    hotel_entitlement_id = fields.Many2one(
        'hotel.entitlement', string='Entitlement', index=True,
        help="Set when this line was covered by a guest's package. The line is "
             "kept at a full discount rather than removed, so the receipt shows "
             "the guest what they received.",
    )

    @api.model
    def _load_pos_data_fields(self, config):
        """Ship the entitlement link to the till.

        Unlike ``pos.order``, core *does* return a field list for this model, so
        appending is correct here — it widens an already-restrictive list rather
        than narrowing an open one. The empty check keeps that true if core ever
        changes its mind.
        """
        fields_list = super()._load_pos_data_fields(config)
        if not fields_list or not config.hotel_property_id:
            return fields_list
        return fields_list + ['hotel_entitlement_id']

    def _consume_hotel_entitlements(self):
        """Decrement the entitlements this order used.

        Done once, server side, when the order is saved. Doing it in the client
        would let a reconnecting till hand out the same free breakfast twice.
        """
        for line in self:
            entitlement = line.hotel_entitlement_id
            if not entitlement:
                continue
            already = self.env['hotel.entitlement.consumption'].search_count([
                ('entitlement_id', '=', entitlement.id),
                ('source_model', '=', 'pos.order.line'),
                ('source_id', '=', line.id),
            ])
            if already:
                continue
            entitlement.consume(
                quantity=min(line.qty, entitlement.qty_remaining),
                source_model='pos.order.line',
                source_id=line.id,
                note=line.order_id.name,
            )
        return True
