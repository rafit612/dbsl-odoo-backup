# -*- coding: utf-8 -*-
from odoo import fields, models


class DocumentTag(models.Model):
    _name = 'document.tag'
    _description = 'Document Tag'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    color = fields.Integer(string='Color', default=1)
    active = fields.Boolean(default=True)

    _name_uniq = models.Constraint(
        'unique (name)',
        "Tag name already exists!",
    )
