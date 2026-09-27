# -*- coding: utf-8 -*-
"""Mapping between an Odoo record and its counterpart in the shop.

Everything the connector imports or exports gets one row here. Without it the
second sync would have to re-identify records by name or SKU, which silently
merges or duplicates data the moment a shop admin renames something.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError


class EcommerceBinding(models.Model):
    _name = 'dotbd.ecommerce.binding'
    _description = 'E-commerce External ID Binding'
    _order = 'backend_id, model_name, external_id'

    backend_id = fields.Many2one(
        'dotbd.ecommerce.backend', string='Backend',
        required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(
        related='backend_id.company_id', store=True, index=True)
    platform = fields.Selection(related='backend_id.platform', store=True)
    model_name = fields.Char(
        string='Odoo Model', required=True, index=True,
        help="Technical model of the Odoo record, e.g. product.template.")
    res_id = fields.Many2oneReference(
        string='Odoo Record', model_field='model_name', required=True, index=True)
    external_id = fields.Char(
        string='External ID', required=True, index=True,
        help="Primary key of the record on the shop side.")
    external_ref = fields.Char(
        string='External Reference',
        help="Human-readable handle on the shop side (SKU, order number, e-mail).")
    last_sync_date = fields.Datetime(string='Last Synced')
    external_write_date = fields.Datetime(
        string='Shop Last Modified',
        help="date_modified reported by the shop at the last sync. Used to skip "
             "records that have not changed.")
    sync_direction = fields.Selection([
        ('import', 'Imported from shop'),
        ('export', 'Exported to shop'),
    ], default='import', required=True)
    active = fields.Boolean(default=True)

    # Odoo 19 no longer supports the old `_sql_constraints` model attribute —
    # it is silently ignored (logged, not enforced), so these must be
    # `models.Constraint` instead. See migrations/19.0.1.1.0/pre-migrate.py,
    # which deduplicates existing rows before this constraint is (re)created.
    _external_uniq = models.Constraint(
        'unique(backend_id, model_name, external_id)',
        'This shop record is already bound to an Odoo record on this backend.',
    )
    _odoo_uniq = models.Constraint(
        'unique(backend_id, model_name, res_id)',
        'This Odoo record is already bound on this backend.',
    )

    @api.depends('model_name', 'res_id', 'external_id')
    def _compute_display_name(self):
        for binding in self:
            record = binding._odoo_record()
            label = record.display_name if record else binding.model_name
            binding.display_name = '%s → %s' % (label, binding.external_id)

    def _odoo_record(self):
        """Return the bound Odoo record, or an empty recordset if it is gone."""
        self.ensure_one()
        if not self.model_name or not self.res_id:
            return self.env['dotbd.ecommerce.binding'].browse()
        model = self.env.get(self.model_name)
        if model is None:
            return self.env['dotbd.ecommerce.binding'].browse()
        record = model.browse(self.res_id)
        return record if record.exists() else model.browse()

    def action_open_record(self):
        self.ensure_one()
        record = self._odoo_record()
        if not record:
            return False
        return {
            'type': 'ir.actions.act_window',
            'res_model': record._name,
            'res_id': record.id,
            'view_mode': 'form',
            'target': 'current',
        }

    # -------------------------------------------------- product export ------
    def _check_product_export(self):
        self.ensure_one()
        if self.model_name != 'product.template' or self.sync_direction != 'export':
            raise UserError(_('This action is only available on an exported product binding.'))
        if self.platform != 'woocommerce':
            raise UserError(_('Product export/publish is implemented for WooCommerce shops only.'))

    def action_export_now(self):
        """Re-send this product's current Odoo values to the shop."""
        self.ensure_one()
        self._check_product_export()
        template = self._odoo_record()
        if not template:
            raise UserError(_('The Odoo product behind this binding no longer exists.'))
        # Preserve whatever publish state the shop already has for it.
        self.backend_id._woo_export_product(template, status=self._woo_remote_status())

    def action_publish(self):
        self.ensure_one()
        self._check_product_export()
        template = self._odoo_record()
        if template:
            self.backend_id._woo_export_product(template, status='publish')

    def action_unpublish(self):
        self.ensure_one()
        self._check_product_export()
        template = self._odoo_record()
        if template:
            self.backend_id._woo_export_product(template, status='draft')

    def _woo_remote_status(self):
        """Best-effort status to keep on a plain re-export: read it back from
        the shop rather than assuming, since action_export_now() must not
        silently unpublish an already-published product."""
        self.ensure_one()
        try:
            remote = self.backend_id._get_woo_client().get('products/%s' % self.external_id)
        except Exception:  # noqa: BLE001 - fall back to draft, never crash a re-export
            return 'draft'
        return (remote or {}).get('status') or 'draft'

    # ------------------------------------------------------------- helpers --
    @api.model
    def find_odoo_record(self, backend, model_name, external_id):
        """Return the Odoo record bound to ``external_id``, or an empty set."""
        binding = self.search([
            ('backend_id', '=', backend.id),
            ('model_name', '=', model_name),
            ('external_id', '=', str(external_id)),
        ], limit=1)
        return binding._odoo_record() if binding else self.env[model_name].browse()

    @api.model
    def bind(self, backend, record, external_id, external_ref=None,
             external_write_date=None, direction='import'):
        """Create or refresh the binding for ``record``."""
        values = {
            'backend_id': backend.id,
            'model_name': record._name,
            'res_id': record.id,
            'external_id': str(external_id),
            'external_ref': external_ref,
            'external_write_date': external_write_date,
            'sync_direction': direction,
            'last_sync_date': fields.Datetime.now(),
        }
        binding = self.search([
            ('backend_id', '=', backend.id),
            ('model_name', '=', record._name),
            ('external_id', '=', str(external_id)),
        ], limit=1)
        if binding:
            binding.write(values)
            return binding
        return self.create(values)
