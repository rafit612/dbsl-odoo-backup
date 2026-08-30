# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
import logging

_logger = logging.getLogger(__name__)


class InstallmentSmsTemplate(models.Model):
    """
    SMS Templates for Installment Management Module

    Easy to manage SMS templates from UI instead of settings
    Location: Installments → Configuration → SMS Templates
    """
    _name = 'installment.sms.template'
    _description = 'SMS Template'
    _order = 'sequence, name'

    name = fields.Char(
        string='Template Name',
        required=True,
        translate=True,
        help='Name to identify this template'
    )

    template_type = fields.Selection([
        ('portal_invitation', 'Portal Invitation'),
        ('plan_confirmation', 'Plan Confirmation'),
        ('payment_received', 'Payment Received'),
        ('reminder_3d_before', 'Reminder: 3 Days Before Due'),
        ('reminder_1d_before', 'Reminder: 1 Day Before Due'),
        ('reminder_due_date', 'Reminder: Due Date'),
        ('reminder_1d_overdue', 'Reminder: 1 Day Overdue'),
        ('reminder_3d_overdue', 'Reminder: 3 Days Overdue'),
        ('reminder_7d_overdue', 'Reminder: 7 Days Overdue'),
        ('commission_earned', 'Commission Earned'),
        ('commission_withdrawal', 'Commission Withdrawal Approved'),
        ('plan_reschedule', 'Plan Rescheduled'),
        # ── v60 investment lifecycle: two audiences per event, because what a
        # customer needs to be told and what the salesperson needs to be told
        # are different messages. ──
        ('investment_funded_customer', 'Investment Funded → Customer'),
        ('investment_funded_employee', 'Investment Funded → Employee'),
        ('investment_matured_customer', 'Investment Matured → Customer'),
        ('investment_matured_employee', 'Investment Matured → Employee'),
        ('withdrawal_paid_employee', 'Withdrawal Paid → Employee'),
        ('royalty_withdrawal_paid_customer', 'Royalty Withdrawal Paid → Investor'),
        ('custom', 'Custom Template'),
    ], string='Template Type', required=True, default='custom',
       help='Type of SMS template')

    message = fields.Text(
        string='SMS Message',
        required=True,
        translate=True,
        help='SMS message template. Use variables like {customer_name}, {amount}, {due_date}, etc.'
    )

    active = fields.Boolean(
        string='Active',
        default=True,
        help='Uncheck to disable this template'
    )

    sequence = fields.Integer(
        string='Sequence',
        default=10,
        help='Display order'
    )

    available_variables = fields.Text(
        string='Available Variables',
        compute='_compute_available_variables',
        help='Variables you can use in this template'
    )

    company_id = fields.Many2one(
        'res.company',
        string='Company',
        default=lambda self: self.env.company,
        help='Leave empty for all companies'
    )

    usage_count = fields.Integer(
        string='Usage Count',
        default=0,
        readonly=True,
        help='Number of times this template was used'
    )

    last_used_date = fields.Datetime(
        string='Last Used',
        readonly=True,
        help='When this template was last used'
    )

    notes = fields.Text(
        string='Notes',
        help='Internal notes about this template'
    )

    @api.depends('template_type')
    def _compute_available_variables(self):
        """Compute available variables based on template type"""

        _investment_vars = '''
• {customer_name} - Investor's name
• {employee_name} - Employee's name (employee templates only)
• {plan_name} - Investment reference (INV/2026/000XX)
• {amount} - Invested amount
• {project_name} - Project
• {product_name} - Investment product
• {tenure} - Tenure in years
• {start_date} - Start date
• {end_date} - Maturity date
• {royalty_percent} - Royalty rate
• {company_name} - Your company name
        '''
        _withdrawal_vars = '''
• {employee_name} - Employee's name
• {customer_name} - Investor's name (investor template only)
• {reference} - Withdrawal reference
• {amount} - Amount paid
• {payment_date} - Payment date
• {payment_method} - Payment method
• {invoice_number} - Related bill number
• {journal_name} - Paid from (investor template)
• {company_name} - Your company name
        '''

        variable_map = {
            'investment_funded_customer': _investment_vars,
            'investment_funded_employee': _investment_vars,
            'investment_matured_customer': _investment_vars,
            'investment_matured_employee': _investment_vars,
            'withdrawal_paid_employee': _withdrawal_vars,
            'royalty_withdrawal_paid_customer': _withdrawal_vars,
            'portal_invitation': '''
• {customer_name} - Customer's name
• {partner_name} - Partner's name
• {email} - Email address (username)
• {signup_url} - Password setup link
• {portal_url} - Portal home URL
• {company_name} - Your company name
            ''',
            'plan_confirmation': '''
• {customer_name} - Customer's name
• {plan_name} - Plan number (INS00XXX)
• {total_amount} - Total plan amount
• {monthly_amount} - Monthly installment
• {duration} - Number of months
• {start_date} - Plan start date
• {company_name} - Your company name
            ''',
            'payment_received': '''
• {customer_name} - Customer's name
• {plan_name} - Plan number
• {amount} - Payment amount received
• {payment_date} - Date of payment
• {payment_type} - Payment type/method
• {remaining} - Remaining balance
• {company_name} - Your company name
            ''',
            'reminder_3d_before': '''
• {customer_name} - Customer's name
• {plan_name} - Plan number
• {amount} - Installment amount
• {due_date} - Due date
• {payment_url} - Payment portal link
• {company_name} - Your company name
            ''',
            'reminder_1d_before': '''
• {customer_name} - Customer's name
• {plan_name} - Plan number
• {amount} - Installment amount
• {due_date} - Due date
• {payment_url} - Payment portal link
• {company_name} - Your company name
            ''',
            'reminder_due_date': '''
• {customer_name} - Customer's name
• {plan_name} - Plan number
• {amount} - Installment amount
• {due_date} - Due date
• {payment_url} - Payment portal link
• {company_name} - Your company name
            ''',
            'reminder_1d_overdue': '''
• {customer_name} - Customer's name
• {plan_name} - Plan number
• {amount} - Original amount
• {due_date} - Original due date
• {late_fee} - Late fee amount
• {total_due} - Total amount due
• {payment_url} - Payment portal link
• {company_name} - Your company name
            ''',
            'reminder_3d_overdue': '''
• {customer_name} - Customer's name
• {plan_name} - Plan number
• {amount} - Original amount
• {due_date} - Original due date
• {late_fee} - Late fee amount
• {total_due} - Total amount due
• {days_overdue} - Days overdue
• {payment_url} - Payment portal link
• {company_name} - Your company name
            ''',
            'reminder_7d_overdue': '''
• {customer_name} - Customer's name
• {plan_name} - Plan number
• {amount} - Original amount
• {due_date} - Original due date
• {late_fee} - Late fee amount
• {total_due} - Total amount due
• {days_overdue} - Days overdue
• {payment_url} - Payment portal link
• {company_name} - Your company name
            ''',
            'commission_earned': '''
• {employee_name} - Employee's name
• {commission_amount} - Commission earned
• {customer_name} - Customer's name
• {plan_name} - Plan number
• {sale_amount} - Sale amount
• {company_name} - Your company name
            ''',
            'commission_withdrawal': '''
• {employee_name} - Employee's name
• {withdrawal_amount} - Withdrawal amount
• {payment_method} - Payment method
• {payment_date} - Payment date
• {company_name} - Your company name
            ''',
            'plan_reschedule': '''
• {customer_name} - Customer's name
• {plan_name} - Plan number
• {old_date} - Old schedule date
• {new_date} - New schedule date
• {reason} - Reschedule reason
• {company_name} - Your company name
            ''',
            'custom': '''
• {customer_name} - Customer's name
• {plan_name} - Plan number
• {amount} - Amount
• {date} - Date
• {company_name} - Your company name
            ''',
        }

        for template in self:
            template.available_variables = variable_map.get(
                template.template_type,
                variable_map['custom']
            )

    @api.constrains('template_type', 'company_id')
    def _check_unique_template_type(self):
        """Ensure only one active template per type per company"""
        for template in self:
            if template.active and template.template_type != 'custom':
                domain = [
                    ('template_type', '=', template.template_type),
                    ('active', '=', True),
                    ('id', '!=', template.id),
                ]

                if template.company_id:
                    domain.append(('company_id', '=', template.company_id.id))
                else:
                    domain.append(('company_id', '=', False))

                existing = self.search(domain, limit=1)
                if existing:
                    raise ValidationError(_(
                        'An active template of type "%s" already exists for this company.\n'
                        'Please deactivate the existing template first or use a different type.'
                    ) % dict(self._fields['template_type'].selection)[template.template_type])

    def action_preview_sms(self):
        """Preview SMS with sample data"""
        self.ensure_one()

        sample_data = {
            'customer_name': 'John Doe',
            'partner_name': 'John Doe',
            'email': 'john.doe@example.com',
            'signup_url': 'http://example.com/web/signup?token=XXXXX',
            'portal_url': 'http://example.com/my',
            'plan_name': 'INS00123',
            'total_amount': '5,000,000 BDT',
            'monthly_amount': '320,833 BDT',
            'amount': '320,833 BDT',
            'duration': '12 months',
            'start_date': '01-Dec-2025',
            'due_date': '01-Dec-2025',
            'payment_date': '03-Nov-2025',
            'payment_type': 'Cash',
            'payment_method': 'Bank Transfer',
            'remaining': '4,679,167 BDT',
            'payment_url': 'http://example.com/my/installment/123',
            'late_fee': '5,000 BDT',
            'total_due': '325,833 BDT',
            'days_overdue': '7',
            'employee_name': 'Sarah Ahmed',
            'commission_amount': '100,000 BDT',
            'sale_amount': '5,000,000 BDT',
            'withdrawal_amount': '50,000 BDT',
            'old_date': '01-Dec-2025',
            'new_date': '15-Dec-2025',
            'reason': 'Customer request',
            'company_name': self.env.company.name or 'ABC Company',
        }

        try:
            preview_message = self.message.format(**sample_data)
        except KeyError as e:
            preview_message = f"Error: Variable {e} not found in sample data.\n\nOriginal template:\n{self.message}"

        return {
            'type': 'ir.actions.act_window',
            'name': _('SMS Preview'),
            'res_model': 'installment.sms.template.preview',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_template_id': self.id,
                'default_preview_message': preview_message,
            }
        }

    def get_template_message(self, template_type):
        """
        Get template message by type

        Args:
            template_type: Template type to search for

        Returns:
            str: Template message or False
        """
        template = self.search([
            ('template_type', '=', template_type),
            ('active', '=', True),
            ('company_id', 'in', [self.env.company.id, False])
        ], limit=1)

        if template:
            # Update usage stats
            template.sudo().write({
                'usage_count': template.usage_count + 1,
                'last_used_date': fields.Datetime.now(),
            })
            return template.message

        return False


class InstallmentSmsTemplatePreview(models.TransientModel):
    """Wizard to preview SMS template"""
    _name = 'installment.sms.template.preview'
    _description = 'SMS Template Preview'

    template_id = fields.Many2one(
        'installment.sms.template',
        string='Template',
        readonly=True
    )

    preview_message = fields.Text(
        string='Preview',
        readonly=True,
        help='Preview of SMS with sample data'
    )

    character_count = fields.Integer(
        string='Characters',
        compute='_compute_character_count'
    )

    sms_count = fields.Integer(
        string='SMS Parts',
        compute='_compute_character_count',
        help='Number of SMS parts (1 SMS = 160 characters)'
    )

    @api.depends('preview_message')
    def _compute_character_count(self):
        for record in self:
            if record.preview_message:
                record.character_count = len(record.preview_message)
                record.sms_count = (len(record.preview_message) // 160) + 1
            else:
                record.character_count = 0
                record.sms_count = 0
