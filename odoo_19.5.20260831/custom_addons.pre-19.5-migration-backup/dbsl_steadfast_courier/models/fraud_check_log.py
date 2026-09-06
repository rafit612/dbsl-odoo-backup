# -*- coding: utf-8 -*-

from odoo import models, fields, api, _


class FraudCheckLog(models.Model):
    _name = 'fraud.check.log'
    _description = 'Fraud Check Log'
    _order = 'check_date desc'
    _rec_name = 'display_name'

    # Basic Information
    display_name = fields.Char(string='Log Entry', compute='_compute_display_name', store=True)
    phone_number = fields.Char(string='Phone Number', required=True)
    check_date = fields.Datetime(string='Check Date', default=fields.Datetime.now, required=True)

    # Results
    risk_level = fields.Selection([
        ('low', '🟢 Low Risk'),
        ('medium', '🟡 Medium Risk'),
        ('high', '🔴 High Risk'),
        ('unknown', '⚪ Unknown')
    ], string='Risk Level', required=True)

    total_parcels = fields.Integer(string='Total Parcels', default=0)
    total_delivered = fields.Integer(string='Total Delivered', default=0)
    total_cancelled = fields.Integer(string='Total Cancelled', default=0)

    # Status
    check_status = fields.Selection([
        ('success', 'Success'),
        ('failed', 'Failed')
    ], string='Check Status', required=True)

    error_message = fields.Text(string='Error Message')

    # API Response
    api_response = fields.Text(string='Full API Response')

    # Relations
    config_id = fields.Many2one('fraud.check.configuration', string='Configuration Used')
    user_id = fields.Many2one('res.users', string='Checked By', default=lambda self: self.env.user, required=True)
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    # Related Records
    sale_order_id = fields.Many2one('sale.order', string='Sale Order')
    consignment_model = fields.Selection([
        ('steadfast.consignment', 'Steadfast'),
        ('pathao.consignment', 'Pathao'),
        ('redx.consignment', 'RedX')
    ], string='Consignment Type')
    consignment_id = fields.Integer(string='Consignment ID')
    consignment_name = fields.Char(string='Consignment Reference')

    # Performance
    response_time = fields.Float(string='Response Time (seconds)', digits=(10, 3))

    @api.depends('phone_number', 'check_date', 'risk_level')
    def _compute_display_name(self):
        """Compute display name for the log entry"""
        for record in self:
            if record.phone_number and record.check_date:
                risk_icons = {
                    'low': '🟢',
                    'medium': '🟡',
                    'high': '🔴',
                    'unknown': '⚪'
                }
                risk_icon = risk_icons.get(record.risk_level, '❓')
                record.display_name = f"{risk_icon} {record.phone_number} - {record.check_date.strftime('%Y-%m-%d %H:%M')}"
            else:
                record.display_name = 'Fraud Check Log'

    def action_view_related_record(self):
        """Open the related record (sale order or consignment)"""
        self.ensure_one()

        if self.sale_order_id:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Related Sale Order'),
                'res_model': 'sale.order',
                'res_id': self.sale_order_id.id,
                'view_mode': 'form',
                'target': 'current',
            }
        elif self.consignment_model and self.consignment_id:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Related Consignment'),
                'res_model': self.consignment_model,
                'res_id': self.consignment_id,
                'view_mode': 'form',
                'target': 'current',
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Related Record'),
                    'message': _('No related record found for this fraud check.'),
                    'type': 'info',
                }
            }

    @api.model
    def create_log_entry(self, phone_number, risk_level, total_parcels, total_delivered,
                        total_cancelled, check_status, config_id=None, error_message=None,
                        api_response=None, response_time=None, sale_order=None,
                        consignment_model=None, consignment_id=None, consignment_name=None):
        """Create a fraud check log entry"""

        vals = {
            'phone_number': phone_number,
            'risk_level': risk_level,
            'total_parcels': total_parcels,
            'total_delivered': total_delivered,
            'total_cancelled': total_cancelled,
            'check_status': check_status,
        }

        # Optional fields
        if config_id:
            vals['config_id'] = config_id
        if error_message:
            vals['error_message'] = error_message
        if api_response:
            vals['api_response'] = api_response
        if response_time:
            vals['response_time'] = response_time
        if sale_order:
            vals['sale_order_id'] = sale_order.id if hasattr(sale_order, 'id') else sale_order
        if consignment_model:
            vals['consignment_model'] = consignment_model
        if consignment_id:
            vals['consignment_id'] = consignment_id
        if consignment_name:
            vals['consignment_name'] = consignment_name

        return self.create(vals)

    def action_recheck_phone(self):
        """Re-run fraud check for this phone number"""
        self.ensure_one()

        # Get active fraud check configuration
        fraud_config = self.env['fraud.check.configuration'].get_active_config()
        if not fraud_config:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Configuration Missing'),
                    'message': _('No active fraud check configuration found.'),
                    'type': 'danger',
                }
            }

        # Find a model that has fraud check capability and use it to re-check
        # We'll use the fraud check mixin directly
        fraud_mixin = self.env['fraud.check.mixin']
        try:
            # Temporarily set the phone number for checking
            fraud_mixin_temp = fraud_mixin.sudo()
            fraud_mixin_temp.recipient_phone = self.phone_number
            result = fraud_mixin_temp.action_fraud_check()

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('✅ Re-check Complete'),
                    'message': _('Fraud check has been re-run for %s. Check the latest log entry.') % self.phone_number,
                    'type': 'success',
                }
            }
        except Exception as e:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Re-check Failed'),
                    'message': _('Failed to re-check phone number: %s') % str(e),
                    'type': 'danger',
                }
            }