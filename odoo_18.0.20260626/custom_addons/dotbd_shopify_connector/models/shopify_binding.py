# -*- coding: utf-8 -*-
"""Mapping between an Odoo record and its Shopify counterpart.

Everything the connector imports or exports gets one row here, keyed on the
Shopify GID (``gid://shopify/Product/123``). Without it the second sync would
have to re-identify records by name or SKU, which silently merges or
duplicates data the moment someone renames something.
"""
from odoo import api, fields, models


class ShopifyBinding(models.Model):
    _name = 'dotbd.shopify.binding'
    _description = 'Shopify External ID'
    _order = 'store_id, model_name, shopify_id'

    store_id = fields.Many2one('dotbd.shopify.store', string='Store', required=True,
                               ondelete='cascade', index=True)
    company_id = fields.Many2one(related='store_id.company_id', store=True, index=True)
    model_name = fields.Char(string='Odoo Model', required=True, index=True)
    res_id = fields.Many2oneReference(string='Odoo Record', model_field='model_name',
                                      required=True, index=True)
    shopify_gid = fields.Char(string='Shopify GID', required=True, index=True,
                              help="e.g. gid://shopify/Product/123")
    shopify_id = fields.Char(string='Shopify ID', required=True, index=True,
                             help="The number at the end of the GID, as the Shopify admin shows it.")
    shopify_ref = fields.Char(string='Shopify Reference',
                              help="Human-readable handle: SKU, order name, e-mail, handle.")
    shopify_updated_at = fields.Datetime(string='Shopify Last Modified')
    last_sync_date = fields.Datetime(string='Last Synced')
    sync_direction = fields.Selection([('import', 'Imported from Shopify'), ('export', 'Exported to Shopify')],
                                      default='import', required=True)
    remote_status = fields.Char(string='Shopify Status',
                                help="Product status on Shopify (ACTIVE, DRAFT, ARCHIVED) at the last sync.")
    image_ref = fields.Char(help="Shopify media id of the image last synced.")
    image_checksum = fields.Char(help="Checksum of the Odoo image last sent.")
    inventory_item_gid = fields.Char(help="For a variant: its Shopify inventory item.")
    inventory_tracked = fields.Boolean(help="For a variant: Shopify tracks its inventory.")
    last_pushed_qty = fields.Float(help="Stock last sent to Shopify for this variant.")
    last_pushed_qty_set = fields.Boolean()

    _sql_constraints = [
        ('shopify_uniq', 'unique(store_id, model_name, shopify_gid)',
         'This Shopify record is already linked to an Odoo record in this store.'),
    ]

    def _odoo_record(self):
        self.ensure_one()
        return self.env[self.model_name].browse(self.res_id).exists()

    @api.model
    def find(self, store, model_name, shopify_gid):
        """The Odoo record linked to ``shopify_gid``, or an empty recordset."""
        binding = self.search([('store_id', '=', store.id), ('model_name', '=', model_name),
                               ('shopify_gid', '=', shopify_gid)], limit=1)
        return binding._odoo_record() if binding else self.env[model_name].browse()

    @api.model
    def for_record(self, store, record):
        return self.search([('store_id', '=', store.id), ('model_name', '=', record._name),
                            ('res_id', '=', record.id)], limit=1)

    @api.model
    def bind(self, store, record, shopify_gid, ref=None, updated_at=None, direction='import'):
        """Create or refresh the link between ``record`` and ``shopify_gid``."""
        from ..tools.shopify_api import gid_id
        values = {
            'store_id': store.id, 'model_name': record._name, 'res_id': record.id,
            'shopify_gid': shopify_gid, 'shopify_id': gid_id(shopify_gid), 'shopify_ref': ref,
            'shopify_updated_at': updated_at, 'sync_direction': direction,
            'last_sync_date': fields.Datetime.now(),
        }
        binding = self.search([('store_id', '=', store.id), ('model_name', '=', record._name),
                               ('shopify_gid', '=', shopify_gid)], limit=1) \
            or self.for_record(store, record)
        if binding:
            binding.write(values)
            return binding
        return self.create(values)

    def action_open_record(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': self.model_name,
                'res_id': self.res_id, 'view_mode': 'form'}
