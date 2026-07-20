# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class InstallmentPlan(models.Model):
    """
    Extend Installment Plan with Odoo Payment Terms Integration (Phase 4)

    Purpose: Generate Odoo payment terms from installment schedules for:
        - Faster due date calculation
        - Better Odoo integration
        - Display on invoices
        - Standard accounting reports
    """
    _inherit = 'installment.plan'

    payment_term_id = fields.Many2one(
        'account.payment.term',
        string='Payment Term',
        readonly=True,
        help='Odoo payment term generated from this installment plan'
    )

    use_odoo_payment_term = fields.Boolean(
        string='Use Odoo Payment Term',
        default=False,
        help='Use Odoo payment term for date calculation instead of custom logic'
    )

    def _generate_payment_terms(self):
        """
        Generate Odoo payment terms from installment plan configuration

        Creates account.payment.term with lines for each installment:
            - Line 1: Month 1 (e.g., 8.33% if 12 months)
            - Line 2: Month 2 (e.g., 8.33% if 12 months)
            - ...
            - Line N: Month N (remaining %)

        Returns:
            account.payment.term record or False
        """
        self.ensure_one()

        # Check if payment term already exists
        if self.payment_term_id:
            _logger.info(
                f"Payment term already exists for plan {self.name} - skipping"
            )
            return self.payment_term_id

        # Check if feature enabled
        ICP = self.env['ir.config_parameter'].sudo()
        payment_term_enabled = ICP.get_param(
            'installment_management.enable_payment_term_generation',
            'True'
        )

        if payment_term_enabled != 'True':
            _logger.info("Payment term generation disabled in settings")
            return False

        try:
            # Generate payment term name
            term_name = f"{self.name} - {len(self.installment_schedule_ids)} Months"

            _logger.info(f"Generating payment term: {term_name}")

            # Calculate percentage per installment
            num_installments = len(self.installment_schedule_ids)
            if num_installments == 0:
                _logger.warning(f"Plan {self.name} has no schedules - cannot generate payment term")
                return False

            percent_per_installment = 100.0 / num_installments

            # Create payment term lines
            term_lines = []
            for i, schedule in enumerate(self.installment_schedule_ids.sorted('installment_number'), start=1):
                # Calculate days from plan start date
                days_from_start = (schedule.due_date - self.first_installment_date).days if schedule.due_date and self.first_installment_date else 30 * i

                term_lines.append((0, 0, {
                    'value': 'percent',
                    'value_amount': percent_per_installment,
                    'nb_days': days_from_start,
                }))

            # Create description/note
            description = f'''
            <p><strong>Installment Payment Plan</strong></p>
            <ul>
                <li>Customer: {self.partner_id.name}</li>
                <li>Down Payment: {self.env.company.currency_id.symbol}{sum(self.payment_structure_ids.mapped('amount')):,.2f}</li>
                <li>Monthly Installments: {num_installments}</li>
                <li>Installment Amount: {self.env.company.currency_id.symbol}{self.installment_schedule_ids[0].amount:,.2f} (approx)</li>
                <li>Total Amount: {self.env.company.currency_id.symbol}{self.total_amount:,.2f}</li>
            </ul>
            '''

            # Create payment term
            payment_term = self.env['account.payment.term'].sudo().create({
                'name': term_name,
                'display_on_invoice': True,
                'note': description,
                'line_ids': term_lines,
                'company_id': self.company_id.id,
            })

            _logger.info(
                f"Payment term created successfully: {payment_term.name} (ID: {payment_term.id})"
            )

            # Link payment term to plan
            self.payment_term_id = payment_term.id

            # Update schedules with payment term
            for schedule in self.installment_schedule_ids:
                schedule.payment_term_id = payment_term.id

            return payment_term

        except Exception as e:
            _logger.error(
                f"Error generating payment term for plan {self.name}: {str(e)}"
            )
            return False

    def action_generate_payment_term(self):
        """
        Manual action to generate payment term

        Can be called from UI button
        """
        self.ensure_one()

        if self.payment_term_id:
            raise UserError(_(
                'Payment term already exists for this plan.\n\n'
                'Payment Term: %s\n'
                'To regenerate, delete the existing payment term first.'
            ) % self.payment_term_id.name)

        payment_term = self._generate_payment_terms()

        if payment_term:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Payment Term Generated'),
                    'message': _(
                        'Payment term "%s" created successfully!\n\n'
                        '%d installment lines generated.'
                    ) % (payment_term.name, len(payment_term.line_ids)),
                    'type': 'success',
                    'sticky': False,
                }
            }
        else:
            raise UserError(_('Failed to generate payment term. Check logs for details.'))


class InstallmentSchedule(models.Model):
    """
    Extend Installment Schedule with Payment Term link (Phase 4)
    """
    _inherit = 'installment.schedule'

    payment_term_id = fields.Many2one(
        'account.payment.term',
        string='Payment Term',
        readonly=True,
        help='Odoo payment term linked to this schedule'
    )
