# -*- coding: utf-8 -*-
"""Selling on WooCommerce and Shopify from one Odoo.

With both the WooCommerce Connector and the Shopify Connector installed, Odoo sits
between the shops: a product changed in Odoo goes to both, a change made on one shop
comes into Odoo and goes on to the other. Each connector decides for its own shops:
it takes a change that came from the OTHER platform only when its switch is on
(Settings -> Sales) and only when the change really changes something in Odoo, so an
echo of Odoo's own update never bounces between the shops. The two connectors do not
import each other: they only share the context keys below.
"""
from odoo import fields, models
from odoo.tools import float_compare

KEYS = {'wordpress': 'ecommerce_from_shop', 'shopify': 'shopify_from_store'}


def really_changes(records, vals):
    """True when ``vals`` changes one of ``records``."""
    for record in records:
        for name, value in vals.items():
            field = record._fields.get(name)
            if field is None or field.compute and not field.inverse and not field.store:
                continue
            current = record[name]
            if field.type in ('one2many', 'many2many'):
                if isinstance(value, list) and len(value) == 1 and value[0][0] == 6 \
                        and set(value[0][2]) == set(current.ids):
                    continue
                if isinstance(value, list) and value and all(c[0] == 4 and c[1] in current.ids for c in value):
                    continue
                return True
            if field.type == 'many2one':
                if (value or False) != (current.id or False):
                    return True
            elif field.type in ('float', 'monetary'):
                if float_compare(value or 0.0, current or 0.0, precision_digits=6):
                    return True
            elif field.type == 'html':
                if str(value or '') != str(current or ''):
                    return True
            elif field.type == 'binary':
                if (value or False) != (current or False) and (value or b'') != (current or b''):
                    return True
            elif (value or False) != (current or False):
                return True
    return False


def relay_context(records, vals, own, other, allowed):
    """Extra context for a write: ``{own key: True}`` keeps this connector's shops
    out of a change that came from the other platform and must not go on."""
    ctx = records.env.context
    if not ctx.get(KEYS[other]) or ctx.get(KEYS[own]):
        return {}
    if not allowed or not really_changes(records, vals):
        return {KEYS[own]: True}
    return {}


class ResCompany(models.Model):
    _inherit = 'res.company'

    relay_wordpress_to_shopify = fields.Boolean(string='Apply changes made on WooCommerce', default=True,
        help='With the WooCommerce Connector also installed: a product changed on WooCommerce is updated on your Shopify stores too, through Odoo.')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    relay_wordpress_to_shopify = fields.Boolean(related='company_id.relay_wordpress_to_shopify', readonly=False)


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def write(self, vals):
        extra = relay_context(self, vals, 'shopify', 'wordpress', self.env.company.relay_wordpress_to_shopify)
        return super(ProductTemplate, self.with_context(**extra) if extra else self).write(vals)


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def write(self, vals):
        extra = relay_context(self, vals, 'shopify', 'wordpress', self.env.company.relay_wordpress_to_shopify)
        return super(ProductProduct, self.with_context(**extra) if extra else self).write(vals)
