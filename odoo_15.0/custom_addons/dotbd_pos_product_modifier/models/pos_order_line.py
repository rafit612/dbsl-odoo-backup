# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
from odoo import fields, models


class PosOrderLine(models.Model):
    _inherit = "pos.order.line"

    pos_modifier_line_id = fields.Many2one(
        "pos.modifier.line", string="POS Modifier", ondelete="set null",
        help="Set on add-on lines created from a product's modifier.")

    # Odoo 15/16/17: the UI value arrives through the orderline JSON and is
    # accepted by pos.order because the field exists on the model.
    # No _load_pos_data_fields hook here (that framework is 18+ only).
