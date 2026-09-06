# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
import logging
import json
from datetime import datetime, timedelta

_logger = logging.getLogger(__name__)


class WebhookLog(models.Model):
    _name = 'webhook.log'
    _description = 'Webhook Activity Log'
    _order = 'create_date desc'
    _rec_name = 'display_name'

    # Basic Information
    display_name = fields.Char(string='Log Entry', compute='_compute_display_name', store=True)
    webhook_provider = fields.Selection([
        ('steadfast', 'Steadfast Courier'),
        ('pathao', 'Pathao Courier'),
        ('redx', 'RedX Courier'),
    ], string='Webhook Provider', required=True, index=True)

    endpoint = fields.Char(string='Webhook Endpoint', required=True, index=True)
    method = fields.Selection([
        ('GET', 'GET'),
        ('POST', 'POST'),
        ('PUT', 'PUT'),
        ('PATCH', 'PATCH'),
        ('DELETE', 'DELETE'),
    ], string='HTTP Method', default='POST', required=True)

    # Request Information
    request_headers = fields.Text(string='Request Headers')
    request_body = fields.Text(string='Request Body')
    request_ip = fields.Char(string='Request IP Address', index=True)
    user_agent = fields.Char(string='User Agent')

    # Response Information
    status_code = fields.Integer(string='Response Status Code', index=True)
    response_headers = fields.Text(string='Response Headers')
    response_body = fields.Text(string='Response Body')
    response_time = fields.Float(string='Response Time (seconds)', digits=(10, 4))

    # Processing Information
    processing_status = fields.Selection([
        ('success', 'Success'),
        ('warning', 'Warning'),
        ('error', 'Error'),
    ], string='Processing Status', default='success', index=True)
    error_message = fields.Text(string='Error Message')
    processing_details = fields.Text(string='Processing Details')

    # Related Records
    consignment_id = fields.Char(string='Consignment ID', index=True)
    merchant_order_id = fields.Char(string='Merchant Order ID', index=True)
    event_type = fields.Char(string='Event Type', index=True)

    # Steadfast Relations
    steadfast_consignment_id = fields.Many2one('steadfast.consignment', string='Steadfast Consignment', ondelete='set null')

    # Pathao Relations
    pathao_consignment_id = fields.Many2one('pathao.consignment', string='Pathao Consignment', ondelete='set null')

    # RedX Relations
    redx_consignment_id = fields.Many2one('redx.consignment', string='RedX Consignment', ondelete='set null')

    # Computed Fields
    is_successful = fields.Boolean(string='Is Successful', compute='_compute_is_successful', store=True)
    has_error = fields.Boolean(string='Has Error', compute='_compute_has_error', store=True)
    formatted_request_body = fields.Text(string='Formatted Request', compute='_compute_formatted_json')
    formatted_response_body = fields.Text(string='Formatted Response', compute='_compute_formatted_json')

    # Company
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    @api.depends('webhook_provider', 'endpoint', 'event_type', 'consignment_id')
    def _compute_display_name(self):
        for record in self:
            provider_name = dict(record._fields['webhook_provider'].selection).get(record.webhook_provider, record.webhook_provider or 'Unknown')
            if record.event_type and record.consignment_id:
                record.display_name = f"{provider_name}: {record.event_type} - {record.consignment_id}"
            elif record.consignment_id:
                record.display_name = f"{provider_name}: {record.consignment_id}"
            elif record.event_type:
                record.display_name = f"{provider_name}: {record.event_type}"
            else:
                record.display_name = f"{provider_name}: {record.endpoint}"

    @api.depends('status_code', 'processing_status')
    def _compute_is_successful(self):
        for record in self:
            record.is_successful = (200 <= (record.status_code or 0) <= 299) and record.processing_status == 'success'

    @api.depends('processing_status', 'error_message')
    def _compute_has_error(self):
        for record in self:
            record.has_error = record.processing_status == 'error' or bool(record.error_message)

    @api.depends('request_body', 'response_body')
    def _compute_formatted_json(self):
        for record in self:
            # Format request body
            if record.request_body:
                try:
                    if record.request_body.strip().startswith(('{', '[')):
                        parsed = json.loads(record.request_body)
                        record.formatted_request_body = json.dumps(parsed, indent=2)
                    else:
                        record.formatted_request_body = record.request_body
                except (json.JSONDecodeError, ValueError):
                    record.formatted_request_body = record.request_body
            else:
                record.formatted_request_body = ''

            # Format response body
            if record.response_body:
                try:
                    if record.response_body.strip().startswith(('{', '[')):
                        parsed = json.loads(record.response_body)
                        record.formatted_response_body = json.dumps(parsed, indent=2)
                    else:
                        record.formatted_response_body = record.response_body
                except (json.JSONDecodeError, ValueError):
                    record.formatted_response_body = record.response_body
            else:
                record.formatted_response_body = ''

    @api.model
    def create_webhook_log(self, provider, endpoint, method='POST', request_headers=None, request_body=None,
                          request_ip=None, user_agent=None, status_code=None, response_headers=None,
                          response_body=None, response_time=None, processing_status='success',
                          error_message=None, processing_details=None, consignment_id=None,
                          merchant_order_id=None, event_type=None, related_record=None):
        """
        Convenient method to create webhook log entries

        Args:
            provider (str): Webhook provider ('steadfast', 'pathao', 'redx')
            endpoint (str): The webhook endpoint that was called
            method (str): HTTP method (default: 'POST')
            request_headers (dict): Request headers
            request_body (str/dict): Request body content
            request_ip (str): Client IP address
            user_agent (str): User agent string
            status_code (int): HTTP response status code
            response_headers (dict): Response headers
            response_body (str/dict): Response body content
            response_time (float): Response time in seconds
            processing_status (str): Processing status ('success', 'warning', 'error')
            error_message (str): Error message if any
            processing_details (str): Additional processing details
            consignment_id (str): Related consignment ID
            merchant_order_id (str): Related merchant order ID
            event_type (str): Type of webhook event
            related_record: Related record object (consignment)

        Returns:
            webhook.log: Created log record
        """
        try:
            # Prepare data
            values = {
                'webhook_provider': provider,
                'endpoint': endpoint,
                'method': method,
                'request_ip': request_ip,
                'user_agent': user_agent,
                'status_code': status_code,
                'response_time': response_time,
                'processing_status': processing_status,
                'error_message': error_message,
                'processing_details': processing_details,
                'consignment_id': consignment_id,
                'merchant_order_id': merchant_order_id,
                'event_type': event_type,
            }

            # Handle headers
            if request_headers:
                if isinstance(request_headers, dict):
                    values['request_headers'] = json.dumps(request_headers, indent=2)
                else:
                    values['request_headers'] = str(request_headers)

            if response_headers:
                if isinstance(response_headers, dict):
                    values['response_headers'] = json.dumps(response_headers, indent=2)
                else:
                    values['response_headers'] = str(response_headers)

            # Handle request body
            if request_body:
                if isinstance(request_body, (dict, list)):
                    values['request_body'] = json.dumps(request_body)
                else:
                    values['request_body'] = str(request_body)

            # Handle response body
            if response_body:
                if isinstance(response_body, (dict, list)):
                    values['response_body'] = json.dumps(response_body)
                else:
                    values['response_body'] = str(response_body)

            # Link to related records
            if related_record:
                if hasattr(related_record, '_name'):
                    if related_record._name == 'steadfast.consignment':
                        values['steadfast_consignment_id'] = related_record.id
                    elif related_record._name == 'pathao.consignment':
                        values['pathao_consignment_id'] = related_record.id
                    elif related_record._name == 'redx.consignment':
                        values['redx_consignment_id'] = related_record.id

            # Create log entry
            return self.create(values)

        except Exception as e:
            _logger.error(f"Failed to create webhook log: {str(e)}")
            # Try to create a minimal log entry
            try:
                return self.create({
                    'webhook_provider': provider,
                    'endpoint': endpoint,
                    'method': method,
                    'processing_status': 'error',
                    'error_message': f'Failed to create webhook log: {str(e)}',
                    'status_code': status_code,
                })
            except Exception:
                # If even minimal log creation fails, just log the error
                _logger.error(f"Critical: Could not create webhook log entry at all")
                return self.env['webhook.log']

    def action_view_related_record(self):
        """Open the related consignment record"""
        if self.steadfast_consignment_id:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Steadfast Consignment'),
                'res_model': 'steadfast.consignment',
                'res_id': self.steadfast_consignment_id.id,
                'view_mode': 'form',
                'target': 'current',
            }
        elif self.pathao_consignment_id:
            return {
                'type': 'ir.actions.act_window',
                'name': _('Pathao Consignment'),
                'res_model': 'pathao.consignment',
                'res_id': self.pathao_consignment_id.id,
                'view_mode': 'form',
                'target': 'current',
            }
        elif self.redx_consignment_id:
            return {
                'type': 'ir.actions.act_window',
                'name': _('RedX Consignment'),
                'res_model': 'redx.consignment',
                'res_id': self.redx_consignment_id.id,
                'view_mode': 'form',
                'target': 'current',
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': _('No related consignment record found.'),
                    'type': 'warning',
                }
            }

    def action_retry_webhook(self):
        """Retry processing the webhook (for debugging purposes)"""
        # This would be implemented based on specific webhook logic
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': _('Webhook retry functionality would be implemented here.'),
                'type': 'info',
            }
        }

    @api.model
    def cleanup_old_logs(self, days_to_keep=30):
        """Clean up old webhook logs to prevent database bloat"""
        cutoff_date = fields.Datetime.now() - timedelta(days=days_to_keep)
        old_logs = self.search([('create_date', '<', cutoff_date)])
        count = len(old_logs)
        if count > 0:
            old_logs.unlink()
            _logger.info(f"Cleaned up {count} webhook logs older than {days_to_keep} days")
        return count

    @api.model
    def get_webhook_statistics(self):
        """Get webhook statistics for dashboard"""
        domain_base = [('create_date', '>=', fields.Datetime.now() - timedelta(days=30))]

        stats = {}
        for provider in ['steadfast', 'pathao', 'redx']:
            domain = domain_base + [('webhook_provider', '=', provider)]
            total = self.search_count(domain)
            successful = self.search_count(domain + [('is_successful', '=', True)])
            errors = self.search_count(domain + [('has_error', '=', True)])

            stats[provider] = {
                'total': total,
                'successful': successful,
                'errors': errors,
                'success_rate': (successful / total * 100) if total > 0 else 0,
            }

        return stats