# -*- coding: utf-8 -*-
from odoo import fields, models


class EcommerceShippingMap(models.Model):
    _name = 'dotbd.ecommerce.shipping.map'
    _description = 'E-commerce Shipping Method Mapping'
    _order = 'backend_id, zone_name, title'

    backend_id = fields.Many2one('dotbd.ecommerce.backend', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='backend_id.company_id', store=True)
    woo_method_id = fields.Char(string='Shop Method', required=True,
                                help="WooCommerce method id: flat_rate, free_shipping, local_pickup, …")
    woo_instance_id = fields.Char(string='Shop Instance', help="The method's instance in its zone.")
    zone_name = fields.Char(string='Shipping Zone')
    title = fields.Char()
    carrier_id = fields.Many2one('delivery.carrier', string='Odoo Carrier',
                                 domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]")

    _sql_constraints = [
        ('instance_uniq', 'unique(backend_id, woo_method_id, woo_instance_id)',
         'This shipping method instance is already mapped for this shop.'),
    ]
