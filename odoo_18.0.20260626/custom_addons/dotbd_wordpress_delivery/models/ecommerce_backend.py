# -*- coding: utf-8 -*-
from odoo import _, fields, models

from odoo.addons.dotbd_wordpress_connector.models.ecommerce_backend import in_shop_company


class EcommerceBackend(models.Model):
    _inherit = 'dotbd.ecommerce.backend'

    shipping_map_ids = fields.One2many('dotbd.ecommerce.shipping.map', 'backend_id',
                                       string='Shipping Method Mapping')

    @in_shop_company
    def action_load_shipping_methods(self):
        """One line per method of every shipping zone (plus "Rest of the
        world", zone 0). Existing lines keep their carrier."""
        self.ensure_one()
        client = self._get_woo_client()
        Map = self.env['dotbd.ecommerce.shipping.map']
        zones = list(client.get('shipping/zones') or [])
        added = 0
        for zone in zones:
            for method in client.get('shipping/zones/%s/methods' % zone['id']) or []:
                key = [('backend_id', '=', self.id), ('woo_method_id', '=', method.get('method_id')),
                       ('woo_instance_id', '=', str(method.get('instance_id') or method.get('id')))]
                if Map.search_count(key, limit=1):
                    continue
                Map.create({'backend_id': self.id, 'woo_method_id': method.get('method_id'),
                            'woo_instance_id': str(method.get('instance_id') or method.get('id')),
                            'zone_name': zone.get('name'), 'title': method.get('title')})
                added += 1
        return {'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'title': _('Shipping methods loaded'),
                           'message': _('%s method(s) added. Choose an Odoo carrier for each.', added),
                           'type': 'success', 'sticky': False,
                           'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}

    def _woo_shipping_carrier(self, shipping):
        lines = self.shipping_map_ids.filtered(lambda m: m.carrier_id and m.woo_method_id == shipping.get('method_id'))
        exact = lines.filtered(lambda m: m.woo_instance_id == str(shipping.get('instance_id') or ''))
        return (exact or lines)[:1].carrier_id

    def _woo_shipping_order_line_values(self, shipping, amount):
        values = super()._woo_shipping_order_line_values(shipping, amount)
        carrier = self._woo_shipping_carrier(shipping)
        if carrier and carrier.product_id:
            values.update(product_id=carrier.product_id.id, is_delivery=True,
                          name=shipping.get('method_title') or carrier.name)
        return values

    def _woo_order_values(self, remote):
        values = super()._woo_order_values(remote)
        for shipping in remote.get('shipping_lines') or []:
            carrier = self._woo_shipping_carrier(shipping)
            if carrier and values:
                values['carrier_id'] = carrier.id
                break
        return values

    def _auto_setup_steps(self):
        steps = super()._auto_setup_steps()
        return [(_('Load shipping methods'), self.action_load_shipping_methods)] + steps
