# -*- coding: utf-8 -*-
"""Products → Shopify from the Odoo side.

Automatic: a change to a product already on a Shopify store queues an update
(sent in seconds, waits while Shopify is unreachable); a new sellable product
is created on stores with "Send new Odoo products to Shopify". Changes that
came FROM Shopify carry ``shopify_from_store`` and are never sent back.

Manual: Export to Shopify, Update on Shopify, Publish / Unpublish, Delete
from Shopify on the product form.
"""
import hashlib

from odoo import _, api, fields, models
from odoo.exceptions import UserError

# Fields worth telling Shopify about.
SHOPIFY_FIELDS = {
    'name', 'list_price', 'default_code', 'barcode', 'description_sale', 'categ_id', 'product_tag_ids',
    'attribute_line_ids', 'shopify_description', 'shopify_vendor', 'shopify_seo_title',
    'shopify_seo_description',
}


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    shopify_binding_ids = fields.One2many('dotbd.shopify.binding', 'res_id', string='Shopify Links',
                                          domain=[('model_name', '=', 'product.template')])
    shopify_store_count = fields.Integer(compute='_compute_shopify_status', string='Shopify Stores')
    shopify_status = fields.Selection([('ACTIVE', 'Active'), ('DRAFT', 'Draft'), ('ARCHIVED', 'Archived'),
                                       ('UNLISTED', 'Unlisted')],
                                      compute='_compute_shopify_status', string='Shopify Status')
    shopify_exclude = fields.Boolean(string='Exclude from Shopify Sync', copy=False,
                                     help="Never sent to Shopify, and its changes on Shopify are ignored.")
    shopify_description = fields.Html(string='Shopify Description', sanitize_attributes=False, translate=True,
                                      help="The product page text on Shopify (HTML).")
    shopify_vendor = fields.Char(string='Vendor')
    shopify_seo_title = fields.Char(string='SEO Title')
    shopify_seo_description = fields.Text(string='SEO Description')

    @api.depends('shopify_binding_ids', 'shopify_binding_ids.remote_status')
    def _compute_shopify_status(self):
        for template in self:
            bindings = template.shopify_binding_ids
            template.shopify_store_count = len(bindings)
            statuses = bindings.mapped('remote_status')
            status = 'ACTIVE' if 'ACTIVE' in statuses else (statuses[:1] or [False])[0]
            template.shopify_status = status if status in dict(
                self._fields['shopify_status'].selection) else False

    def _shopify_image_checksum(self):
        self.ensure_one()
        return hashlib.sha1(self.image_1920 or b'').hexdigest() if self.image_1920 else False

    # ------------------------------------------------------------ automatic --
    @api.model_create_multi
    def create(self, vals_list):
        templates = super().create(vals_list)
        if not self.env.context.get('shopify_from_store'):
            stores = self.env['dotbd.shopify.store'].sudo().search(
                [('state', '=', 'connected'), ('export_new_products', '=', True)])
            for store in stores:
                for template in templates.filtered(lambda t: t.sale_ok and not t.shopify_exclude
                                                   and (t.company_id or self.env.company) == store.company_id):
                    store._enqueue_outbound('product_export', template.id, 'products/export')
        return templates

    def write(self, vals):
        result = super().write(vals)
        if SHOPIFY_FIELDS & set(vals) and not self.env.context.get('shopify_from_store') \
                and vals.get('shopify_exclude') is not True:
            self._shopify_queue_changed()
        return result

    def _shopify_queue_changed(self):
        bindings = self.env['dotbd.shopify.binding'].sudo().search([
            ('model_name', '=', 'product.template'),
            ('res_id', 'in', self.filtered(lambda t: not t.shopify_exclude).ids),
            ('store_id.state', '=', 'connected'), ('store_id.auto_export_products', '=', True)])
        for binding in bindings:
            binding.store_id._enqueue_outbound('product_export', binding.res_id, 'products/export')

    # --------------------------------------------------------------- buttons --
    def _shopify_stores(self, bound=True):
        Store = self.env['dotbd.shopify.store']
        if bound:
            return self.shopify_binding_ids.store_id
        return Store.search([('state', '=', 'connected')])

    def action_shopify_export(self):
        stores = self.env['dotbd.shopify.store'].search([('state', '=', 'connected')])
        if not stores:
            raise UserError(_('No connected Shopify store.'))
        for template in self:
            if template.shopify_exclude:
                raise UserError(_('%s is excluded from the Shopify sync.', template.display_name))
            for store in stores.filtered(lambda s: not s.company_id or (template.company_id or s.company_id)
                                         == s.company_id):
                store.with_company(store.company_id)._export_product(template)
        return self.env['dotbd.shopify.store']._notify(_('Sent to Shopify'), _('%s product(s) on Shopify.', len(self)))

    def action_shopify_update(self):
        for template in self:
            for store in template._shopify_stores():
                store.with_company(store.company_id)._export_product(template)
        return self.env['dotbd.shopify.store']._notify(_('Updated on Shopify'), _('%s product(s) updated.', len(self)))

    def _shopify_set_status(self, status, title):
        for template in self:
            for store in template._shopify_stores():
                store.with_company(store.company_id)._set_product_status(template, status)
        return self.env['dotbd.shopify.store']._notify(title, _('%s product(s).', len(self)))

    def action_shopify_publish(self):
        return self._shopify_set_status('ACTIVE', _('Active on Shopify'))

    def action_shopify_unpublish(self):
        return self._shopify_set_status('DRAFT', _('Draft on Shopify'))

    def action_shopify_delete(self):
        for template in self:
            for store in template._shopify_stores():
                store.with_company(store.company_id)._delete_product(template)
        return self.env['dotbd.shopify.store']._notify(_('Deleted from Shopify'), _('%s product(s).', len(self)))

    def action_view_shopify_bindings(self):
        return {'type': 'ir.actions.act_window', 'name': _('Shopify'), 'res_model': 'dotbd.shopify.binding',
                'view_mode': 'list,form',
                'domain': ['|', '&', ('model_name', '=', 'product.template'), ('res_id', 'in', self.ids),
                           '&', ('model_name', '=', 'product.product'),
                           ('res_id', 'in', self.with_context(active_test=False).product_variant_ids.ids)]}


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def write(self, vals):
        result = super().write(vals)
        if {'default_code', 'barcode', 'lst_price'} & set(vals) and not self.env.context.get('shopify_from_store'):
            self.product_tmpl_id._shopify_queue_changed()
        return result
