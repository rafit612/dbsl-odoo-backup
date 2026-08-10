from odoo import models, fields


class BangladeshDivision(models.Model):
    _name = 'bangladesh.division'
    _description = 'Bangladesh Division'

    name = fields.Char(string="Division Name", required=True)
    code = fields.Char(string="Division Code", required=True)
    latitude = fields.Float(string="Latitude", digits=(10, 7))
    longitude = fields.Float(string="Longitude", digits=(10, 7))

    _code_unique = models.Constraint(
        'unique(code)',
        'Division code must be unique!',
    )


class BangladeshDistrict(models.Model):
    _name = 'bangladesh.district'
    _description = 'Bangladesh District'

    name = fields.Char(string="District Name", required=True)
    code = fields.Char(string="District Code", required=True)
    division_id = fields.Many2one('bangladesh.division', string="Division", required=True)
    latitude = fields.Float(string="Latitude", digits=(10, 7))
    longitude = fields.Float(string="Longitude", digits=(10, 7))

    _code_unique = models.Constraint(
        'unique(code)',
        'District code must be unique!',
    )


class BangladeshThana(models.Model):
    _name = 'bangladesh.thana'
    _description = 'Bangladesh Thana/Upazila'

    name = fields.Char(string="Thana/Upazila Name", required=True)
    code = fields.Char(string="Thana Code")
    district_id = fields.Many2one('bangladesh.district', string="District", required=True)
    division_id = fields.Many2one('bangladesh.division', string="Division", related='district_id.division_id', store=True)
    latitude = fields.Float(string="Latitude", digits=(10, 7))
    longitude = fields.Float(string="Longitude", digits=(10, 7))

    _name_district_unique = models.Constraint(
        'unique(name, district_id)',
        'Thana name must be unique per district!',
    )