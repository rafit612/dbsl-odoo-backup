from odoo import models, fields

class HospitalMedicineMaster(models.Model):
    _name = 'hospital.medicine.master'
    _description = 'Master List of Medicines'
    _name_unique = models.Constraint(
        'UNIQUE(name)',
        'Medicine name must be unique!',
    )

    name = fields.Char(string='Medicine Name', required=True)
