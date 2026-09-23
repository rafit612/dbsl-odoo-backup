# -*- coding: utf-8 -*-

from odoo import models, fields, api


class DrugImporter(models.Model):
    _name = 'drug.importer'
    _description = 'Drug Importer'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'name'
    _rec_name = 'name'

    # Basic Information
    name = fields.Char(string='Importer Name', required=True, index=True)
    code = fields.Char(string='Importer Code')

    # Contact Information
    street = fields.Char(string='Street')
    street2 = fields.Char(string='Street 2')
    city = fields.Char(string='City')
    state_id = fields.Many2one('res.country.state', string='State')
    zip = fields.Char(string='ZIP Code')
    country_id = fields.Many2one('res.country', string='Country', default=lambda self: self.env.ref('base.bd'))

    phone = fields.Char(string='Phone')
    mobile = fields.Char(string='Mobile')
    email = fields.Char(string='Email')
    website = fields.Char(string='Website')

    # Business Information
    vat = fields.Char(string='VAT/TIN')
    license_number = fields.Char(string='Import License Number')
    license_expiry_date = fields.Date(string='License Expiry Date')

    # Status
    active = fields.Boolean(string='Active', default=True)
    is_license_valid = fields.Boolean(string='License Valid', compute='_compute_license_valid', store=True)

    # Relations
    imported_drug_ids = fields.One2many('imported.drug', 'importer_id', string='Imported Drugs')
    imported_drug_count = fields.Integer(string='Drug Count', compute='_compute_drug_count')

    # Notes
    notes = fields.Text(string='Notes')

    @api.depends('license_expiry_date')
    def _compute_license_valid(self):
        for record in self:
            if record.license_expiry_date:
                record.is_license_valid = record.license_expiry_date >= fields.Date.today()
            else:
                record.is_license_valid = True

    @api.depends('imported_drug_ids')
    def _compute_drug_count(self):
        for record in self:
            record.imported_drug_count = len(record.imported_drug_ids)

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        if not args:
            args = []
        if name:
            domain = ['|', ('name', operator, name), ('code', operator, name)]
            records = self.search(domain + args, limit=limit)
            return records.name_get()
        return super(DrugImporter, self).name_search(name, args, operator, limit)

    def action_view_imported_drugs(self):
        return {
            'name': 'Imported Drugs',
            'type': 'ir.actions.act_window',
            'res_model': 'imported.drug',
            'view_mode': 'list,form',
            'domain': [('importer_id', '=', self.id)],
            'context': {'default_importer_id': self.id},
        }