# -*- coding: utf-8 -*-
"""Products ⇄ shop from the Odoo side.

Automatic: creating a sellable product, or changing one that is already on a
shop, queues a "product → shop" job (sent in seconds; waits while the shop is
offline). Changes that came FROM the shop carry the `ecommerce_from_shop`
context and are never sent back, so a shop edit cannot loop.

Manual (fail-safe): Export to Shop the first time, then Update on Shop /
Delete from Shop on the product form.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..tools.woocommerce_api import WooCommerceError, WooCommerceUnavailable

# Fields whose change is worth telling the shop about.
SHOP_FIELDS = {
    'name', 'list_price', 'default_code', 'description', 'description_sale',
    'categ_id', 'product_tag_ids', 'active', 'sale_ok', 'weight',
    'attribute_line_ids', 'image_1920',
    'ecommerce_upsell_ids', 'ecommerce_cross_sell_ids',
}


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    ecommerce_binding_ids = fields.One2many(
        'dotbd.ecommerce.binding', 'res_id', string='Shop Bindings',
        domain=[('model_name', '=', 'product.template')])
    ecommerce_binding_count = fields.Integer(
        compute='_compute_ecommerce_binding_count')
    ecommerce_exclude = fields.Boolean(
        string='Exclude from Shop Sync', copy=False,
        help="Never send this product to the shops, and ignore its changes on "
             "the shops: no export, update, stock or price push.")
    ecommerce_shop_status = fields.Selection([
        ('publish', 'Published'), ('draft', 'Draft'), ('pending', 'Pending review'),
        ('private', 'Private'), ('trash', 'In shop trash'),
    ], string='Shop Status', compute='_compute_ecommerce_binding_count',
        help="Status of this product on the shop, as of the last sync.")

    @api.depends('ecommerce_binding_ids', 'ecommerce_binding_ids.remote_status')
    def _compute_ecommerce_binding_count(self):
        for product in self:
            product.ecommerce_binding_count = len(product.ecommerce_binding_ids)
            statuses = product.ecommerce_binding_ids.mapped('remote_status')
            status = 'publish' if 'publish' in statuses else (statuses[:1] or [False])[0]
            product.ecommerce_shop_status = status if status in dict(
                self._fields['ecommerce_shop_status'].selection) else False

    # ------------------------------------------------------- automatic sync --
    @api.model_create_multi
    def create(self, vals_list):
        templates = super().create(vals_list)
        if not self.env.context.get('ecommerce_from_shop'):
            templates._ecommerce_queue_new()
        return templates

    def write(self, vals):
        result = super().write(vals)
        if (SHOP_FIELDS | {'ecommerce_exclude'} | self._ecommerce_meta_fields()) & set(vals) \
                and vals.get('ecommerce_exclude') is not True \
                and not self.env.context.get('ecommerce_from_shop'):
            self._ecommerce_queue_changed()
        return result

    def _ecommerce_meta_fields(self):
        """Product fields mapped to shop meta (Odoo → shop): a change to them
        is worth sending too, like the built-in shop fields."""
        maps = self.env['dotbd.ecommerce.meta.map'].sudo().search([
            ('applies_to', '=', 'product'), ('direction', 'in', ('export', 'both'))])
        return set(maps.field_id.mapped('name'))

    def _ecommerce_queue_new(self):
        backends = self.env['dotbd.ecommerce.backend']._ecommerce_auto_sync_backends(
            'auto_export_new_products')
        for backend in backends:
            for template in self.filtered(lambda t: not t.ecommerce_exclude):
                if (template.sale_ok
                        and not backend._woo_is_connector_product(template)
                        # Only the shops of the company the product was made in
                        # (a shared product is created from the user's company).
                        and (template.company_id or self.env.company) == backend.company_id):
                    backend._enqueue_outbound('product_export', template.id, 'product.export')

    def _ecommerce_queue_changed(self):
        bindings = self.env['dotbd.ecommerce.binding'].sudo().search([
            ('model_name', '=', 'product.template'),
            ('res_id', 'in', self.filtered(lambda t: not t.ecommerce_exclude).ids),
            ('backend_id.auto_sync_products', '=', True),
            ('backend_id.state', '=', 'connected'),
            ('platform', '=', 'woocommerce'),
        ])
        for binding in bindings:
            binding.backend_id._enqueue_outbound('product_export', binding.res_id, 'product.export')

    # --------------------------------------------------------- manual buttons --
    def _ecommerce_bound_backends(self):
        self.ensure_one()
        return self.ecommerce_binding_ids.backend_id.filtered(lambda b: b.platform == 'woocommerce')

    @staticmethod
    def _ecommerce_notify(title, message, kind='success'):
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'title': title, 'message': message, 'type': kind, 'sticky': False,
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    def action_ecommerce_export(self):
        """First time only: pick the shop (pre-selected when there is one)."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'dotbd_wordpress_connector.action_product_export_wizard')
        action['context'] = {'active_model': 'product.template', 'active_ids': self.ids,
                             'active_id': self.id}
        return action

    def action_ecommerce_update(self):
        """Send the current values now. If a shop is offline the update is
        queued instead and goes out when it is back — never lost."""
        self.ensure_one()
        sent, queued = [], []
        for backend in self._ecommerce_bound_backends():
            try:
                backend._woo_export_product(self)
                sent.append(backend.name)
            except WooCommerceUnavailable:
                backend._enqueue_outbound('product_export', self.id, 'product.export')
                queued.append(backend.name)
            except WooCommerceError as exc:
                raise UserError(_('%(shop)s refused the update:\n\n%(error)s',
                                  shop=backend.name, error=exc)) from exc
        self.message_post(body=_('Sent to shop: %s', ', '.join(sent) or '-')
                          + ('' if not queued else _(' · queued (shop offline): %s', ', '.join(queued))))
        if queued:
            return self._ecommerce_notify(
                _('Shop offline'),
                _('%s is not reachable. The update is queued and will be sent when it is back.',
                  ', '.join(queued)), 'warning')
        return self._ecommerce_notify(_('Updated on shop'), _('Sent to %s.', ', '.join(sent)))

    def _ecommerce_set_status(self, status, title):
        self.ensure_one()
        done = []
        for backend in self._ecommerce_bound_backends():
            try:
                backend._woo_export_product(self, status=status)
                done.append(backend.name)
            except WooCommerceError as exc:
                raise UserError(_('%(shop)s: %(error)s', shop=backend.name, error=exc)) from exc
        self.message_post(body=_('%(title)s: %(shops)s', title=title, shops=', '.join(done)))
        return self._ecommerce_notify(title, ', '.join(done))

    def action_ecommerce_publish(self):
        return self._ecommerce_set_status('publish', _('Published on shop'))

    def action_ecommerce_unpublish(self):
        return self._ecommerce_set_status('draft', _('Unpublished on shop'))

    def action_ecommerce_delete(self):
        """Move the product to the shop's trash and drop the link. If a shop
        is offline, the removal is queued."""
        self.ensure_one()
        removed, queued = [], []
        for backend in self._ecommerce_bound_backends():
            binding = backend._woo_product_binding(self)
            try:
                backend._woo_delete_product(self)
                removed.append(backend.name)
            except WooCommerceUnavailable:
                backend._enqueue_outbound('product_delete', binding.external_id,
                                          'product.delete', dedupe=False)
                binding.unlink()
                queued.append(backend.name)
        self.message_post(body=_('Removed from shop: %s', ', '.join(removed + queued) or '-'))
        return self._ecommerce_notify(
            _('Removed from shop'),
            _('Moved to the shop trash (it can be restored in WordPress).') if not queued else
            _('Queued for %s (offline); it is removed as soon as the shop is back.', ', '.join(queued)))

    def action_view_ecommerce_bindings(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Shop Bindings'),
            'res_model': 'dotbd.ecommerce.binding',
            'view_mode': 'list,form',
            'domain': [('model_name', '=', 'product.template'),
                       ('res_id', '=', self.id)],
        }
