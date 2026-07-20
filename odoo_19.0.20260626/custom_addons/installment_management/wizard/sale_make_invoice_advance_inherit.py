# -*- coding: utf-8 -*-

from odoo import api, fields, models, _
from odoo.exceptions import UserError


class SaleAdvancePaymentInv(models.TransientModel):
    _inherit = 'sale.advance.payment.inv'

    # Full selection override: drop the generic "Down payment (percentage)"
    # and "Down payment (fixed amount)" options — this is an installment /
    # real-estate deployment, so upfront money is handled via "Payment
    # Structure" (Booking, Down Payment, etc.), not the generic down payment.
    advance_payment_method = fields.Selection(
        selection=[
            ('delivered', 'Regular invoice'),
            ('payment_structure', 'Payment Structure (Booking, Down Payment, etc.)'),
            ('installments', 'Installments (Monthly Payments)'),
        ],
        string='Create Invoice',
        default='delivered',
        required=True,
    )

    def create_invoices(self):
        """Override to handle installment invoice creation from sales order"""
        sale_orders = self.sale_order_ids

        # Check if any order has an installment plan
        installment_orders = sale_orders.filtered(lambda o: o.installment_plan_id)

        # If trying to use standard invoice methods on installment orders, block it
        if installment_orders and self.advance_payment_method not in ['payment_structure', 'installments']:
            raise UserError(_(
                'This sales order is linked to an installment plan.\n\n'
                'You cannot use standard invoice options (Regular Invoice, Down Payment, etc.) '
                'for installment sales.\n\n'
                'Please use one of these options instead:\n'
                '• Payment Structure - To invoice booking, down payment, construction payments\n'
                '• Installments - To invoice monthly installments\n\n'
                'If the customer wants to pay the full amount upfront, use the "Full Pay" '
                'button on the linked Installment Plan (draft state only) to collapse it to a '
                'single 1-month, 0%s interest installment, then invoice it as an Installment.\n\n'
                'Or use the direct buttons on the sales order form.'
            ) % '%')

        # Check if this is an installment sale
        if self.advance_payment_method in ['payment_structure', 'installments']:
            # Make sure it's a single order
            if len(sale_orders) != 1:
                raise UserError(_('Installment invoices can only be created for one order at a time.'))

            order = sale_orders[0]

            # Check if order has installment plan
            if not order.installment_plan_id:
                raise UserError(_('This sales order is not linked to an installment plan.'))

            plan = order.installment_plan_id

            # Create appropriate invoices
            if self.advance_payment_method == 'payment_structure':
                # Create invoices for payment structure (booking, down payment, construction, etc.)
                return plan.action_create_all_payment_invoices()
            else:  # installments
                # Create invoices for monthly installments
                return plan.action_create_all_installment_invoices()

        # For non-installment sales, use standard Odoo behavior
        return super(SaleAdvancePaymentInv, self).create_invoices()
