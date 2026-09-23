# -*- coding: utf-8 -*-

from odoo import models, fields, api


class ImportedDrug(models.Model):
    _name = 'imported.drug'
    _description = 'Registered Imported Drug'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'brand, generic'
    _rec_name = 'brand'

    # Basic Information
    sl_number = fields.Char(string='SL No', required=True, index=True)
    brand = fields.Char(string='Brand Name', required=True, index=True, tracking=True)
    generic = fields.Char(string='Generic Name', required=True, index=True, tracking=True)
    strength = fields.Char(string='Strength', required=True, tracking=True)
    dosage_form = fields.Char(string='Dosage Form', required=True, tracking=True)

    # Manufacturer and Importer
    manufacturer_id = fields.Many2one(
        'imported.drug.manufacturer',
        string='Manufacturer',
        required=True
    )
    importer_id = fields.Many2one(
        'drug.importer',
        string='Importer',
        required=True
    )

    # Registration Information
    dar_number = fields.Char(string='DAR Number', required=True, index=True)
    use_for = fields.Selection([
        ('human', 'Human'),
        ('veterinary', 'Veterinary')
    ], string='Use For', required=True, default='human')

    # Dates
    inclusion_date = fields.Date(string='Inclusion Date')
    valid_up_to_date = fields.Date(string='Valid Up To Date')

    # Status
    is_active = fields.Boolean(string='Active', default=True, compute='_compute_is_active', store=True)

    # Additional Information
    notes = fields.Text(string='Notes')

    @api.depends('valid_up_to_date')
    def _compute_is_active(self):
        for record in self:
            if record.valid_up_to_date:
                record.is_active = record.valid_up_to_date >= fields.Date.today()
            else:
                record.is_active = True

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        if not args:
            args = []
        if name:
            domain = ['|', '|', ('brand', operator, name), ('generic', operator, name), ('dar_number', operator, name)]
            records = self.search(domain + args, limit=limit)
            return records.name_get()
        return super(ImportedDrug, self).name_search(name, args, operator, limit)

    def name_get(self):
        result = []
        for record in self:
            name = f"{record.brand} ({record.generic})"
            result.append((record.id, name))
        return result