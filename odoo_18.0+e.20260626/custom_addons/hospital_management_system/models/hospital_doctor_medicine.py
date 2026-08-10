from odoo import models, fields

class HospitalMedicineMaster(models.Model):
    _name = 'hospital.medicine.master'
    _description = 'Master List of Medicines'
    _sql_constraints = [
        ('name_unique', 'UNIQUE(name)', 'Medicine name must be unique!')
    ]

    name = fields.Char(string='Medicine Name', required=True)
