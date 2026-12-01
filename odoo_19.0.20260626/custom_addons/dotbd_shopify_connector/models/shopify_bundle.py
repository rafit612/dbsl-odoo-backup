# -*- coding: utf-8 -*-
"""Shopify bundles → Odoo kits.

A Shopify product made of other products (a bundle: ``bundleComponents``)
gets a Kit bill of materials in Odoo with the same components and
quantities. Odoo then computes the kit's stock from its components, and the
stock bridge sends Shopify what can really be put together.
"""
from odoo import Command, models

BUNDLE_QUERY = """query($id: ID!) { product(id: $id) { bundleComponents(first: 30) { nodes {
  quantity componentProduct { id } componentVariants(first: 1) { nodes { id } } } } } }"""


class ShopifyStore(models.Model):
    _inherit = 'dotbd.shopify.store'

    def _import_product_record(self, node):
        outcome = super()._import_product_record(node)
        if outcome in ('created', 'updated') and node.get('hasVariantsThatRequiresComponents'):
            template = self.env['dotbd.shopify.binding'].with_context(active_test=False).find(
                self, 'product.template', node['id'])
            if template:
                self._import_bundle(template, node['id'])
        return outcome

    def _import_bundle(self, template, product_gid):
        Binding = self.env['dotbd.shopify.binding']
        components = self._client().query(BUNDLE_QUERY, {'id': product_gid})['product']['bundleComponents']['nodes']
        lines = []
        for component in components:
            variant_gid = ((component.get('componentVariants') or {}).get('nodes') or [{}])[0].get('id')
            product = Binding.find(self, 'product.product', variant_gid) if variant_gid else None
            if not product and component.get('componentProduct'):
                self._import_products(ids=[component['componentProduct']['id']])
                product = Binding.find(self, 'product.product', variant_gid) if variant_gid else None
                if not product:
                    tmpl = Binding.find(self, 'product.template', component['componentProduct']['id'])
                    product = tmpl.product_variant_ids[:1] if tmpl else None
            if product:
                lines.append(Command.create({'product_id': product.id, 'product_qty': component.get('quantity') or 1}))
        if not lines:
            return
        Bom = self.env['mrp.bom']
        bom = Bom.search([('product_tmpl_id', '=', template.id), ('type', '=', 'phantom')], limit=1)
        if bom:
            bom.bom_line_ids = [Command.clear()] + lines
        else:
            Bom.create({'product_tmpl_id': template.id, 'type': 'phantom', 'product_qty': 1, 'bom_line_ids': lines,
                        'company_id': self.company_id.id})
