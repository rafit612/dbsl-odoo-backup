# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class HotelKit(models.Model):
    """The set of consumables a room is stocked with before a guest arrives.

    One template serves two purposes: it is the housekeeping checklist a room
    attendant works through after a checkout, and it is the list of items that
    become chargeable if the guest takes more than the allowance.
    """

    _name = 'hotel.kit'
    _description = 'Room Kit'
    _order = 'name'

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    property_id = fields.Many2one(
        'hotel.property', index=True, ondelete='cascade',
        help="Leave empty to share this kit across every property.",
    )
    company_id = fields.Many2one(
        related='property_id.company_id', store=True, index=True,
    )
    item_ids = fields.One2many('hotel.kit.item', 'kit_id', string='Items')
    item_count = fields.Integer(compute='_compute_item_count')
    note = fields.Text(
        help="Extra instructions printed on the housekeeping sheet.",
    )

    @api.depends('item_ids')
    def _compute_item_count(self):
        for kit in self:
            kit.item_count = len(kit.item_ids)


class HotelKitItem(models.Model):
    _name = 'hotel.kit.item'
    _description = 'Room Kit Item'
    _order = 'kit_id, sequence, id'

    kit_id = fields.Many2one(
        'hotel.kit', required=True, index=True, ondelete='cascade',
    )
    sequence = fields.Integer(default=10)
    product_id = fields.Many2one(
        'product.product', required=True,
        help="Tissue box, mini shampoo, toothbrush, tea bag, coffee sachet and "
             "the like. Keeping them as products means stock movements and "
             "costing work normally.",
    )
    name = fields.Char(
        compute='_compute_name', store=True, readonly=False,
        help="Label shown on the checklist. Defaults to the product name.",
    )
    quantity = fields.Float(default=1.0, required=True)
    uom_id = fields.Many2one(related='product_id.uom_id', readonly=True)
    item_type = fields.Selection(
        [
            ('consumable', 'Consumable'),
            ('reusable', 'Reusable / Durable'),
        ],
        default='consumable', required=True,
        help="Consumable: taken by the guest and restocked each turnover — "
             "water, toiletries, tea bags. Reusable: fixed hotel property "
             "the attendant checks is present and in order, not restocked "
             "or billed by the piece — towels, kettle, hair dryer.",
    )
    is_mandatory = fields.Boolean(
        default=True,
        help="A mandatory item must be ticked before the room can be marked "
             "ready.",
    )
    charge_if_extra = fields.Boolean(
        string='Charge Beyond Allowance',
        help="Bill the guest when consumption exceeds the quantity above. "
             "Typical for minibar items, not for a toothbrush. Does not "
             "apply to a reusable item — a kettle is not billed 'per extra "
             "unit consumed'.",
    )

    @api.depends('product_id')
    def _compute_name(self):
        for item in self:
            if not item.name:
                item.name = item.product_id.display_name

    @api.constrains('quantity')
    def _check_quantity(self):
        if any(item.quantity <= 0 for item in self):
            raise ValidationError(self.env._(
                "A kit item quantity must be greater than zero."
            ))

    @api.constrains('item_type', 'charge_if_extra')
    def _check_reusable_not_charged(self):
        for item in self:
            if item.item_type == 'reusable' and item.charge_if_extra:
                raise ValidationError(self.env._(
                    "%(name)s is reusable — it cannot also be set to charge "
                    "beyond an allowance.", name=item.name,
                ))
