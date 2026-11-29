# -*- coding: utf-8 -*-
from odoo import api, models

SHOP_COUPON_FIELDS = {'name', 'active', 'date_to', 'limit_usage', 'max_usage', 'rule_ids', 'reward_ids'}


class LoyaltyProgram(models.Model):
    _inherit = 'loyalty.program'

    @api.model_create_multi
    def create(self, vals_list):
        programs = super().create(vals_list)
        if not self.env.context.get('ecommerce_from_shop'):
            programs._ecommerce_queue_coupons()
        return programs

    def write(self, vals):
        result = super().write(vals)
        if SHOP_COUPON_FIELDS & set(vals) and not self.env.context.get('ecommerce_from_shop'):
            self._ecommerce_queue_coupons()
        return result

    def _ecommerce_queue_coupons(self):
        backends = self.env['dotbd.ecommerce.backend']._ecommerce_auto_sync_backends('sync_coupons')
        for backend in backends:
            for program in self:
                if backend._woo_coupon_exportable(program) and (
                        not program.company_id or program.company_id == backend.company_id):
                    backend._enqueue_outbound('coupon_export', program.id, 'coupon.export')


class LoyaltyRule(models.Model):
    _inherit = 'loyalty.rule'

    def write(self, vals):
        result = super().write(vals)
        if {'code', 'minimum_amount'} & set(vals) and not self.env.context.get('ecommerce_from_shop'):
            self.program_id._ecommerce_queue_coupons()
        return result


class LoyaltyReward(models.Model):
    _inherit = 'loyalty.reward'

    def write(self, vals):
        result = super().write(vals)
        if {'discount', 'discount_mode'} & set(vals) and not self.env.context.get('ecommerce_from_shop'):
            self.program_id._ecommerce_queue_coupons()
        return result
