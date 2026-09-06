# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError, UserError
import requests
import logging

_logger = logging.getLogger(__name__)


class FraudCheckConfiguration(models.Model):
    _name = 'fraud.check.configuration'
    _description = 'Fraud Check API Configuration'
    _rec_name = 'name'

    name = fields.Char(string='Configuration Name', required=True, default='FraudChecker.link API')

    # API Configuration
    api_url = fields.Char(string='API URL', required=True,
                         default='https://fraudchecker.link/api/v1/qc/',
                         help='Base URL for the fraud check API')
    api_key = fields.Char(string='API Key', required=True,
                         help='Your API key from https://fraudchecker.link/')

    # Status
    is_active = fields.Boolean(string='Active', default=True,
                              help='Enable/disable fraud checking')

    # Test Configuration
    last_test_date = fields.Datetime(string='Last Test Date', readonly=True)
    last_test_status = fields.Selection([
        ('success', 'Success'),
        ('failed', 'Failed'),
        ('not_tested', 'Not Tested')
    ], string='Last Test Status', default='not_tested', readonly=True)
    last_test_message = fields.Text(string='Last Test Message', readonly=True)

    # Statistics
    total_checks = fields.Integer(string='Total Checks', default=0, readonly=True)
    successful_checks = fields.Integer(string='Successful Checks', default=0, readonly=True)
    failed_checks = fields.Integer(string='Failed Checks', default=0, readonly=True)

    company_id = fields.Many2one('res.company', string='Company',
                                default=lambda self: self.env.company)

    @api.constrains('is_active')
    def _check_single_active_config(self):
        """Ensure only one configuration is active at a time"""
        for record in self:
            if record.is_active:
                other_active = self.search([
                    ('is_active', '=', True),
                    ('id', '!=', record.id),
                    ('company_id', '=', record.company_id.id)
                ])
                if other_active:
                    raise ValidationError(_('Only one fraud check configuration can be active per company.'))

    def action_test_connection(self):
        """Test the fraud check API connection"""
        self.ensure_one()

        if not self.api_url or not self.api_key:
            raise UserError(_('Please configure API URL and API Key first.'))

        try:
            # Test with a dummy phone number
            headers = {
                'Authorization': f'Bearer {self.api_key}',
                'Content-Type': 'application/x-www-form-urlencoded'
            }

            test_data = {
                'phone': '01700000000'  # Test phone number
            }

            response = requests.post(
                self.api_url,
                headers=headers,
                data=test_data,
                timeout=30
            )

            if response.status_code == 200:
                # Update test results
                self.write({
                    'last_test_date': fields.Datetime.now(),
                    'last_test_status': 'success',
                    'last_test_message': 'API connection successful'
                })

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Connection Test Successful'),
                        'message': _('Fraud check API is working properly.'),
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                error_message = f'API returned status code: {response.status_code}'
                self.write({
                    'last_test_date': fields.Datetime.now(),
                    'last_test_status': 'failed',
                    'last_test_message': error_message
                })

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Connection Test Failed'),
                        'message': error_message,
                        'type': 'danger',
                        'sticky': True,
                    }
                }

        except requests.exceptions.RequestException as e:
            error_message = f'Connection failed: {str(e)}'
            self.write({
                'last_test_date': fields.Datetime.now(),
                'last_test_status': 'failed',
                'last_test_message': error_message
            })

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Connection Test Failed'),
                    'message': error_message,
                    'type': 'danger',
                    'sticky': True,
                }
            }

    def increment_check_counter(self, success=True):
        """Increment fraud check counters"""
        self.ensure_one()
        if success:
            self.successful_checks += 1
        else:
            self.failed_checks += 1
        self.total_checks += 1

    @api.model
    def get_active_config(self):
        """Get the active fraud check configuration"""
        return self.search([
            ('is_active', '=', True),
            ('company_id', '=', self.env.company.id)
        ], limit=1)