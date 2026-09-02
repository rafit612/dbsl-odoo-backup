# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class InstallmentPaymentMinMaxRule(models.Model):
    """Project- or product-level override for payment type min/max limits.
    Priority: product > project > payment_type own settings.
    """
    _name = 'installment.payment.min.max.rule'
    _description = 'Payment Min/Max Override Rule'
    _order = 'payment_type_id, id'

    payment_type_id = fields.Many2one(
        'installment.payment.type',
        string='Payment Type',
        required=True,
        ondelete='cascade',
        index=True,
    )
    amount_basis = fields.Selection([
        ('fixed', 'Fixed Amount'),
        ('percent_of_total', '% of Total Plan Amount'),
        ('percent_of_selling_price', '% of Selling Price'),
        ('per_unit_area', 'Per Unit Area'),
    ], string='Amount Basis', required=True, default='percent_of_total')
    min_percent = fields.Float('Min %', digits='Commission Rate')
    max_percent = fields.Float('Max %', digits='Commission Rate')
    min_amount = fields.Monetary('Min Amount', currency_field='currency_id')
    max_amount = fields.Monetary('Max Amount', currency_field='currency_id')
    per_unit_amount = fields.Monetary('Amount per Unit Area', currency_field='currency_id')
    per_unit_uom_id = fields.Many2one('uom.uom', string='Per Unit (UoM)')
    notes = fields.Char('Notes')

    # Parent — exactly one of these must be set
    parent_project_id = fields.Many2one(
        'project.project',
        string='Project',
        ondelete='cascade',
        index=True,
    )
    parent_product_tmpl_id = fields.Many2one(
        'product.template',
        string='Product',
        ondelete='cascade',
        index=True,
    )
    currency_id = fields.Many2one(
        'res.currency',
        compute='_compute_currency_id',
        store=True,
    )

    # Multi-company (v19.0.2.1.94): a min/max override is per company.
    company_id = fields.Many2one(
        'res.company', string='Company', index=True,
        default=lambda self: self.env.company)

    @api.depends('parent_project_id', 'parent_product_tmpl_id')
    def _compute_currency_id(self):
        default = self.env.company.currency_id
        for rec in self:
            if rec.parent_product_tmpl_id:
                rec.currency_id = rec.parent_product_tmpl_id.currency_id or default
            else:
                rec.currency_id = default

    @api.constrains('parent_project_id', 'parent_product_tmpl_id')
    def _check_parent(self):
        for rec in self:
            if bool(rec.parent_project_id) == bool(rec.parent_product_tmpl_id):
                raise ValidationError(
                    _('A min/max rule must belong to either a Project OR a Product — not both, not neither.')
                )

    def _to_dict(self, plan):
        """Convert this rule to a min/max dict usable by _validate_amount."""
        self.ensure_one()
        basis = self.amount_basis
        if basis in ('percent_of_total', 'percent_of_selling_price'):
            if basis == 'percent_of_selling_price':
                ref = plan.plan_re_total_price or plan.total_amount
            else:
                ref = plan.total_amount
            if not ref:
                return {}
            return {
                'min': (self.min_percent / 100.0) * ref if self.min_percent else 0.0,
                'max': (self.max_percent / 100.0) * ref if self.max_percent else 0.0,
                'basis': basis,
            }
        if basis == 'fixed':
            return {'min': self.min_amount, 'max': self.max_amount, 'basis': basis}
        if basis == 'per_unit_area' and self.per_unit_uom_id and plan.plan_re_size_unit_id:
            size = plan.plan_re_size_unit_id._compute_quantity(plan.plan_re_size, self.per_unit_uom_id)
            amt = self.per_unit_amount * size
            return {'min': amt, 'max': amt, 'basis': basis}
        return {}
