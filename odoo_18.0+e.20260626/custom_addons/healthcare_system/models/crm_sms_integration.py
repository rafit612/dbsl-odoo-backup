# models/crm_sms_integration.py - CRM SMS Integration
from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
import logging

_logger = logging.getLogger(__name__)


class CRMLeadSMSIntegration(models.Model):
    _inherit = 'crm.lead'

    def action_send_mutho_sms(self):
        """Open SMS wizard for sending SMS to opportunity contact"""
        if not self.phone and not self.mobile:
            raise UserError("No phone number found for this opportunity!")
        
        # Get phone number (prefer mobile, then phone)
        phone_number = self.mobile or self.phone
        
        return {
            'type': 'ir.actions.act_window',
            'name': 'Send Mutho SMS',
            'res_model': 'hospital.crm.sms.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_lead_id': self.id,
                'default_recipient_name': self.partner_name or self.contact_name or 'Customer',
                'default_phone_number': phone_number,
                'default_service_type': getattr(self, 'service_type', ''),
            }
        }


class CRMSMSWizard(models.TransientModel):
    _name = 'hospital.crm.sms.wizard'
    _description = 'CRM SMS Sending Wizard'
    
    lead_id = fields.Many2one('crm.lead', string="Opportunity", required=True)
    recipient_name = fields.Char(string="Recipient Name", required=True)
    phone_number = fields.Char(string="Phone Number", required=True)
    service_type = fields.Char(string="Service Type")
    
    # SMS Configuration
    sms_message = fields.Text(
        string="SMS Message", 
        required=True,
        help="Available variables: {name}, {phone}, {service_type}, {company_name}"
    )
    
    # SMS Message Length Counter
    sms_message_length = fields.Integer(string="Message Length", compute="_compute_sms_message_length")
    sms_message_status = fields.Char(string="Message Status", compute="_compute_sms_message_length")
    estimated_sms_count = fields.Integer(string="Estimated SMS Count", compute="_compute_sms_message_length")
    
    # Template Selection
    template_id = fields.Many2one('hospital.sms.template', string="Use Template", domain=[('template_type', '=', 'custom')])
    
    @api.depends('sms_message')
    def _compute_sms_message_length(self):
        for wizard in self:
            message_length = len(wizard.sms_message or '')
            wizard.sms_message_length = message_length
            
            # Calculate SMS count (160 chars per SMS)
            if message_length == 0:
                sms_count = 0
                wizard.sms_message_status = "No message"
            else:
                sms_count = (message_length + 159) // 160  # Ceiling division
                
                if message_length <= 160:
                    remaining = 160 - message_length
                    wizard.sms_message_status = f"{message_length}/160 chars ({remaining} left) - 1 SMS"
                else:
                    wizard.sms_message_status = f"{message_length} chars - {sms_count} SMS units"
            
            wizard.estimated_sms_count = sms_count
    
    @api.onchange('template_id')
    def _onchange_template_id(self):
        """Load template message when template is selected"""
        if self.template_id:
            # Format template with available variables
            formatted_message = self._format_template_message(self.template_id.message_template)
            self.sms_message = formatted_message
    
    def _format_template_message(self, template_message):
        """Format template message with opportunity data"""
        replacements = {
            '{name}': self.recipient_name or 'Valued Customer',
            '{phone}': self.phone_number or '',
            '{service_type}': self.service_type or '',
            '{company_name}': self.env.company.name or 'Our Company',
            '{current_date}': fields.Date.today().strftime('%d %B %Y'),
            '{current_time}': fields.Datetime.now().strftime('%I:%M %p'),
        }
        
        formatted_message = template_message
        for placeholder, value in replacements.items():
            formatted_message = formatted_message.replace(placeholder, str(value))
        
        return formatted_message
    
    def action_send_sms(self):
        """Send SMS to opportunity contact"""
        # Validate message length
        message_length = len(self.sms_message)
        if message_length > 320:  # More than 2 SMS units
            raise UserError(f"SMS message is too long ({message_length} characters = {(message_length + 159) // 160} SMS units)! Consider shortening to reduce cost.")
        
        # Get SMS service
        sms_service = self.env['hospital.mutho.sms'].get_active_service()
        if not sms_service:
            raise UserError("SMS service is not active! Please activate SMS service in Settings > SMS Configuration.")
        
        # Format message with variables
        formatted_message = self._format_sms_message()
        
        # Send SMS
        result = sms_service.send_sms(self.phone_number, formatted_message)
        
        if result['success']:
            # Log SMS in chatter
            self.lead_id.message_post(
                body=f"📱 SMS sent successfully to {self.phone_number}\nMessage: {formatted_message}",
                message_type='comment',
                subtype_xmlid='mail.mt_comment'
            )
            
            # Log in SMS log
            self.env['hospital.sms.log'].sudo().create({
                'mobile_number': result.get('mobile', self.phone_number),
                'message_body': formatted_message,
                'status': 'sent',
                'response_data': result.get('response', 'SMS sent successfully'),
                'api_service': 'mutho_sms',
                'sms_id': result.get('sms_id'),
                'api_balance': result.get('balance'),
                'sms_count': result.get('sms_count', self.estimated_sms_count),
                'create_uid': self.env.user.id
            })
            
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '✅ SMS Sent Successfully!',
                    'message': f'SMS sent to {self.recipient_name} ({self.phone_number}). Balance: {self.env.company.currency_id.symbol}{result.get("balance", "N/A")}',
                    'type': 'success',
                    'sticky': False
                }
            }
        else:
            # Log failed SMS in chatter
            self.lead_id.message_post(
                body=f"❌ SMS failed to {self.phone_number}\nError: {result.get('error', 'Unknown error')}\nMessage: {formatted_message}",
                message_type='comment',
                subtype_xmlid='mail.mt_comment'
            )
            
            # Log in SMS log
            self.env['hospital.sms.log'].sudo().create({
                'mobile_number': self.phone_number,
                'message_body': formatted_message,
                'status': 'failed',
                'response_data': result.get('error', 'Unknown error'),
                'api_service': 'mutho_sms',
                'create_uid': self.env.user.id
            })
            
            raise UserError(f"SMS failed: {result.get('error', 'Unknown error')}")
    
    def _format_sms_message(self):
        """Format SMS message with opportunity variables"""
        message = self.sms_message
        
        # Replace variables
        replacements = {
            '{name}': self.recipient_name or 'Valued Customer',
            '{phone}': self.phone_number or '',
            '{service_type}': self.service_type or '',
            '{company_name}': self.env.company.name or 'Our Company',
            '{current_date}': fields.Date.today().strftime('%d %B %Y'),
            '{current_time}': fields.Datetime.now().strftime('%I:%M %p'),
        }
        
        for placeholder, value in replacements.items():
            message = message.replace(placeholder, str(value))
        
        return message