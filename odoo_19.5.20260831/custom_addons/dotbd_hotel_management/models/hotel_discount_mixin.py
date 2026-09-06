# -*- coding: utf-8 -*-
from odoo import api, models


class HotelDiscountMixin(models.AbstractModel):
    """Enforces a per-user discount ceiling at write time.

    Why not an ``@api.constrains``: Odoo runs every constraint method through
    ``self.sudo()`` (``odoo/orm/models.py``, ``_validate_fields``), so inside a
    constraint the environment is *always* in superuser mode. Any check that
    asks "who is doing this, and are they allowed to?" is therefore unanswerable
    there — it silently passes for everybody, which is exactly how this rule was
    broken before.

    ``create`` and ``write``, by contrast, run in the caller's own environment,
    so the acting user is known. Range validation (0 to 100) stays in the
    constraints where it belongs, because that is data integrity rather than
    authority.

    Implementers list the fields to police in ``_hotel_discount_fields``.
    """

    _name = 'hotel.discount.mixin'
    _description = 'Hotel Discount Authority'

    @api.model
    def _hotel_discount_fields(self):
        """Field names on this model that represent a discount percentage."""
        return ('discount',)

    def _hotel_discount_is_exempt(self, field_name):
        """Whether a particular record's discount escapes the ceiling.

        A package entitlement is the hotel's own promise to the guest, not a
        giveaway by whoever happens to be at the till, so it is not policed.
        """
        self.ensure_one()
        return bool(self._fields.get('entitlement_id') and self.entitlement_id)

    @api.model_create_multi
    def create(self, vals_list):
        fields_to_check = self._hotel_discount_fields()
        Users = self.env['res.users']
        for vals in vals_list:
            for field_name in fields_to_check:
                value = vals.get(field_name)
                if value:
                    Users._check_hotel_discount(value)
        return super().create(vals_list)

    def write(self, vals):
        fields_to_check = [
            f for f in self._hotel_discount_fields() if f in vals
        ]
        if fields_to_check:
            Users = self.env['res.users']
            for field_name in fields_to_check:
                value = vals.get(field_name)
                if not value:
                    continue
                # Exempt records are checked one by one; the common case of a
                # plain discount is checked once for the whole batch.
                exempt = self.filtered(
                    lambda r, f=field_name: r._hotel_discount_is_exempt(f)
                )
                if len(exempt) != len(self):
                    Users._check_hotel_discount(value)
        return super().write(vals)
