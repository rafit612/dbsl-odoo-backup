# models/medicine_master_simple.py - Simple Medicine Master for Many2many
from odoo import models, fields, api


class MedicineMasterSimple(models.Model):
    _name = 'hospital.medicine.master.simple'
    _description = 'Simple Medicine Master'
    _rec_name = 'name'

    name = fields.Char(string="Medicine Name", required=True)
    description = fields.Text(string="Description")
    active = fields.Boolean(string="Active", default=True)

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        """Enhanced search for medicine names"""
        if args is None:
            args = []
        
        if name:
            domain = [('name', operator, name)]
            args = domain + args
        
        return super().name_search(name='', args=args, operator=operator, limit=limit)

    _name_unique = models.Constraint(
        'unique(name)',
        "Medicine name must be unique!",
    )