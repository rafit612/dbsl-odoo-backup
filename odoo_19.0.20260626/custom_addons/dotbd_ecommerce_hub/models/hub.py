# -*- coding: utf-8 -*-
"""One business, two shops: Odoo in the middle.

With both the WordPress and the Shopify connector installed, Odoo relays:

* a change made on Shopify (imported into Odoo) → to the WordPress shop;
* a change made on WordPress (imported into Odoo) → to the Shopify store;
* a change made in Odoo → to both (as each connector already does);
* stock: an order on either shop moves Odoo's stock, and each connector sends
  the new stock to its own shop.

Each relay can be switched off per company (Settings → Sales → Online
Shops). An echo guard keeps the shops from bouncing a change back and forth:
a write from a shop that changes nothing in Odoo (the echo of Odoo's own
update coming back as a webhook) is sent nowhere.
"""
from odoo import fields, models
from odoo.tools import float_compare

SHOPIFY = 'shopify_from_store'
WORDPRESS = 'ecommerce_from_shop'


class ResCompany(models.Model):
    _inherit = 'res.company'

    relay_shopify_to_wordpress = fields.Boolean(string='Shopify changes → WordPress', default=True)
    relay_wordpress_to_shopify = fields.Boolean(string='WordPress changes → Shopify', default=True)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    relay_shopify_to_wordpress = fields.Boolean(related='company_id.relay_shopify_to_wordpress', readonly=False)
    relay_wordpress_to_shopify = fields.Boolean(related='company_id.relay_wordpress_to_shopify', readonly=False)


class HubRelayMixin(models.AbstractModel):
    _name = 'dotbd.ecommerce.hub.relay'
    _description = 'Relay changes between the shops'

    def _hub_context(self, vals):
        """Context for a write: which shops must NOT hear about it."""
        ctx = self.env.context
        from_shopify, from_wordpress = ctx.get(SHOPIFY), ctx.get(WORDPRESS)
        if not (from_shopify or from_wordpress):
            return {}                                   # made in Odoo: both shops
        if not self._hub_changes(vals):
            return {SHOPIFY: True, WORDPRESS: True}     # an echo: nobody
        company = self.env.company
        extra = {}
        if from_shopify and not company.relay_shopify_to_wordpress:
            extra[WORDPRESS] = True
        if from_wordpress and not company.relay_wordpress_to_shopify:
            extra[SHOPIFY] = True
        return extra

    def _hub_changes(self, vals):
        """True when ``vals`` really changes one of these records."""
        for record in self:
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


class ProductTemplate(models.Model):
    _name = 'product.template'
    _inherit = ['product.template', 'dotbd.ecommerce.hub.relay']

    def write(self, vals):
        extra = self._hub_context(vals)
        return super(ProductTemplate, self.with_context(**extra) if extra else self).write(vals)


class ProductProduct(models.Model):
    _name = 'product.product'
    _inherit = ['product.product', 'dotbd.ecommerce.hub.relay']

    def write(self, vals):
        extra = self._hub_context(vals)
        return super(ProductProduct, self.with_context(**extra) if extra else self).write(vals)
