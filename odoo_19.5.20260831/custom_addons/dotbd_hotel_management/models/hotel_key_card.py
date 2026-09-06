# -*- coding: utf-8 -*-
"""Key card issuance.

What this does and does not do, plainly: it is the **record** of which card was
cut for which room, valid between which times, by whom, and whether it came
back. It does not talk to a door lock.

That split is deliberate rather than a shortcut. Every lock vendor — Onity,
Salto, Assa Abloy, Hune — encodes cards through their own Windows-only SDK or a
proprietary serial encoder, and there is no common protocol to write against.
Guessing at one would produce code that cannot be tested and will not work.

So the encoding step is a driver: an abstract hook with one implementation that
writes an encoder job file, which is how most front-office integrations
actually work in practice (the vendor's service watches a directory). Plugging
in a real SDK later means implementing ``_encode_card`` on a subclass and
nothing else changes.

The part that pays for itself immediately is the audit trail: requirement 21's
lost-key charge links straight to the card record, so "who had a card for 301
last Tuesday" has an answer.
"""
import json
import logging
import secrets

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class HotelKeyCard(models.Model):
    _name = 'hotel.key.card'
    _description = 'Room Key Card'
    _inherit = ['mail.thread']
    _order = 'issued_at desc, id desc'

    name = fields.Char(
        required=True, copy=False, readonly=True, index=True, default='New',
    )
    property_id = fields.Many2one(
        'hotel.property', required=True, index=True,
        default=lambda self: self.env['hotel.property'].search([], limit=1),
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    booking_id = fields.Many2one(
        'hotel.booking', index=True, tracking=True,
        domain="[('state', 'in', ('confirmed', 'checked_in'))]",
    )
    room_id = fields.Many2one(
        'hotel.room', required=True, index=True, tracking=True,
    )
    guest_id = fields.Many2one('hotel.booking.guest', string='Issued To')
    guest_name = fields.Char(compute='_compute_guest_name', store=True)

    card_number = fields.Char(
        readonly=True, copy=False, index=True,
        help="Physical identifier printed or written on the card, so a card "
             "handed in at the desk can be matched to its record.",
    )
    card_kind = fields.Selection(
        [
            ('guest', 'Guest'),
            ('duplicate', 'Duplicate for the same guest'),
            ('replacement', 'Replacement for a lost card'),
            ('staff', 'Staff'),
            ('master', 'Master'),
        ],
        default='guest', required=True, tracking=True,
    )

    valid_from = fields.Datetime(required=True, tracking=True)
    valid_until = fields.Datetime(
        required=True, tracking=True,
        help="Cards are cut to expire at checkout, so one left in a pocket "
             "stops working by itself.",
    )
    issued_at = fields.Datetime(readonly=True, copy=False)
    issued_by = fields.Many2one('res.users', readonly=True, copy=False)
    returned_at = fields.Datetime(readonly=True, copy=False)

    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('issued', 'Issued'),
            ('returned', 'Returned'),
            ('lost', 'Lost'),
            ('expired', 'Expired'),
            ('cancelled', 'Cancelled'),
        ],
        default='draft', required=True, tracking=True, index=True,
    )

    encoder_reference = fields.Char(
        readonly=True, copy=False,
        help="What the encoder driver reported back. For the file driver this "
             "is the job filename.",
    )
    lost_item_charge_id = fields.Many2one(
        'hotel.lost.item.charge', readonly=True, copy=False,
        string='Replacement Charge',
    )
    note = fields.Text()

    _card_number_unique = models.Constraint(
        'unique (property_id, card_number)',
        'That card number is already recorded for this property.',
    )
    _validity_ordered = models.Constraint(
        'CHECK (valid_until > valid_from)',
        'A card must expire after it becomes valid.',
    )

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', 'New') == 'New':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'hotel.key.card'
                ) or 'New'
        return super().create(vals_list)

    @api.depends('guest_id.name', 'booking_id.guest_name')
    def _compute_guest_name(self):
        for card in self:
            card.guest_name = card.guest_id.name or card.booking_id.guest_name

    @api.onchange('booking_id')
    def _onchange_booking_id(self):
        """Default the validity to the stay, which is what it should be."""
        for card in self:
            booking = card.booking_id
            if not booking:
                continue
            card.property_id = booking.property_id
            rooms = booking.room_ids
            if len(rooms) == 1:
                card.room_id = rooms
            card.valid_from = booking.actual_checkin or booking.arrival
            card.valid_until = booking.departure

    @api.onchange('room_id')
    def _onchange_room_id(self):
        for card in self:
            if card.room_id and not card.booking_id:
                card.booking_id = card.room_id.current_booking_id

    @api.constrains('room_id', 'booking_id')
    def _check_room_on_booking(self):
        for card in self:
            if (card.booking_id and card.room_id
                    and card.room_id not in card.booking_id.room_ids):
                raise ValidationError(self.env._(
                    "Room %(room)s is not part of booking %(ref)s.",
                    room=card.room_id.name, ref=card.booking_id.name,
                ))

    # ------------------------------------------------------------------
    # Workflow
    # ------------------------------------------------------------------
    def action_issue(self):
        """Cut the card: assign a number, ask the driver to encode, record it."""
        for card in self:
            if card.state != 'draft':
                raise UserError(self.env._(
                    "%(name)s has already been issued.", name=card.name,
                ))
            if not card.card_number:
                card.card_number = card._next_card_number()
            reference = card._encode_card()
            card.write({
                'state': 'issued',
                'issued_at': fields.Datetime.now(),
                'issued_by': self.env.uid,
                'encoder_reference': reference,
            })
            card.message_post(body=self.env._(
                "Card %(number)s issued for room %(room)s, valid until "
                "%(until)s.",
                number=card.card_number, room=card.room_id.name,
                until=card.valid_until,
            ))
        return True

    def action_return(self):
        for card in self:
            if card.state != 'issued':
                raise UserError(self.env._(
                    "Only an issued card can be handed back."
                ))
        self.write({
            'state': 'returned', 'returned_at': fields.Datetime.now(),
        })
        return True

    def action_mark_lost(self):
        """Record the loss and raise the replacement charge (requirement 21)."""
        Charge = self.env['hotel.lost.item.charge']
        product = self.env.ref(
            'dotbd_hotel_management.product_hotel_key_card',
            raise_if_not_found=False,
        )
        for card in self:
            if card.state not in ('issued', 'draft'):
                raise UserError(self.env._(
                    "%(name)s is %(state)s and cannot be reported lost.",
                    name=card.name, state=card.state,
                ))
            card.state = 'lost'
            if not product:
                card.message_post(body=self.env._(
                    "Reported lost. No key card product is configured, so no "
                    "charge was raised."
                ))
                continue
            charge = Charge.create({
                'property_id': card.property_id.id,
                'booking_id': card.booking_id.id,
                'room_id': card.room_id.id,
                'guest_id': card.guest_id.id,
                'product_id': product.id,
                'reason': 'lost',
                'quantity': 1.0,
                'description': self.env._(
                    "Key card %(number)s issued for room %(room)s was "
                    "reported lost.",
                    number=card.card_number or card.name,
                    room=card.room_id.name,
                ),
            })
            card.lost_item_charge_id = charge
            card.message_post(body=self.env._(
                "Reported lost. Replacement charge %(ref)s raised.",
                ref=charge.name,
            ))
        return True

    def action_cancel(self):
        self.filtered(lambda c: c.state == 'draft').write({'state': 'cancelled'})
        return True

    def action_open_charge(self):
        self.ensure_one()
        if not self.lost_item_charge_id:
            raise UserError(self.env._("No replacement charge was raised."))
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'hotel.lost.item.charge',
            'res_id': self.lost_item_charge_id.id,
            'view_mode': 'form',
        }

    # ------------------------------------------------------------------
    # Encoding
    # ------------------------------------------------------------------
    def _next_card_number(self):
        """A short, unguessable identifier.

        Not sequential on purpose: a guest who can read their own card number
        should not be able to infer anybody else's.
        """
        self.ensure_one()
        for _attempt in range(10):
            candidate = secrets.token_hex(4).upper()
            if not self.sudo().search_count([
                ('property_id', '=', self.property_id.id),
                ('card_number', '=', candidate),
            ]):
                return candidate
        raise UserError(self.env._(
            "Could not allocate a free card number. Try again."
        ))

    def _encode_card(self):
        """Hand the card to the door-lock system.

        The default writes an encoder job as a chatter attachment rather than
        touching hardware, because no two lock vendors share a protocol and a
        guessed one would be untestable. A site with a real encoder overrides
        this method and returns whatever reference its SDK gives back.

        :return: a reference string stored on the card for traceability
        """
        self.ensure_one()
        payload = self._encoder_payload()
        attachment = self.env['ir.attachment'].create({
            'name': f'encoder-{self.name.replace("/", "-")}.json',
            'res_model': self._name,
            'res_id': self.id,
            'mimetype': 'application/json',
            'raw': payload.encode('utf-8'),
        })
        _logger.info(
            "Key card %s prepared for room %s (no encoder driver configured; "
            "job written as attachment %s)",
            self.card_number, self.room_id.name, attachment.id,
        )
        return attachment.name

    def _encoder_payload(self):
        """The job a lock vendor's encoder service would consume."""
        self.ensure_one()
        return json.dumps({
            'card_number': self.card_number,
            'card_kind': self.card_kind,
            'property': self.property_id.code or self.property_id.name,
            'room': self.room_id.name,
            'guest': self.guest_name or '',
            'valid_from': (
                self.valid_from.isoformat() if self.valid_from else None
            ),
            'valid_until': (
                self.valid_until.isoformat() if self.valid_until else None
            ),
            'reference': self.name,
        }, indent=2)

    # ------------------------------------------------------------------
    # Cron
    # ------------------------------------------------------------------
    @api.model
    def _cron_expire_cards(self):
        """Mark cards expired once their window has passed.

        The lock enforces the expiry itself; this only keeps the register
        honest, so "which cards are live for room 301" has a truthful answer.
        """
        now = fields.Datetime.now()
        stale = self.search([
            ('state', '=', 'issued'),
            ('valid_until', '<', now),
        ])
        stale.write({'state': 'expired'})
        return True
