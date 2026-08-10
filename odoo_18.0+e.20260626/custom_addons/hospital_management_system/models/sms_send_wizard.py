# models/sms_send_wizard.py - SMS Send Wizard for Session Reminders
from odoo import models, fields, api
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class SMSSendWizard(models.TransientModel):
    _name = 'hospital.sms.send.wizard'
    _description = 'SMS Send Wizard'

    recipient_mobile = fields.Char(string="Recipient Mobile", required=True)
    patient_id = fields.Many2one('hospital.patient', string="Patient", readonly=True)
    template_type = fields.Char(string="Template Type", readonly=True)
    session_id = fields.Many2one('hospital.service.session.payment', string="Session", readonly=True)
    message_preview = fields.Text(string="Message Preview", readonly=True)
    message_variables = fields.Text(string="Message Variables", readonly=True, help="JSON format of template variables")

    @api.onchange('template_type')
    def _onchange_template_type(self):
        """Generate message preview when template type changes"""
        if self.template_type:
            # Get the SMS template
            sms_template = self.env['hospital.sms.template'].search([
                ('template_type', '=', self.template_type),
                ('is_active', '=', True)
            ], limit=1)
            
            if sms_template and self.session_id:
                # Get template variables from session
                variables = self.session_id._get_session_sms_variables()
                
                # Generate preview by replacing template variables
                message_preview = sms_template.message_template
                for key, value in variables.items():
                    message_preview = message_preview.replace(f'{{{key}}}', str(value))
                
                self.message_preview = message_preview

    @api.model
    def default_get(self, fields_list):
        """Set default values and generate message preview"""
        result = super().default_get(fields_list)
        
        # Generate message preview if template_type is provided
        if result.get('template_type') and result.get('session_id'):
            session = self.env['hospital.service.session.payment'].browse(result['session_id'])
            if session:
                # Get the SMS template
                sms_template = self.env['hospital.sms.template'].search([
                    ('template_type', '=', result['template_type']),
                    ('is_active', '=', True)
                ], limit=1)
                
                if sms_template:
                    # Get template variables from session
                    variables = session._get_session_sms_variables()
                    
                    # Generate preview by replacing template variables
                    message_preview = sms_template.message_template
                    for key, value in variables.items():
                        message_preview = message_preview.replace(f'{{{key}}}', str(value))
                    
                    result['message_preview'] = message_preview
        
        return result

    def action_send_sms(self):
        """Send the SMS message"""
        if not self.recipient_mobile:
            raise UserError("Recipient mobile number is required.")
        
        if not self.session_id:
            raise UserError("Session information is required.")
        
        # Get the SMS template
        sms_template = self.env['hospital.sms.template'].search([
            ('template_type', '=', self.template_type),
            ('is_active', '=', True)
        ], limit=1)
        
        if not sms_template:
            raise UserError(f"No active SMS template found for type: {self.template_type}")
        
        # Get template variables from session
        variables = self.session_id._get_session_sms_variables()
        
        # Send SMS via MuthoSMS
        sms_service = self.env['hospital.mutho.sms'].search([('name', '=', 'Mutho SMS Service')], limit=1)
        if not sms_service:
            raise UserError("MuthoSMS service not configured. Please configure the SMS service first.")
        
        try:
            result = sms_service.send_sms(
                mobile_number=self.recipient_mobile,
                message_template=sms_template.message_template,
                template_variables=variables
            )
            
            if result.get('success'):
                # Log activity
                self.env['hospital.user.activity.log'].log_activity(
                    user_id=self.env.user.id,
                    activity_type='sms_sent',
                    patient_id=self.patient_id.id if self.patient_id else None,
                    description=f"Manual session SMS sent for {self.session_id.name if self.session_id else 'session'}"
                )
                
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'SMS Sent Successfully!',
                        'message': f'Session SMS has been sent to {self.recipient_mobile}',
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                raise UserError(f"Failed to send SMS: {result.get('message', 'Unknown error')}")
                
        except Exception as e:
            _logger.error(f"Error sending manual session SMS: {str(e)}")
            raise UserError(f"Error sending SMS: {str(e)}")

    def action_cancel(self):
        """Cancel the wizard"""
        return {'type': 'ir.actions.act_window_close'}