# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class StoreInformation(models.Model):
    _name = 'store.information'
    _description = 'Store Information Management'
    _order = 'is_active desc, name'
    _rec_name = 'name'

    # Basic Information
    name = fields.Char(string='Store Name', required=True)
    code = fields.Char(string='Store Code', help="Unique code for this store")
    is_active = fields.Boolean(string='Active Store', default=False,
                              help="Only one store can be active at a time")

    # Contact Information
    mobile = fields.Char(string='Mobile Number', required=True)
    phone = fields.Char(string='Phone Number')
    email = fields.Char(string='Email Address')

    # Address Information
    address = fields.Text(string='Store Address', required=True)
    city = fields.Char(string='City', required=True)
    state_id = fields.Many2one('res.country.state', string='State/Division')
    zip_code = fields.Char(string='ZIP/Postal Code')
    country_id = fields.Many2one('res.country', string='Country', default=lambda self: self.env.ref('base.bd'))

    # Business Information
    store_type = fields.Selection([
        ('main', 'Main Store'),
        ('branch', 'Branch Store'),
        ('warehouse', 'Warehouse'),
        ('pickup_point', 'Pickup Point'),
    ], string='Store Type', default='main')

    # Operating Information
    operating_hours = fields.Text(string='Operating Hours',
                                 placeholder="e.g., Monday-Friday: 9:00 AM - 6:00 PM\nSaturday: 9:00 AM - 2:00 PM")
    manager_name = fields.Char(string='Store Manager')
    manager_phone = fields.Char(string='Manager Phone')

    # System Information
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    create_date = fields.Datetime(string='Created On', readonly=True)
    active = fields.Boolean(string='Archive', default=True,
                           help="Uncheck to archive this store (different from Active Store)")

    # Courier Integration
    steadfast_store_id = fields.Integer(string='Steadfast Store ID')
    pathao_store_id = fields.Integer(string='Pathao Store ID')
    redx_store_id = fields.Integer(string='RedX Store ID')

    # Statistics
    total_orders = fields.Integer(string='Total Orders', compute='_compute_statistics', store=True)
    monthly_orders = fields.Integer(string='This Month Orders', compute='_compute_statistics', store=True)

    @api.depends('name')
    def _compute_statistics(self):
        for record in self:
            # Count orders using this store (future implementation)
            record.total_orders = 0
            record.monthly_orders = 0

    @api.constrains('is_active')
    def _check_active_store(self):
        """Ensure only one store is active at a time"""
        if self.is_active:
            other_active = self.search([
                ('is_active', '=', True),
                ('id', '!=', self.id)
            ])
            if other_active:
                raise ValidationError(_("Only one store can be active at a time. Please deactivate other stores first."))

    def action_set_active(self):
        """Set this store as active"""
        # Deactivate all other stores
        all_stores = self.search([('id', '!=', self.id)])
        all_stores.write({'is_active': False})

        # Activate this store
        self.write({'is_active': True})

        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    def action_deactivate(self):
        """Deactivate this store"""
        self.write({'is_active': False})
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    @api.model
    def get_active_store(self):
        """Get the currently active store"""
        return self.search([('is_active', '=', True)], limit=1)

    @api.model
    def create(self, vals_list):
        """Override create to handle active store logic"""
        # Handle both single dict and list of dicts
        if isinstance(vals_list, dict):
            vals_list = [vals_list]

        for vals in vals_list:
            # If this is the first store, make it active by default
            existing_stores = self.search([])
            if not existing_stores and vals.get('is_active') != False:
                vals['is_active'] = True

            # Generate store code if not provided
            if not vals.get('code'):
                vals['code'] = self._generate_store_code(vals.get('name', 'Store'))

        return super().create(vals_list)

    def _generate_store_code(self, name):
        """Generate unique store code"""
        if not name:
            name = 'STORE'

        # Take first 3 characters of name
        code_base = ''.join(name.split()[:2])[:6].upper()

        # Add number if code exists
        counter = 1
        code = code_base
        while self.search([('code', '=', code)]):
            code = f"{code_base}{counter:02d}"
            counter += 1

        return code

    def name_get(self):
        """Custom name display"""
        result = []
        for record in self:
            name = record.name
            if record.is_active:
                name = f"🟢 {name} (Active)"
            elif not record.active:
                name = f"📦 {name} (Archived)"
            result.append((record.id, name))
        return result