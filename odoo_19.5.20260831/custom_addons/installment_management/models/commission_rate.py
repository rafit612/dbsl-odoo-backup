# -*- coding: utf-8 -*-

from odoo import models, fields


class CommissionRateProduct(models.Model):
    """Commission Rate based on Product"""
    _name = 'commission.rate.product'
    _description = 'Product Commission Rate'
    _order = 'sequence, product_id'

    sequence = fields.Integer(string='Sequence', default=10)
    product_id = fields.Many2one(
        'product.product',
        string='Product',
        required=True,
        help='Product for this commission rate'
    )
    commission_rate = fields.Float(
        string='Commission Rate (%)',
        required=True,
        help='Commission percentage for this product'
    )
    fixed_amount = fields.Monetary(
        string='Fixed Amount',
        currency_field='currency_id',
        help='Fixed commission amount (if not percentage-based)'
    )
    use_fixed = fields.Boolean(
        string='Use Fixed Amount',
        default=False,
        help='Use fixed amount instead of percentage'
    )
    active = fields.Boolean(string='Active', default=True)
    currency_id = fields.Many2one('res.currency', default=lambda self: self.env.company.currency_id)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)

    _product_company_uniq = models.Constraint(
        'UNIQUE(product_id, company_id)',
        'Product commission rate must be unique per company!',
    )


class CommissionRateCategory(models.Model):
    """Commission Rate based on Product Category"""
    _name = 'commission.rate.category'
    _description = 'Category Commission Rate'
    _order = 'sequence, categ_id'

    sequence = fields.Integer(string='Sequence', default=10)
    categ_id = fields.Many2one(
        'product.category',
        string='Product Category',
        required=True,
        help='Product category for this commission rate'
    )
    commission_rate = fields.Float(
        string='Commission Rate (%)',
        required=True,
        help='Commission percentage for this category'
    )
    active = fields.Boolean(string='Active', default=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)

    _categ_company_uniq = models.Constraint(
        'UNIQUE(categ_id, company_id)',
        'Category commission rate must be unique per company!',
    )
