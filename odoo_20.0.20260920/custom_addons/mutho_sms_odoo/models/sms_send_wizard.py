# -*- coding: utf-8 -*-
# models/sms_send_wizard.py - Generic SMS Send Wizard

from odoo import models, fields, api
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class SMSSendWizard(models.TransientModel):
    _name = 'mutho.sms.send.wizard'
    _description = 'SMS Send Wizard'

    recipient_mobile = fields.Char(string="Recipient Mobile", required=True,
                                   help="Enter mobile number in format: 8801XXXXXXXXX")
    recipient_name = fields.Char(string="Recipient Name")
    message_body = fields.Text(string="Message", required=True,
                               help="Type your SMS message here. Use Odoo's SMS Templates for pre-defined messages.")

    # Optional: Link to Odoo's built-in SMS template
    sms_template_id = fields.Many2one('sms.template', string="Use Odoo SMS Template",
                                     help="Select from Odoo's built-in SMS templates")

    message_length = fields.Integer(string="Message Length", compute="_compute_message_info", readonly=True)
    estimated_cost = fields.Char(string="Estimated Cost", compute="_compute_message_info", readonly=True)
    encoding_type = fields.Char(string="Encoding", compute="_compute_message_info", readonly=True)

    @api.onchange('sms_template_id')
    def _onchange_sms_template(self):
        """Load message from Odoo's SMS template"""
        if self.sms_template_id:
            # Odoo SMS templates use {{object.field}} format
            # For wizard, we'll just show the raw template
            self.message_body = self.sms_template_id.body

    @api.depends('message_body')
    def _compute_message_info(self):
        """Calculate message length and estimated cost"""
        for record in self:
            if record.message_body:
                sms_service = self.env['mutho.sms.service'].sudo().get_active_service()
                if sms_service:
                    cost_info = sms_service.calculate_sms_cost(record.message_body)
                    record.message_length = cost_info.get('total_chars', 0)
                    record.estimated_cost = f"৳{cost_info.get('cost', 0):.2f} ({cost_info.get('segments', 1)} segments)"
                    record.encoding_type = cost_info.get('encoding', 'gsm7').upper()
                else:
                    record.message_length = len(record.message_body)
                    record.estimated_cost = "Service not configured"
                    record.encoding_type = "N/A"
            else:
                record.message_length = 0
                record.estimated_cost = "৳0.00"
                record.encoding_type = "N/A"

    def action_send_sms(self):
        """Send the SMS message via MuthoSMS"""
        if not self.recipient_mobile:
            raise UserError("Recipient mobile number is required.")

        if not self.message_body:
            raise UserError("Message body is required.")

        message_content = self.message_body

        # Get SMS service
        sms_service = self.env['mutho.sms.service'].search([('is_active', '=', True)], limit=1)
        if not sms_service:
            raise UserError("MuthoSMS service not configured. Please configure the SMS service first.")

        try:
            result = sms_service.send_sms(
                mobile_number=self.recipient_mobile,
                message_body=message_content
            )

            if result.get('success'):
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'SMS Sent Successfully!',
                        'message': f'SMS has been sent to {self.recipient_mobile}',
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                raise UserError(f"Failed to send SMS: {result.get('error', 'Unknown error')}")

        except Exception as e:
            _logger.error(f"Error sending SMS: {str(e)}")
            raise UserError(f"Error sending SMS: {str(e)}")

    def action_cancel(self):
        """Cancel the wizard"""
        return {'type': 'ir.actions.act_window_close'}