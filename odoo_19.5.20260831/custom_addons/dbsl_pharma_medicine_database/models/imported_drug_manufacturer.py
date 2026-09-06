# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import ValidationError


class ImportedDrugManufacturer(models.Model):
    _name = 'imported.drug.manufacturer'
    _description = 'Imported Drug Manufacturer'
    _rec_name = 'name'
    _order = 'name, country_name'

    # Basic Information
    name = fields.Char(string="Manufacturer Name", required=True, index=True)
    country_name = fields.Char(string="Country", required=True, index=True)
    full_name = fields.Char(string="Full Name", compute='_compute_full_name', store=True)

    # Additional Information
    address = fields.Text(string="Address")
    website = fields.Char(string="Website")
    notes = fields.Text(string="Notes")

    # Status
    is_active = fields.Boolean(string="Active", default=True)

    # Statistics
    total_imported_drugs = fields.Integer(string="Total Imported Drugs", compute='_compute_total_drugs', store=True)

    @api.depends('name', 'country_name')
    def _compute_full_name(self):
        for record in self:
            if record.name and record.country_name:
                record.full_name = f"{record.name}, {record.country_name}"
            else:
                record.full_name = record.name or ""

    @api.depends('name')
    def _compute_total_drugs(self):
        for record in self:
            record.total_imported_drugs = self.env['imported.drug'].search_count([
                ('manufacturer_id', '=', record.id)
            ])

    @api.constrains('name', 'country_name')
    def _check_duplicate_manufacturer(self):
        for record in self:
            domain = [
                ('name', '=', record.name),
                ('country_name', '=', record.country_name),
                ('id', '!=', record.id)
            ]
            existing = self.search(domain)
            if existing:
                raise ValidationError(f"Manufacturer '{record.name}' from '{record.country_name}' already exists!")

    def name_get(self):
        result = []
        for record in self:
            name = f"{record.name}"
            if record.country_name:
                name += f", {record.country_name}"
            result.append((record.id, name))
        return result

    @api.model
    def name_search(self, name='', args=None, operator='ilike', limit=100):
        if args is None:
            args = []

        if name:
            domain = ['|', ('name', operator, name), ('country_name', operator, name)]
            domain += args
            records = self.search(domain, limit=limit)
            return records.name_get()

        return super().name_search(name=name, args=args, operator=operator, limit=limit)