# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging
import base64

_logger = logging.getLogger(__name__)


class CustomerMassCommunicationWizard(models.TransientModel):
    _name = 'customer.mass.communication.wizard'
    _description = 'Customer Mass Communication Wizard'

    # ========================================================================
    # FILTERS
    # ========================================================================

    classification_filter = fields.Selection([
        ('fully_paid_on_time', 'Fully Paid On Time'),
        ('paying_on_time', 'Currently Paying On Time'),
        ('defaulter', 'Defaulter'),
        ('partial_defaulter', 'Partial Defaulter'),
        ('non_payer', 'Non-Payer'),
        ('late_payer', 'Late Payer'),
        ('chronic_late', 'Chronic Late Payer'),
        ('repeat_customer', 'Repeat Customer'),
        ('all_defaulters', 'All Defaulters (Default + Partial + Non-Payer)'),
        ('all_good', 'All Good Standing'),
    ], string='Classification', required=True, default='defaulter')

    product_filter_ids = fields.Many2many(
        'product.product',
        'mass_comm_product_rel',
        'wizard_id', 'product_id',
        string='Filter by Products',
        help='Only include customers who have plans with these products')

    employee_filter_ids = fields.Many2many(
        'hr.employee',
        'mass_comm_employee_rel',
        'wizard_id', 'employee_id',
        string='Filter by Salesperson',
        help='Only include customers assigned to these salespersons')

    # ========================================================================
    # COMPUTED PARTNERS
    # ========================================================================

    partner_ids = fields.Many2many(
        'res.partner',
        'mass_comm_partner_rel',
        'wizard_id', 'partner_id',
        string='Selected Customers',
        compute='_compute_partner_ids',
        store=True, readonly=False)

    partner_count = fields.Integer(
        string='Customer Count',
        compute='_compute_partner_count')

    # ========================================================================
    # ACTION TYPE
    # ========================================================================

    action_type = fields.Selection([
        ('sms', 'Send Mass SMS'),
        ('email', 'Send Mass Email'),
        ('salesperson_email', 'Send Defaulter Report to Salespersons'),
        ('download_pdf', 'Download Customer List PDF'),
        ('salesperson_pdf', 'Download Salesperson Performance PDF'),
    ], string='Action', required=True, default='sms')

    # ========================================================================
    # SMS FIELDS
    # ========================================================================

    sms_body = fields.Text(
        string='SMS Message',
        default=lambda self: self._default_sms_body(),
        help='Variables: {customer_name}, {classification}, {overdue_count}, '
             '{total_amount}, {paid_amount}, {company_name}')

    # ========================================================================
    # EMAIL FIELDS
    # ========================================================================

    email_subject = fields.Char(string='Email Subject')
    email_body = fields.Html(string='Email Body')
    mail_template_id = fields.Many2one(
        'mail.template',
        string='Email Template',
        domain="[('model_id.model', '=', 'res.partner')]")

    # ========================================================================
    # PDF OPTIONS
    # ========================================================================

    include_payment_details = fields.Boolean(
        string='Include Payment Details', default=True)
    include_product_info = fields.Boolean(
        string='Include Product Info', default=False)

    # ========================================================================
    # DEFAULT VALUES
    # ========================================================================

    def _default_sms_body(self):
        return (
            'Hi {customer_name}, This is a reminder regarding your '
            'installment payments. You have {overdue_count} overdue '
            'installment(s). Please make your payment at the earliest. '
            '- {company_name}'
        )

    # ========================================================================
    # COMPUTE METHODS
    # ========================================================================

    @api.depends('classification_filter', 'product_filter_ids', 'employee_filter_ids')
    def _compute_partner_ids(self):
        for wizard in self:
            domain = [('installment_plan_ids', '!=', False)]

            # Classification filter
            clf = wizard.classification_filter
            if clf == 'all_defaulters':
                domain.append(('payment_classification', 'in',
                               ['defaulter', 'partial_defaulter', 'non_payer']))
            elif clf == 'all_good':
                domain.append(('payment_classification', 'in',
                               ['fully_paid_on_time', 'paying_on_time', 'repeat_customer']))
            elif clf:
                domain.append(('payment_classification', '=', clf))

            partners = self.env['res.partner'].search(domain)

            # Product filter
            if wizard.product_filter_ids:
                product_ids = wizard.product_filter_ids.ids
                plans = self.env['installment.plan'].search([
                    ('product_line_ids.product_id', 'in', product_ids),
                    ('state', 'in', ['confirmed', 'in_progress', 'completed']),
                ])
                partners = partners.filtered(
                    lambda p: p.id in plans.mapped('partner_id').ids)

            # Employee filter
            if wizard.employee_filter_ids:
                emp_ids = wizard.employee_filter_ids.ids
                plans = self.env['installment.plan'].search([
                    ('employee_id', 'in', emp_ids),
                    ('state', 'in', ['confirmed', 'in_progress', 'completed']),
                ])
                partners = partners.filtered(
                    lambda p: p.id in plans.mapped('partner_id').ids)

            wizard.partner_ids = partners

    @api.depends('partner_ids')
    def _compute_partner_count(self):
        for wizard in self:
            wizard.partner_count = len(wizard.partner_ids)

    # ========================================================================
    # ACTION METHODS
    # ========================================================================

    def action_execute(self):
        """Execute the selected action"""
        self.ensure_one()

        if not self.partner_ids:
            raise UserError(_('No customers match the selected filters.'))

        if self.action_type == 'sms':
            return self._action_send_mass_sms()
        elif self.action_type == 'email':
            return self._action_send_mass_email()
        elif self.action_type == 'salesperson_email':
            return self._action_send_salesperson_defaulter_email()
        elif self.action_type == 'download_pdf':
            return self._action_download_customer_list_pdf()
        elif self.action_type == 'salesperson_pdf':
            return self._action_download_salesperson_performance_pdf()

    def _action_send_mass_sms(self):
        """Send mass SMS to selected customers"""
        self.ensure_one()

        if not self.sms_body:
            raise UserError(_('Please enter an SMS message.'))

        sent = 0
        failed = 0
        company_name = self.env.company.name

        for partner in self.partner_ids:
            if not partner.phone:
                failed += 1
                continue

            try:
                # Format message with partner data
                message = self.sms_body.format(
                    customer_name=partner.name or '',
                    classification=dict(
                        partner._fields['payment_classification'].selection
                    ).get(partner.payment_classification, ''),
                    overdue_count=partner.total_overdue_count or 0,
                    total_amount=partner.total_installment_amount or 0,
                    paid_amount=partner.total_paid_amount or 0,
                    company_name=company_name,
                )

                # Log SMS
                self.env['installment.sms.log'].create({
                    'partner_id': partner.id,
                    'phone_number': partner.phone,
                    'message': message,
                    'sms_type': 'other',
                    'state': 'sent',
                })

                # Use Odoo SMS
                partner._message_sms(
                    body=message,
                    partner_ids=partner.ids,
                )

                sent += 1
            except Exception as e:
                _logger.error(f"SMS failed for {partner.name}: {str(e)}")
                failed += 1

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Mass SMS Sent'),
                'message': _('Sent: %d, Failed: %d') % (sent, failed),
                'type': 'success' if failed == 0 else 'warning',
                'sticky': True,
            }
        }

    def _action_send_mass_email(self):
        """Send mass email to selected customers"""
        self.ensure_one()

        if not self.email_subject and not self.mail_template_id:
            raise UserError(_('Please enter an email subject or select a template.'))

        sent = 0
        failed = 0

        for partner in self.partner_ids:
            if not partner.email:
                failed += 1
                continue

            try:
                if self.mail_template_id:
                    self.mail_template_id.send_mail(partner.id, force_send=True)
                else:
                    partner.message_post(
                        subject=self.email_subject,
                        body=self.email_body,
                        message_type='email',
                        subtype_xmlid='mail.mt_comment',
                        email_from=self.env.company.email or '',
                        partner_ids=partner.ids,
                    )
                sent += 1
            except Exception as e:
                _logger.error(f"Email failed for {partner.name}: {str(e)}")
                failed += 1

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Mass Email Sent'),
                'message': _('Sent: %d, Failed: %d') % (sent, failed),
                'type': 'success' if failed == 0 else 'warning',
                'sticky': True,
            }
        }

    def _action_send_salesperson_defaulter_email(self):
        """Group defaulters by employee, generate PDF per salesperson, email with attachment"""
        self.ensure_one()

        # Group partners by their salesperson
        employee_partners = {}
        for partner in self.partner_ids:
            plans = self.env['installment.plan'].search([
                ('partner_id', '=', partner.id),
                ('employee_id', '!=', False),
                ('state', 'in', ['confirmed', 'in_progress', 'completed']),
            ])
            for plan in plans:
                emp = plan.employee_id
                if emp.id not in employee_partners:
                    employee_partners[emp.id] = {
                        'employee': emp,
                        'partners': self.env['res.partner'],
                    }
                employee_partners[emp.id]['partners'] |= partner

        sent = 0
        for emp_data in employee_partners.values():
            emp = emp_data['employee']
            partners = emp_data['partners']

            # Get employee's related partner for emailing
            emp_partner = emp.work_contact_id or emp.user_id.partner_id if emp.user_id else False
            if not emp_partner:
                continue

            email_to = emp.work_email or (emp_partner.email if emp_partner else False)
            if not email_to:
                continue

            try:
                # Generate PDF for this salesperson's customers
                report = self.env.ref(
                    'installment_management.report_customer_analytics_list')
                pdf_content, _ = report.sudo()._render_qweb_pdf(
                    report.report_name,
                    res_ids=partners.ids,
                    data={
                        'classification_title': 'Defaulter Report',
                        'include_payment_details': True,
                        'include_product_info': self.include_product_info,
                    }
                )

                # Create attachment
                attachment = self.env['ir.attachment'].create({
                    'name': f'Defaulter_Report_{emp.name}.pdf',
                    'type': 'binary',
                    'datas': base64.b64encode(pdf_content),
                    'mimetype': 'application/pdf',
                })

                # Send email
                mail_values = {
                    'subject': _('Defaulter Report - %s') % emp.name,
                    'body_html': _(
                        '<p>Dear %s,</p>'
                        '<p>Please find attached the defaulter report for your customers. '
                        'You have <strong>%d</strong> customer(s) requiring attention.</p>'
                        '<p>Best regards,<br/>%s</p>'
                    ) % (emp.name, len(partners), self.env.company.name),
                    'email_to': email_to,
                    'attachment_ids': [(4, attachment.id)],
                }
                mail = self.env['mail.mail'].sudo().create(mail_values)
                mail.send()
                sent += 1
            except Exception as e:
                _logger.error(
                    f"Salesperson email failed for {emp.name}: {str(e)}")

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Salesperson Emails Sent'),
                'message': _('Sent reports to %d salesperson(s).') % sent,
                'type': 'success',
                'sticky': True,
            }
        }

    def _action_download_customer_list_pdf(self):
        """Render customer list PDF and return download"""
        self.ensure_one()

        clf_label = dict(
            self._fields['classification_filter'].selection
        ).get(self.classification_filter, 'All')

        report = self.env.ref(
            'installment_management.report_customer_analytics_list')
        pdf_content, _ = report.sudo()._render_qweb_pdf(
            report.report_name,
            res_ids=self.partner_ids.ids,
            data={
                'classification_title': clf_label,
                'include_payment_details': self.include_payment_details,
                'include_product_info': self.include_product_info,
            }
        )

        # Create attachment for download
        attachment = self.env['ir.attachment'].create({
            'name': f'Customer_Analytics_{clf_label}.pdf',
            'type': 'binary',
            'datas': base64.b64encode(pdf_content),
            'mimetype': 'application/pdf',
            'res_model': 'customer.mass.communication.wizard',
            'res_id': self.id,
        })

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'new',
        }

    def _action_download_salesperson_performance_pdf(self):
        """Render salesperson performance PDF"""
        self.ensure_one()

        # Get employees from filter or all with plans
        if self.employee_filter_ids:
            employee_ids = self.employee_filter_ids.ids
        else:
            plans = self.env['installment.plan'].search([
                ('employee_id', '!=', False),
                ('state', 'in', ['confirmed', 'in_progress', 'completed']),
            ])
            employee_ids = list(set(plans.mapped('employee_id').ids))

        if not employee_ids:
            raise UserError(_('No salespersons found.'))

        report = self.env.ref(
            'installment_management.report_salesperson_performance')
        pdf_content, _ = report.sudo()._render_qweb_pdf(
            report.report_name,
            res_ids=employee_ids,
            data={
                'include_product_info': self.include_product_info,
            }
        )

        attachment = self.env['ir.attachment'].create({
            'name': 'Salesperson_Performance_Report.pdf',
            'type': 'binary',
            'datas': base64.b64encode(pdf_content),
            'mimetype': 'application/pdf',
            'res_model': 'customer.mass.communication.wizard',
            'res_id': self.id,
        })

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'new',
        }
