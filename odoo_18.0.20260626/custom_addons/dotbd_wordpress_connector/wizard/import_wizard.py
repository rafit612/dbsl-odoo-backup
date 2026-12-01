# -*- coding: utf-8 -*-
"""Import from the shop on demand: products, customers or orders, either
those modified in a date range (historical orders since a date, the catalogue
changed last week, …) or specific records by their shop IDs. Uses the same
record importers as webhooks and the scheduled sync, and leaves a sync-log row."""
import re

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..models.ecommerce_backend import in_shop_company


class EcommerceImportWizard(models.TransientModel):
    _name = 'dotbd.ecommerce.import.wizard'
    _description = 'Import from Shop'

    backend_id = fields.Many2one(
        'dotbd.ecommerce.backend', string='Shop', required=True,
        domain=[('platform', '=', 'woocommerce'), ('state', '=', 'connected')],
        default=lambda self: self.env.context.get('active_id')
        if self.env.context.get('active_model') == 'dotbd.ecommerce.backend' else False)
    what = fields.Selection([
        ('product', 'Products'), ('customer', 'Customers'), ('order', 'Orders'),
    ], string='Import', required=True, default='order')
    mode = fields.Selection([
        ('date', 'Modified in a date range'),
        ('ids', 'Specific records (shop IDs)'),
    ], required=True, default='date')
    date_from = fields.Datetime(string='From')
    date_to = fields.Datetime(string='To')
    external_ids = fields.Char(
        string='Shop IDs', help="Comma or space separated, e.g. 41, 42, 57 — the "
                                "number shown on the shop (order number, product ID).")

    def _shop_ids(self):
        return [int(x) for x in re.findall(r'\d+', self.external_ids or '')]

    @api.constrains('mode', 'date_from', 'date_to', 'external_ids')
    def _check_input(self):
        for wizard in self:
            if wizard.mode == 'date' and not (wizard.date_from or wizard.date_to):
                raise UserError(_('Give at least a start or an end date.'))
            if wizard.mode == 'ids' and not wizard._shop_ids():
                raise UserError(_('Give at least one shop ID.'))

    def action_import(self):
        self.ensure_one()
        action = self.backend_id.with_context(ecommerce_force_import=True)._woo_import_selected(
            self.what, self.mode, self.date_from, self.date_to, self._shop_ids())
        # Close the wizard behind the result notification.
        action['params']['next'] = {'type': 'ir.actions.act_window_close'}
        return action


class EcommerceBackend(models.Model):
    _inherit = 'dotbd.ecommerce.backend'

    def action_open_import_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _('Import from Shop'),
            'res_model': 'dotbd.ecommerce.import.wizard', 'view_mode': 'form', 'target': 'new',
            'context': {'active_model': self._name, 'active_id': self.id},
        }

    @in_shop_company
    def _woo_import_selected(self, what, mode, date_from=None, date_to=None, ids=None):
        self.ensure_one()
        endpoint = {'product': 'products', 'customer': 'customers', 'order': 'orders'}[what]

        def handler():
            client = self._get_woo_client()
            if mode == 'ids':
                params = {'include': ','.join(str(i) for i in ids)}
            else:
                params = {}
                if date_from:
                    params['modified_after'] = date_from.strftime('%Y-%m-%dT%H:%M:%S')
                if date_to:
                    params['modified_before'] = date_to.strftime('%Y-%m-%dT%H:%M:%S')
            if what in ('product', 'order'):
                params['status'] = 'any'
            else:
                params['role'] = 'all'
            remotes = client.get_all(endpoint, params=params)
            if mode == 'date' and what == 'customer':
                # The customers endpoint has no date filter: filter here.
                remotes = [r for r in remotes if self._in_range(r, date_from, date_to)]
            created = updated = skipped = 0
            for remote in remotes:
                if what == 'product':
                    outcome = self._woo_import_product_record(remote, client=client)[0]
                elif what == 'customer':
                    outcome = self._woo_import_customer_record(remote)
                else:
                    outcome = self._woo_import_order_record(remote)
                created += outcome == 'created'
                updated += outcome == 'updated'
                skipped += outcome not in ('created', 'updated')
            return {'record_count': len(remotes), 'created_count': created,
                    'updated_count': updated, 'skipped_count': skipped}
        return self._notify(self._run(what, handler))

    def _in_range(self, remote, date_from, date_to):
        stamp = self._parse_datetime(remote.get('date_modified_gmt') or remote.get('date_created_gmt'))
        if not stamp:
            return True
        return (not date_from or stamp >= date_from) and (not date_to or stamp <= date_to)
