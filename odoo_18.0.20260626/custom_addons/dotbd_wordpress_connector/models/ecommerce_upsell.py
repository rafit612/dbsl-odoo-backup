# -*- coding: utf-8 -*-
"""Upsell and cross-sell offers, made in Odoo.

WooCommerce shows two kinds of product offers without any plugin:

* **Upsells** — "You may also like…" on the product page: a better or
  bigger product instead of, or as well as, this one.
* **Cross-sells** — "You may be interested in…" in the cart: products that
  go with what is already in it.

Both are set on the product in Odoo (Shop Offers tab) and sent to the shop
with the product, both ways: offers set in WordPress come into Odoo with the
product import. An order line bought from an offer is marked Upsell or
Cross-sell (its product is an offer of another product in the same order),
so Sales by Shop can show the revenue the offers bring.
"""
from odoo import _, api, fields, models

OFFER_FIELDS = {'upsell_ids': 'ecommerce_upsell_ids', 'cross_sell_ids': 'ecommerce_cross_sell_ids'}
PENDING_KEY = 'dotbd_ecommerce_offer_links'


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    ecommerce_upsell_ids = fields.Many2many(
        'product.template', 'dotbd_ecommerce_upsell_rel', 'template_id', 'offer_id',
        string='Upsells', domain="[('id', '!=', id), ('sale_ok', '=', True)]",
        help="Offered on this product's page on the shop (\"You may also like…\"): "
             "a better or bigger product.")
    ecommerce_cross_sell_ids = fields.Many2many(
        'product.template', 'dotbd_ecommerce_cross_sell_rel', 'template_id', 'offer_id',
        string='Cross-sells', domain="[('id', '!=', id), ('sale_ok', '=', True)]",
        help="Offered in the cart on the shop (\"You may be interested in…\") when "
             "this product is in it: products that go with it.")


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    ecommerce_offer_type = fields.Selection(
        [('upsell', 'Upsell'), ('cross_sell', 'Cross-sell')], string='Shop Offer',
        readonly=True, copy=False,
        help="Bought from an offer: this product is an upsell or cross-sell of "
             "another product in the same shop order.")


class EcommerceBackend(models.Model):
    _inherit = 'dotbd.ecommerce.backend'

    # ------------------------------------------------------- Odoo -> shop --
    def _woo_export_payload(self, template, status=None, client=None):
        payload = super()._woo_export_payload(template, status=status, client=client)
        for remote_key, field in OFFER_FIELDS.items():
            payload[remote_key] = self._woo_offer_external_ids(template[field])
        return payload

    def _woo_offer_external_ids(self, templates):
        """Shop ids of the offered products that are on this shop; one not on
        it yet is left out (it goes with the product's next update)."""
        if not templates:
            return []
        bindings = self.env['dotbd.ecommerce.binding'].search([
            ('backend_id', '=', self.id), ('model_name', '=', 'product.template'),
            ('res_id', 'in', templates.ids)])
        order = {tid: i for i, tid in enumerate(templates.ids)}
        return [int(b.external_id) for b in sorted(bindings, key=lambda b: order[b.res_id])]

    # ------------------------------------------------------- shop -> Odoo --
    def _woo_import_product_record(self, remote, client=None):
        result = super()._woo_import_product_record(remote, client=client)
        if result and result[0] in ('created', 'updated') and any(k in remote for k in OFFER_FIELDS):
            template = self.env['dotbd.ecommerce.binding'].with_context(active_test=False).find_odoo_record(
                self, 'product.template', remote['id'])
            if template:
                self._woo_link_offers(template, remote)
        return result

    def _woo_link_offers(self, template, remote, link_later=True):
        """The shop's upsell / cross-sell ids → the bound Odoo products. An
        offered product not imported yet (a bulk import goes in the shop's
        order) is linked once the whole import is done, before commit."""
        binding_model = self.env['dotbd.ecommerce.binding'].with_context(active_test=False)
        values, missing = {}, False
        for remote_key, field in OFFER_FIELDS.items():
            if remote_key not in remote:
                continue
            offers = self.env['product.template']
            for external_id in remote.get(remote_key) or []:
                offer = binding_model.find_odoo_record(self, 'product.template', external_id)
                offers |= offer
                missing = missing or not offer
            offers -= template
            if offers != template[field]:
                values[field] = [fields.Command.set(offers.ids)]
        if values:
            template.with_context(ecommerce_from_shop=True).write(values)
        if missing and link_later:
            precommit = self.env.cr.precommit
            pending = precommit.data.setdefault(PENDING_KEY, {})
            if not pending:
                precommit.add(self._woo_link_pending_offers)
            pending[(self.id, template.id)] = {k: remote.get(k) for k in OFFER_FIELDS if k in remote}

    def _woo_link_pending_offers(self):
        pending = self.env.cr.precommit.data.pop(PENDING_KEY, {})
        for (backend_id, template_id), remote in pending.items():
            backend = self.browse(backend_id).exists()
            template = self.env['product.template'].with_context(active_test=False).browse(template_id).exists()
            if backend and template:
                backend._woo_link_offers(template, remote, link_later=False)

    # -------------------------------------------------- orders: offer lines --
    def _woo_import_order_record(self, remote):
        outcome = super()._woo_import_order_record(remote)
        if outcome in ('created', 'updated'):
            order = self.env['dotbd.ecommerce.binding'].find_odoo_record(self, 'sale.order', remote['id'])
            if order:
                self._woo_mark_offer_lines(order)
        return outcome

    @api.model
    def _woo_mark_offer_lines(self, order):
        """A line is an upsell / cross-sell when its product is one of the
        offers of another product in the same order."""
        lines = order.order_line.filtered(lambda l: l.product_id and not l.display_type)
        for line in lines:
            template = line.product_id.product_tmpl_id
            others = (lines - line).product_id.product_tmpl_id - template
            offer = False
            if template in others.ecommerce_upsell_ids:
                offer = 'upsell'
            elif template in others.ecommerce_cross_sell_ids:
                offer = 'cross_sell'
            if line.ecommerce_offer_type != offer:
                line.ecommerce_offer_type = offer

    def action_view_offer_sales(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'dotbd_wordpress_connector.action_ecommerce_offer_report')
        action['domain'] = [('ecommerce_backend_id', '=', self.id), ('ecommerce_offer_type', '!=', False),
                            ('state', '=', 'sale')]
        action['display_name'] = _('Offer Sales: %s', self.name)
        return action
