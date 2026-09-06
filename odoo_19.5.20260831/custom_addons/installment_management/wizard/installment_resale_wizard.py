# -*- coding: utf-8 -*-

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class InstallmentResaleWizard(models.TransientModel):
    """Wizard to create a new installment plan by reselling a cancelled plan's
    product to a new customer at the current market price.

    Flow:
    1. User cancels the old plan (action_cancel sets state=cancelled,
       flips product availability to 'available', records cancelled_date).
    2. User clicks "Resell" on the cancelled plan → opens this wizard.
    3. Wizard creates a NEW plan with:
       - original_plan_id = cancelled plan
       - new partner_id from wizard
       - product at current selling price (latest history line)
    4. The product's `re_resale_count` increments automatically (computed field).
    """
    _name = 'installment.resale.wizard'
    _description = 'Resale Wizard'

    original_plan_id = fields.Many2one(
        'installment.plan',
        string='Original Plan',
        required=True,
        readonly=True,
    )
    original_partner_id = fields.Many2one(
        'res.partner',
        string='Original Customer',
        related='original_plan_id.partner_id',
        readonly=True,
    )
    new_partner_id = fields.Many2one(
        'res.partner',
        string='New Customer',
        required=True,
        domain=[('customer_rank', '>', 0)],
    )
    new_employee_id = fields.Many2one(
        'hr.employee',
        string='Sales Representative',
        help='Salesperson handling the resale (defaults to original plan salesperson).',
    )
    notes = fields.Text(
        string='Resale Notes',
        help='Any notes about the resale transaction.',
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'original_plan_id' in fields_list and self.env.context.get('default_original_plan_id'):
            plan = self.env['installment.plan'].browse(self.env.context['default_original_plan_id'])
            if plan.employee_id:
                res['new_employee_id'] = plan.employee_id.id
        return res

    def action_resell(self):
        """Create a new installment plan linked to the cancelled original."""
        self.ensure_one()
        plan = self.original_plan_id

        if plan.state != 'cancelled':
            raise UserError(_('The original plan must be cancelled before it can be resold.'))

        if self.new_partner_id == plan.partner_id:
            raise UserError(_('New customer must be different from the original customer.'))

        # Prepare product lines from the original plan
        new_lines = []
        for line in plan.product_line_ids:
            product = line.product_id
            tmpl = product.product_tmpl_id
            # Use the current selling price (latest history line or product price)
            current_price = tmpl.re_price_per_unit or product.list_price
            new_lines.append((0, 0, {
                'product_id': product.id,
                'name': line.name,
                'quantity': line.quantity,
                'price_unit': current_price,
                'tax_ids': [(6, 0, line.tax_ids.ids)],
            }))

        # Create new plan
        new_plan = self.env['installment.plan'].create({
            'partner_id': self.new_partner_id.id,
            'employee_id': self.new_employee_id.id if self.new_employee_id else False,
            'project_id': plan.project_id.id if plan.project_id else False,
            'original_plan_id': plan.id,
            'product_line_ids': new_lines,
            'duration_type': plan.duration_type,
            'custom_duration': plan.custom_duration,
            'interest_rate': plan.interest_rate,
            'interest_type': plan.interest_type,
            'billing_date': plan.billing_date,
            'use_payment_structure': plan.use_payment_structure,
        })

        # Copy RE specs from product to the new plan (using current product state)
        first_product_tmpl = new_plan.product_line_ids[:1].product_id.product_tmpl_id
        if first_product_tmpl and first_product_tmpl.real_estate_type:
            new_plan._copy_re_specs_from_product(first_product_tmpl)

        # Log messages
        plan.message_post(
            body=_(
                '🔄 This plan has been resold.<br/>'
                'New Customer: %(new)s<br/>'
                'New Plan: %(plan)s<br/>'
                'Notes: %(notes)s'
            ) % {
                'new': self.new_partner_id.name,
                'plan': new_plan.name,
                'notes': self.notes or '-',
            },
            subject=_('Plan Resold'),
        )
        new_plan.message_post(
            body=_(
                '🔄 Resale plan created from cancelled plan %(orig)s.<br/>'
                'Original Customer: %(old)s<br/>'
                'Cancellation Reason: %(reason)s'
            ) % {
                'orig': plan.name,
                'old': plan.partner_id.name,
                'reason': plan.cancellation_reason or '-',
            },
            subject=_('Resale Plan Created'),
        )

        # Open the new plan
        return {
            'type': 'ir.actions.act_window',
            'name': _('New Plan (Resale)'),
            'res_model': 'installment.plan',
            'res_id': new_plan.id,
            'view_mode': 'form',
            'target': 'current',
        }
