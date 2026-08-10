# FILE: models/skin_concern.py
# LOCATION: hospital_management_system/models/skin_concern.py

from odoo import models, fields, api


class SkinConcern(models.Model):
    _name = 'skin.concern'
    _description = 'Skin Concerns Master Data'
    _order = 'name'

    name = fields.Char(string="Concern Name", required=True)
    description = fields.Text(string="Description")
    category = fields.Selection([
        ('aging', 'Aging Related'),
        ('pigmentation', 'Pigmentation'),
        ('acne', 'Acne Related'),
        ('texture', 'Skin Texture'),
        ('sensitivity', 'Sensitivity'),
        ('vascular', 'Vascular Issues'),
        ('other', 'Other')
    ], string="Category")

    active = fields.Boolean(string="Active", default=True)

    # Prevent duplicate concerns
    _name_unique = models.Constraint(
        'UNIQUE(name)',
        'Skin concern name must be unique!',
    )

    def name_get(self):
        """Custom display name"""
        result = []
        for record in self:
            result.append((record.id, record.name))
        return result