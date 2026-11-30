# -*- coding: utf-8 -*-
"""One row per sync run (import, export, setup step): what ran, how many
records, and the error if it failed."""
from odoo import fields, models


class ShopifyLog(models.Model):
    _name = 'dotbd.shopify.log'
    _description = 'Shopify Sync Log'
    _order = 'id desc'

    store_id = fields.Many2one('dotbd.shopify.store', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True)
    operation = fields.Selection([
        ('connection', 'Connection'),
        ('product', 'Products'),
        ('customer', 'Customers'),
        ('order', 'Orders'),
        ('webhook', 'Webhooks'),
        ('setup', 'Automatic setup'),
        ('stock', 'Stock'),
        ('other', 'Other'),
    ], required=True)
    state = fields.Selection([('running', 'Running'), ('done', 'Done'), ('failed', 'Failed')],
                             default='running', required=True)
    date_start = fields.Datetime(default=fields.Datetime.now)
    date_end = fields.Datetime()
    record_count = fields.Integer(string='Read')
    created_count = fields.Integer(string='Created')
    updated_count = fields.Integer(string='Updated')
    skipped_count = fields.Integer(string='Skipped')
    message = fields.Text()
