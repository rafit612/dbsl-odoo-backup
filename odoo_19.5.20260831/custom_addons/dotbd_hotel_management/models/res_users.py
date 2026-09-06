# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import ValidationError


class ResUsers(models.Model):
    _inherit = 'res.users'

    hotel_property_ids = fields.Many2many(
        'hotel.property', string='Hotel Properties',
        help="Properties this user works at. Leave empty for access to all of "
             "them.",
    )
    hotel_max_discount_percent = fields.Float(
        string='Maximum Discount %', default=0.0,
        help="The largest discount this user may give on a room, a folio "
             "charge or a service. Zero means they cannot discount at all. "
             "Managers and administrators are not limited.",
    )

    @api.constrains('hotel_max_discount_percent')
    def _check_hotel_max_discount(self):
        for user in self:
            if not 0.0 <= user.hotel_max_discount_percent <= 100.0:
                raise ValidationError(self.env._(
                    "A discount ceiling must be between 0 and 100 percent."
                ))

    @api.model
    def _check_hotel_discount(self, discount):
        """Refuse a discount above the current user's ceiling.

        Called from every model that carries a discount, so the rule cannot be
        sidestepped by discounting a laundry line instead of a room. Managers
        are exempt, because someone has to be able to make the call, and the
        chatter records who did.

        Deliberately an ``@api.model`` method rather than one called on a user
        record. ``env.user`` hands back the record in superuser mode, so a
        ``self.env.su`` test inside such a method is always true and would
        silently exempt everybody.
        """
        if not discount or discount <= 0:
            return True
        # A superuser context (cron, website controller, closing a POS order)
        # is the system carrying out a decision, not a person giving a
        # discount, so it is not policed here.
        if self.env.su or self.env.uid == SUPERUSER_ID:
            return True
        user = self.env.user
        if user.has_group('dotbd_hotel_management.group_hotel_manager'):
            return True
        ceiling = user.hotel_max_discount_percent or 0.0
        if discount > ceiling:
            raise ValidationError(self.env._(
                "You may give at most %(ceiling)s%% discount, but %(asked)s%% "
                "was entered. Ask a manager to approve it, or have your "
                "ceiling raised.",
                ceiling=ceiling, asked=discount,
            ))
        return True
