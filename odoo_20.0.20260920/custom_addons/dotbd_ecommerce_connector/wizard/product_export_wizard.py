# -*- coding: utf-8 -*-
"""One-off wizard: export the selected product(s) to a chosen shop.

A plain button on the product itself can't ask "which shop" the way a
sales-order confirmation dialog can't ask "which warehouse" without one —
this is exactly the kind of one-time user input a wizard exists for, not a
field to add to product.template.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ProductExportWizard(models.TransientModel):
    _name = 'dotbd.ecommerce.product.export.wizard'
    _description = 'Export Products to Shop'

    backend_id = fields.Many2one(
        'dotbd.ecommerce.backend', string='Shop', required=True,
        domain=[('platform', '=', 'woocommerce'), ('state', '=', 'connected')],
        default=lambda self: self._default_backend())
    status = fields.Selection([
        ('draft', 'Draft (review before publishing on the shop)'),
        ('publish', 'Publish immediately'),
    ], default='draft', required=True)
    product_ids = fields.Many2many(
        'product.template', string='Products',
        default=lambda self: self.env['product.template'].browse(
            self.env.context.get('active_ids', [])))
    variant_product_count = fields.Integer(compute='_compute_variant_product_count')

    @api.model
    def _default_backend(self):
        """The shop, when there is only one to choose from. Found in a live
        test: with an empty required Shop, Export silently did nothing."""
        shops = self.env['dotbd.ecommerce.backend'].search(
            [('platform', '=', 'woocommerce'), ('state', '=', 'connected')], limit=2)
        return shops if len(shops) == 1 else self.env['dotbd.ecommerce.backend']

    @api.depends('product_ids')
    def _compute_variant_product_count(self):
        for wizard in self:
            wizard.variant_product_count = len(
                wizard.product_ids.filtered('attribute_line_ids'))

    def action_export(self):
        self.ensure_one()
        if not self.product_ids:
            raise UserError(_('Select at least one product to export.'))
        for template in self.product_ids:
            self.backend_id._woo_export_product(template, status=self.status)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Export to Shop'),
                'message': _('%(count)s product(s) exported, variants included.',
                             count=len(self.product_ids)),
                'type': 'success',
                'sticky': False,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }
