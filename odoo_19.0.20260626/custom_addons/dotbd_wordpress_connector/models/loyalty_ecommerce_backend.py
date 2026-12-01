# -*- coding: utf-8 -*-
"""WooCommerce coupons ⇄ Odoo promo-code programs (loyalty.program,
program_type 'promo_code': one code rule, one discount reward)."""
import logging

from odoo import _, api, fields, models

from odoo.addons.dotbd_wordpress_connector.models.ecommerce_backend import in_shop_company
from odoo.addons.dotbd_wordpress_connector.tools.woocommerce_api import WooCommerceError

_logger = logging.getLogger(__name__)

# WooCommerce discount_type -> Odoo reward discount_mode. "fixed_product"
# (a fixed amount off each matching product) has no exact Odoo twin; a fixed
# amount per order is the closest, and is what Odoo sends back as fixed_cart.
WOO_TO_ODOO_MODE = {'percent': 'percent', 'fixed_cart': 'per_order', 'fixed_product': 'per_order'}
ODOO_TO_WOO_TYPE = {'percent': 'percent', 'per_order': 'fixed_cart'}


class EcommerceBackend(models.Model):
    _inherit = 'dotbd.ecommerce.backend'

    sync_coupons = fields.Boolean(
        string='Sync Coupons Both Ways', default=True,
        help="Shop coupons become Odoo promo codes and Odoo promo codes "
             "become shop coupons, as soon as either side changes.")

    # ------------------------------------------------------------- plumbing --
    def _woo_webhook_topics(self):
        return super()._woo_webhook_topics() + ['coupon.created', 'coupon.updated', 'coupon.deleted']

    @api.model
    def _woo_topic_resource(self, prefix):
        return 'coupon' if prefix == 'coupon' else super()._woo_topic_resource(prefix)

    def _get_job_handlers(self):
        handlers = super()._get_job_handlers()
        if self.platform == 'woocommerce':
            handlers.update(coupon=self._woo_import_one_coupon,
                            coupon_export=self._woo_job_export_coupon)
        return handlers

    @in_shop_company
    def action_sync_all(self):
        # Before super(): it moves import_from_date forward at the end.
        for backend in self.filtered(lambda b: b.platform == 'woocommerce' and b.sync_coupons
                                     and b.state == 'connected'):
            backend._run('coupon', backend._woo_import_coupons)
        return super().action_sync_all()

    @in_shop_company
    def action_import_coupons(self):
        self.ensure_one()
        return self._notify(self._run('coupon', self._woo_import_coupons))

    # ------------------------------------------------------- shop → Odoo --
    def _woo_import_coupons(self):
        client = self._get_woo_client()
        params = dict(self._woo_modified_after_param())
        remote_coupons = client.get_all('coupons', params=params)
        created = updated = 0
        for remote in remote_coupons:
            outcome = self._woo_import_coupon_record(remote)
            created += outcome == 'created'
            updated += outcome == 'updated'
        return {'record_count': len(remote_coupons), 'created_count': created,
                'updated_count': updated,
                'skipped_count': len(remote_coupons) - created - updated}

    def _woo_import_one_coupon(self, external_id):
        try:
            remote = self._get_woo_client().get('coupons/%s' % external_id)
        except WooCommerceError as exc:
            if getattr(exc, 'status', None) == 404:
                return self._woo_coupon_gone(external_id)
            raise
        return self._woo_import_coupon_record(remote) if remote else None

    def _woo_coupon_gone(self, external_id):
        program = self.env['dotbd.ecommerce.binding'].with_context(active_test=False).find_odoo_record(
            self, 'loyalty.program', external_id)
        if program and program.active:
            program.with_context(ecommerce_from_shop=True).action_archive()
        return 'archived'

    def _woo_coupon_program_values(self, remote, program=None):
        mode = WOO_TO_ODOO_MODE.get(remote.get('discount_type'), 'percent')
        amount = self._to_float(remote.get('amount'))
        expires = remote.get('date_expires_gmt') or remote.get('date_expires')
        values = {
            'name': remote.get('description') or _('Shop coupon %s', remote.get('code')),
            'program_type': 'promo_code',
            'trigger': 'with_code',
            'applies_on': 'current',
            'active': remote.get('status') != 'trash',
            'date_to': fields.Date.to_date(expires[:10]) if expires else False,
            'limit_usage': bool(remote.get('usage_limit')),
            'max_usage': remote.get('usage_limit') or 0,
            'company_id': self.company_id.id,
        }
        rule = {'mode': 'with_code', 'code': remote.get('code'), 'minimum_qty': 0,
                'minimum_amount': self._to_float(remote.get('minimum_amount'))}
        reward = {'reward_type': 'discount', 'discount': amount, 'discount_mode': mode,
                  'discount_applicability': 'order'}
        if program and program.rule_ids and program.reward_ids:
            values['rule_ids'] = [(1, program.rule_ids[0].id, rule)]
            values['reward_ids'] = [(1, program.reward_ids[0].id, reward)]
        else:
            values['rule_ids'] = [(5, 0, 0), (0, 0, rule)]
            values['reward_ids'] = [(5, 0, 0), (0, 0, reward)]
        return values

    def _woo_import_coupon_record(self, remote):
        if not self.sync_coupons and not self.env.context.get('ecommerce_force_import'):
            return 'skipped'
        self = self.with_context(ecommerce_from_shop=True)
        binding_model = self.env['dotbd.ecommerce.binding']
        program = binding_model.with_context(active_test=False).find_odoo_record(
            self, 'loyalty.program', remote['id'])
        if not program and remote.get('status') == 'trash':
            return 'skipped'
        values = self._woo_coupon_program_values(remote, program)
        if program:
            program.with_context(active_test=False).write(values)
            outcome = 'updated'
        else:
            program = self.env['loyalty.program'].create(values)
            outcome = 'created'
        binding_model.bind(self, program, remote['id'], external_ref=remote.get('code'))
        return outcome

    # ------------------------------------------------------- Odoo → shop --
    def _woo_coupon_payload(self, program):
        rule = program.rule_ids.filtered(lambda r: r.mode == 'with_code')[:1]
        reward = program.reward_ids.filtered(lambda r: r.reward_type == 'discount')[:1]
        payload = {
            'code': rule.code,
            'discount_type': ODOO_TO_WOO_TYPE.get(reward.discount_mode, 'percent'),
            'amount': '%.2f' % (reward.discount or 0.0),
            'description': program.name,
            'minimum_amount': '%.2f' % (rule.minimum_amount or 0.0) if rule.minimum_amount else '',
            'usage_limit': program.max_usage if program.limit_usage and program.max_usage else None,
            'date_expires': fields.Date.to_string(program.date_to) if program.date_to else None,
            'status': 'publish' if program.active else 'draft',
        }
        return payload

    def _woo_coupon_exportable(self, program):
        return (program.program_type == 'promo_code' and program.trigger == 'with_code'
                and program.rule_ids.filtered(lambda r: r.mode == 'with_code' and r.code)
                and program.reward_ids.filtered(lambda r: r.reward_type == 'discount'))

    def _woo_export_coupon(self, program):
        self.ensure_one()
        if not self._woo_coupon_exportable(program):
            return None
        client = self._get_woo_client()
        binding_model = self.env['dotbd.ecommerce.binding']
        binding = binding_model.search([
            ('backend_id', '=', self.id), ('model_name', '=', 'loyalty.program'),
            ('res_id', '=', program.id)], limit=1)
        payload = self._woo_coupon_payload(program)
        if binding:
            client.put('coupons/%s' % binding.external_id, payload)
            binding.write({'last_sync_date': fields.Datetime.now()})
            return binding
        response = client.post('coupons', payload)
        return binding_model.bind(self, program, response['id'],
                                  external_ref=payload['code'], direction='export')

    def _woo_job_export_coupon(self, program_id):
        program = self.env['loyalty.program'].with_context(active_test=False).browse(
            int(program_id)).exists()
        return self._woo_export_coupon(program) if program else None
