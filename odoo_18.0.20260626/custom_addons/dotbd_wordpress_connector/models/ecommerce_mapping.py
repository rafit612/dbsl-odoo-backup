# -*- coding: utf-8 -*-
"""Per-shop mapping tables that need no extra Odoo app:

* metadata — a WooCommerce ``meta_data`` key (custom field written by any
  WordPress plugin) ⇄ an Odoo field, for products, customers and orders;
* customer roles — a WordPress user role (customer, wholesale_customer, …) →
  the Odoo pricelist the customer and their orders get.
"""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

META_MODELS = {
    'product': 'product.template',
    'customer': 'res.partner',
    'order': 'sale.order',
}
# Field types a plain meta value can be written into, and back.
META_FIELD_TYPES = ('char', 'text', 'html', 'integer', 'float', 'monetary', 'boolean', 'selection', 'date')


class EcommerceMetaMap(models.Model):
    _name = 'dotbd.ecommerce.meta.map'
    _description = 'E-commerce Metadata Mapping'
    _order = 'backend_id, applies_to, meta_key'

    backend_id = fields.Many2one('dotbd.ecommerce.backend', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='backend_id.company_id', store=True)
    applies_to = fields.Selection([
        ('product', 'Product'), ('customer', 'Customer'), ('order', 'Order'),
    ], required=True, default='product')
    meta_key = fields.Char(
        string='Shop Meta Key', required=True,
        help="Key in the shop record's meta_data, e.g. _gtin or billing_vat.")
    model_name = fields.Char(compute='_compute_model_name')
    field_id = fields.Many2one(
        'ir.model.fields', string='Odoo Field', required=True, ondelete='cascade',
        # Any writable field, stored or not: product.template's Barcode is a
        # related field (stored on the variant) and must be mappable.
        domain="[('model', '=', model_name), ('ttype', 'in', %s), "
               "('readonly', '=', False)]" % (list(META_FIELD_TYPES),))
    direction = fields.Selection([
        ('import', 'Shop → Odoo'), ('export', 'Odoo → Shop'), ('both', 'Both ways'),
    ], required=True, default='import',
        help="Odoo → Shop applies to products, the only records Odoo sends.")

    _sql_constraints = [
        ('key_uniq', 'unique(backend_id, applies_to, meta_key)',
         'This meta key is already mapped for this shop.'),
    ]

    @api.depends('applies_to')
    def _compute_model_name(self):
        for line in self:
            line.model_name = META_MODELS.get(line.applies_to)

    @api.constrains('field_id', 'applies_to')
    def _check_field_model(self):
        for line in self:
            if line.field_id.model != META_MODELS[line.applies_to]:
                raise ValidationError(_('The field must belong to %s.', META_MODELS[line.applies_to]))

    # ---------------------------------------------------------- converting --
    def _to_odoo(self, value):
        """A meta value (string, number, bool) → a value for the Odoo field."""
        self.ensure_one()
        ttype = self.field_id.ttype
        if value in (None, ''):
            return False if ttype != 'boolean' else False
        if ttype == 'boolean':
            return str(value).strip().lower() in ('1', 'yes', 'true', 'on')
        if ttype == 'integer':
            try:
                return int(float(value))
            except (TypeError, ValueError):
                return 0
        if ttype in ('float', 'monetary'):
            try:
                return float(value)
            except (TypeError, ValueError):
                return 0.0
        if ttype == 'date':
            return fields.Date.to_date(str(value)[:10])
        if ttype == 'selection':
            keys = dict(self.env[self.field_id.model]._fields[self.field_id.name]._description_selection(self.env))
            return value if value in keys else False
        return value if isinstance(value, str) else str(value)

    @staticmethod
    def _to_shop(value):
        if value is False or value is None:
            return ''
        if isinstance(value, bool):
            return 'yes' if value else 'no'
        return fields.Date.to_string(value) if hasattr(value, 'isoformat') and not isinstance(value, str) else value


class EcommerceRolePricelist(models.Model):
    _name = 'dotbd.ecommerce.role.pricelist'
    _description = 'E-commerce Customer Role Pricelist'
    _order = 'backend_id, role'

    backend_id = fields.Many2one('dotbd.ecommerce.backend', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='backend_id.company_id', store=True)
    role = fields.Char(
        string='WordPress Role', required=True,
        help="The customer's WordPress role as WooCommerce reports it: customer, "
             "subscriber, wholesale_customer (from a wholesale plugin), …")
    pricelist_id = fields.Many2one('product.pricelist', string='Pricelist', required=True)

    _sql_constraints = [
        ('role_uniq', 'unique(backend_id, role)',
         'This role is already mapped for this shop.'),
    ]
