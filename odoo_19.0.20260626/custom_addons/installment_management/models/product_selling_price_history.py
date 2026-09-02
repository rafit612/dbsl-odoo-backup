# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class ProductSellingPriceHistory(models.Model):
    _name = 'product.selling.price.history'
    _description = 'Product Selling Price History'
    _order = 'effective_date desc, id desc'

    product_tmpl_id = fields.Many2one(
        'product.template',
        string='Product',
        required=True,
        ondelete='cascade',
        index=True,
    )

    # Multi-company (v19.0.2.1.94): price history follows its product.
    company_id = fields.Many2one(
        'res.company', string='Company', related='product_tmpl_id.company_id',
        store=True, index=True, readonly=True)
    effective_date = fields.Date(
        string='Effective Date',
        required=True,
        default=fields.Date.today,
    )
    price_per_unit = fields.Monetary(
        string='Price / Unit',
        required=True,
        currency_field='currency_id',
    )
    previous_price = fields.Monetary(
        string='Previous Price / Unit',
        compute='_compute_previous_price',
        store=True,
        currency_field='currency_id',
        help='The selling price that was in effect immediately before this one.',
    )
    price_change = fields.Monetary(
        string='Change',
        compute='_compute_previous_price',
        store=True,
        currency_field='currency_id',
        help='New price minus the previous price.',
    )
    currency_id = fields.Many2one(
        'res.currency',
        related='product_tmpl_id.currency_id',
        store=True,
    )
    notes = fields.Char(string='Reason / Notes', help='Why was the price changed?')
    created_by_id = fields.Many2one(
        'res.users',
        string='Changed By',
        default=lambda self: self.env.uid,
        readonly=True,
    )

    # ── Traceability counts ───────────────────────────────────────
    installment_plan_count = fields.Integer(
        string='Plans Using This Price',
        compute='_compute_usage_counts',
        store=False,
    )

    @api.depends('product_tmpl_id', 'effective_date', 'price_per_unit',
                 'product_tmpl_id.selling_price_history_ids.price_per_unit',
                 'product_tmpl_id.selling_price_history_ids.effective_date')
    def _compute_previous_price(self):
        """The price of the line in effect immediately before this one
        (so each new selling price keeps a record of the previous price)."""
        for rec in self:
            prev = rec.product_tmpl_id.selling_price_history_ids.filtered(
                lambda h: h.id != rec.id and h.effective_date and rec.effective_date
                and (h.effective_date < rec.effective_date
                     or (h.effective_date == rec.effective_date and h._origin.id < rec._origin.id))
            ).sorted(key=lambda h: (h.effective_date, h._origin.id))[-1:]
            rec.previous_price = prev.price_per_unit if prev else 0.0
            rec.price_change = (rec.price_per_unit or 0.0) - rec.previous_price

    def _compute_usage_counts(self):
        for rec in self:
            rec.installment_plan_count = self.env['installment.plan'].search_count([
                ('selling_price_history_id', '=', rec.id),
            ])

    def action_view_plans(self):
        self.ensure_one()
        plans = self.env['installment.plan'].search([
            ('selling_price_history_id', '=', self.id),
        ])
        return {
            'type': 'ir.actions.act_window',
            'name': 'Plans Using This Price',
            'res_model': 'installment.plan',
            'view_mode': 'list,form',
            'domain': [('id', 'in', plans.ids)],
        }

    # ── Keep the product's standard Sales Price in sync ───────────
    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records.product_tmpl_id._sync_list_price_from_history()
        return records

    def write(self, vals):
        res = super().write(vals)
        self.product_tmpl_id._sync_list_price_from_history()
        return res

    def unlink(self):
        products = self.product_tmpl_id
        res = super().unlink()
        products._sync_list_price_from_history()
        return res
