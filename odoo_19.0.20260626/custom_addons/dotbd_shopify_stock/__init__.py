# -*- coding: utf-8 -*-
from . import models


def post_init_hook(env):
    """Products imported before Inventory was installed: those Shopify tracks
    become storable, so their stock can be counted and sent."""
    bindings = env['dotbd.shopify.binding'].search([('model_name', '=', 'product.product'),
                                                    ('inventory_tracked', '=', True)])
    templates = env['product.product'].browse(bindings.mapped('res_id')).exists().product_tmpl_id
    templates.filtered(lambda t: t.type == 'consu' and not t.is_storable).with_context(
        shopify_from_store=True).write({'is_storable': True})
