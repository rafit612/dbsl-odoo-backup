# models/indication_master.py - Simple Indication Master for Many2many
from odoo import models, fields, api


class IndicationMaster(models.Model):
    _name = 'hospital.indication.master'
    _description = 'Treatment Indication Master'
    _rec_name = 'name'

    name = fields.Char(string="Indication Name", required=True)
    description = fields.Text(string="Description")
    active = fields.Boolean(string="Active", default=True)

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Enhanced search for indication names"""
        if args is None:
            args = []
        
        if name:
            domain = [('name', operator, name)]
            args = domain + args
        
        return super().name_search(name='', args=args, operator=operator, limit=limit)

    _name_unique = models.Constraint(
        'unique(name)',
        "Indication name must be unique!",
    )