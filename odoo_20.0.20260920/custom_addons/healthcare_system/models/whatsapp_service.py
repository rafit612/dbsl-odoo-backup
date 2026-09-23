# -*- coding: utf-8 -*-
import requests
import json
import logging
from datetime import datetime
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class WhatsAppService(models.Model):
    _name = 'hospital.whatsapp.service'
    _description = 'WhatsApp API Service for Hospital Management'
    _rec_name = 'name'

    name = fields.Char(string='Service Name', default='WhatsApp Notification Service', readonly=True)
    api_url = fields.Char(string='WhatsApp API URL', required=True,
                         help='WhatsApp Business API endpoint URL')
    api_token = fields.Char(string='API Token', required=True,
                           help='WhatsApp Business API access token')
    phone_number_id = fields.Char(string='Phone Number ID', required=True,
                                 help='WhatsApp Business phone number ID')
    active = fields.Boolean(string='Active', default=True)
    
    # Webhook Configuration
    webhook_verify_token = fields.Char(string='Webhook Verify Token', 
                                      help='Token used to verify webhook endpoint with Facebook')
    webhook_secret = fields.Char(string='Webhook Secret', 
                                help='Secret key for webhook signature verification (optional but recommended)')
    
    # Message Templates
    welcome_template = fields.Text(
        string='Patient Registration Template',
        default="""Thank you for registering with us! Your patient ID is: {patient_id}

📋 Registration Details:
* Patient ID: {patient_id}
* Registration Date: {registration_date}
* Contact: {contact_number}

We look forward to serving you!

For any queries, please contact us.

Best regards,
{hospital_name} Team""",
        help='Template for patient registration welcome message'
    )
    
    # WhatsApp Template Configuration
    template_name = fields.Char(
        string='WhatsApp Template Name',
        default='avante_registration',
        help='Name of your approved WhatsApp message template'
    )
    
    # Settings
    send_on_registration = fields.Boolean(string='Send on Registration', default=True,
                                        help='Automatically send WhatsApp message when patient registers')
    
    # Statistics
    total_sent = fields.Integer(string='Total Messages Sent', default=0, readonly=True)
    total_failed = fields.Integer(string='Total Failed', default=0, readonly=True)
    last_sent = fields.Datetime(string='Last Message Sent', readonly=True)
    
    # Computed fields for webhook information
    webhook_url = fields.Char(string='Webhook URL', compute='_compute_webhook_url', readonly=True)

    @api.depends()
    def _compute_webhook_url(self):
        """Compute the full webhook URL for this Odoo instance"""
        for record in self:
            # First try to get from system parameters
            base_url = self.env['ir.config_parameter'].sudo().get_str('web.base.url', False)
            
            # If not set in system parameters, try to get from current request
            if not base_url and hasattr(self.env, 'context') and self.env.context.get('request'):
                try:
                    request = self.env.context.get('request')
                    if request and hasattr(request, 'httprequest'):
                        base_url = request.httprequest.url_root.rstrip('/')
                except:
                    pass
            
            # If still no base_url, try to construct from current HTTP request
            if not base_url:
                try:
                    from odoo.http import request
                    if request and request.httprequest:
                        base_url = request.httprequest.url_root.rstrip('/')
                except:
                    pass
            
            # Set the webhook URL
            if base_url:
                record.webhook_url = f"{base_url}/whatsapp/webhook"
            else:
                # Fallback - show both localhost and domain examples
                record.webhook_url = "http://localhost:8069/whatsapp/webhook (for local) or https://yourdomain.com/whatsapp/webhook (for production)"

    def refresh_webhook_url(self):
        """Refresh the webhook URL computation"""
        self._compute_webhook_url()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Webhook URL Refreshed',
                'message': f'Webhook URL updated to: {self.webhook_url}',
                'type': 'success',
                'sticky': False,
            }
        }

    def configure_base_url(self):
        """Configure base URL in system parameters"""
        try:
            from odoo.http import request
            current_url = ""
            if request and request.httprequest:
                current_url = request.httprequest.url_root.rstrip('/')
            
            return {
                'type': 'ir.actions.act_window',
                'name': 'Configure Base URL',
                'res_model': 'ir.config_parameter',
                'view_mode': 'list,form',
                'domain': [('key', '=', 'web.base.url')],
                'context': {
                    'default_key': 'web.base.url',
                    'default_value': current_url or 'http://localhost:8069',
                },
                'target': 'new',
            }
        except:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'Configure Base URL',
                    'message': 'Go to Settings → Technical → System Parameters → web.base.url to set your domain',
                    'type': 'info',
                    'sticky': True,
                }
            }

    def generate_verify_token(self):
        """Generate a unique verify token"""
        import secrets
        import string
        
        # Generate a secure random token
        alphabet = string.ascii_letters + string.digits
        token = 'hospital_' + ''.join(secrets.choice(alphabet) for _ in range(20))
        
        self.webhook_verify_token = token
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'Verify Token Generated',
                'message': f'New verify token generated: {token}',
                'type': 'success',
                'sticky': False,
            }
        }

    @api.constrains('api_url', 'api_token', 'phone_number_id')
    def _validate_api_settings(self):
        for record in self:
            if record.active:
                if not record.api_url or not record.api_token or not record.phone_number_id:
                    raise ValidationError(
                        'All WhatsApp API settings (URL, Token, Phone Number ID) are required when service is active.'
                    )

    def send_registration_message(self, patient):
        """
        Send WhatsApp welcome message to newly registered patient
        """
        if not self.active or not self.send_on_registration:
            _logger.info("WhatsApp service is not active or registration messages are disabled")
            return False

        if not patient.contact_number:
            _logger.warning(f"Patient {patient.name} has no contact number, cannot send WhatsApp message")
            return False

        try:
            # Format phone number (ensure it starts with country code)
            phone_number = self._format_phone_number(patient.contact_number)
            
            # Prepare message content
            message_text = self._prepare_registration_message(patient)
            
            # Send message via WhatsApp API
            result = self._send_whatsapp_message(phone_number, message_text)
            
            if result.get('success'):
                # Update statistics
                self.total_sent += 1
                self.last_sent = fields.Datetime.now()
                
                # Log the success
                _logger.info(f"WhatsApp registration message sent successfully to {patient.name} ({phone_number})")
                
                # Create message log with debug info
                self._create_message_log(patient, phone_number, message_text, 'sent', result.get('message_id'), debug_info=result.get('debug_info'))
                
                return True
            else:
                # Update failed count
                self.total_failed += 1
                
                # Log the failure
                error_msg = result.get('error', 'Unknown error')
                _logger.error(f"Failed to send WhatsApp message to {patient.name}: {error_msg}")
                
                # Create message log with debug info
                self._create_message_log(patient, phone_number, message_text, 'failed', error=error_msg, debug_info=result.get('debug_info'))
                
                return False
                
        except Exception as e:
            self.total_failed += 1
            _logger.error(f"Exception while sending WhatsApp message to {patient.name}: {str(e)}")
            return False

    def send_simple_sms(self, patient):
        """
        Send simple SMS using pre-approved hello_world template
        This bypasses message template approval issues
        """
        if not self.active:
            _logger.info("WhatsApp service is not active")
            return False

        if not patient.contact_number:
            _logger.warning(f"Patient {patient.name} has no contact number")
            return False

        try:
            # Format phone number
            phone_number = self._format_phone_number(patient.contact_number)
            
            # Send simple template message
            result = self._send_simple_template_message(phone_number, patient)
            
            if result.get('success'):
                # Update statistics
                self.total_sent += 1
                self.last_sent = fields.Datetime.now()
                
                # Log success
                _logger.info(f"Simple SMS sent successfully to {patient.name} ({phone_number})")
                
                # Create message log
                self._create_message_log(
                    patient, 
                    phone_number, 
                    "Welcome! Patient registered successfully.", 
                    'sent', 
                    result.get('message_id'),
                    debug_info=result.get('debug_info')
                )
                
                return True
            else:
                # Update failed count
                self.total_failed += 1
                
                # Log failure
                error_msg = result.get('error', 'Unknown error')
                _logger.error(f"Failed to send simple SMS to {patient.name}: {error_msg}")
                
                # Create message log
                self._create_message_log(
                    patient, 
                    phone_number, 
                    "Welcome! Patient registered successfully.", 
                    'failed', 
                    error=error_msg,
                    debug_info=result.get('debug_info')
                )
                
                return False
                
        except Exception as e:
            self.total_failed += 1
            _logger.error(f"Exception while sending simple SMS to {patient.name}: {str(e)}")
            return False

    def _send_simple_template_message(self, phone_number, patient):
        """
        Send message using approved template with 3 parameters
        """
        try:
            headers = {
                'Authorization': f'Bearer {self.api_token}',
                'Content-Type': 'application/json',
            }
            
            # Prepare template parameters
            patient_id = patient.patient_id if patient.patient_id else 'N/A'
            
            # Format registration date
            reg_date = patient.registration_date
            if reg_date:
                formatted_date = reg_date.strftime('%d %B %Y at %I:%M %p')
            else:
                formatted_date = 'Today'
            
            contact_number = patient.contact_number if patient.contact_number else 'N/A'
            
            # Use approved template: avante_registration
            # Template has 5 parameters: {{1}}=name, {{2}}=patient_id, {{3}}=patient_id, {{4}}=date, {{5}}=contact
            template_name = self.template_name or 'avante_registration'
            payload = {
                'messaging_product': 'whatsapp',
                'to': phone_number,
                'type': 'template',
                'template': {
                    'name': template_name,
                    'language': {
                        'code': 'en'
                    },
                    'components': [
                        {
                            'type': 'body',
                            'parameters': [
                                {
                                    'type': 'text',
                                    'text': patient.name
                                },
                                {
                                    'type': 'text',
                                    'text': patient_id
                                },
                                {
                                    'type': 'text',
                                    'text': patient_id
                                },
                                {
                                    'type': 'text',
                                    'text': formatted_date
                                },
                                {
                                    'type': 'text',
                                    'text': contact_number
                                }
                            ]
                        }
                    ]
                }
            }
            
            url = f'{self.api_url}/{self.phone_number_id}/messages'
            
            # Log the API call
            _logger.info(f"==================== SIMPLE SMS API CALL START ====================")
            _logger.info(f"Sending simple SMS to: {phone_number}")
            _logger.info(f"Patient: {patient.name}")
            _logger.info(f"API URL: {url}")
            _logger.info(f"Using template '{template_name}' for patient: {patient.name}")
            
            response = requests.post(url, headers=headers, data=json.dumps(payload), timeout=30)
            
            # Log response
            _logger.info(f"Response Status Code: {response.status_code}")
            _logger.info(f"Response Body: {response.text}")
            
            if response.status_code == 200:
                try:
                    response_data = response.json()
                    messages = response_data.get('messages', [])
                    if messages:
                        message_id = messages[0].get('id')
                        _logger.info(f"✅ Simple SMS accepted by WhatsApp API with ID: {message_id}")
                        
                        return {
                            'success': True,
                            'message_id': message_id,
                            'response': response_data,
                            'debug_info': f"Simple SMS sent successfully. ID: {message_id}"
                        }
                    else:
                        _logger.error(f"❌ API returned 200 but no messages array: {response_data}")
                        return {
                            'success': False,
                            'error': f'API returned success but no message ID. Response: {response_data}',
                            'response': response_data
                        }
                except:
                    response_data = {}
                    _logger.error(f"Failed to parse response as JSON: {response.text}")
                    return {
                        'success': False,
                        'error': f'Invalid JSON response: {response.text}',
                        'response': response.text
                    }
            else:
                # Handle error response
                try:
                    response_data = response.json()
                except:
                    response_data = {}
                
                error_details = f"HTTP {response.status_code}"
                if response_data and 'error' in response_data:
                    error_obj = response_data['error']
                    error_details += f" - {error_obj.get('message', 'Unknown error')}"
                else:
                    error_details += f" - {response.text}"
                
                _logger.error(f"❌ Simple SMS API Error: {error_details}")
                
                return {
                    'success': False,
                    'error': error_details,
                    'response': response.text,
                    'debug_info': f"Simple SMS API Error: {error_details}"
                }
                
        except requests.exceptions.Timeout:
            return {'success': False, 'error': 'Request timeout'}
        except requests.exceptions.ConnectionError:
            return {'success': False, 'error': 'Connection error'}
        except Exception as e:
            return {'success': False, 'error': str(e)}

    def _format_phone_number(self, contact_number):
        """
        Format Bangladesh phone number for WhatsApp API
        Bangladesh format: +880XXXXXXXXXX (remove leading 0, add +880)
        """
        if not contact_number:
            return None
            
        # Remove all non-digit characters
        phone = ''.join(filter(str.isdigit, contact_number))
        
        # If it starts with 880, add +
        if phone.startswith('880'):
            return f'+{phone}'
        
        # If it starts with 01 (Bangladesh mobile), replace with +880
        if phone.startswith('01') and len(phone) == 11:
            return f'+880{phone[1:]}'
        
        # If it's 10 digits starting with 1, add +880
        if len(phone) == 10 and phone.startswith('1'):
            return f'+880{phone}'
            
        # Otherwise, assume it needs +880 prefix
        if len(phone) in [10, 11]:
            return f'+880{phone.lstrip("0")}'
            
        return f'+880{phone}'

    def _prepare_registration_message(self, patient):
        """
        Prepare the welcome message using the template
        """
        # Get hospital name from company or use default
        try:
            hospital_name = self.env.company.name if self.env.company else 'Hospital'
        except:
            hospital_name = 'Hospital'
        
        # Format registration date
        reg_date = patient.registration_date
        if reg_date:
            formatted_date = reg_date.strftime('%d %B %Y at %I:%M %p')
        else:
            formatted_date = 'Today'
        
        # Replace template variables
        message = self.welcome_template.format(
            hospital_name=hospital_name,
            patient_name=patient.name,
            patient_id=patient.patient_id,
            registration_date=formatted_date,
            contact_number=patient.contact_number
        )
        
        return message

    def _send_whatsapp_message(self, phone_number, message_text):
        """
        Send message via WhatsApp Business API using simple template approach
        """
        try:
            headers = {
                'Authorization': f'Bearer {self.api_token}',
                'Content-Type': 'application/json',
            }
            
            # Use simple hello_world template to avoid template approval issues
            payload = {
                'messaging_product': 'whatsapp',
                'to': phone_number,
                'type': 'template',
                'template': {
                    'name': 'hello_world',
                    'language': {
                        'code': 'en_US'
                    }
                }
            }
            
            url = f'{self.api_url}/{self.phone_number_id}/messages'
            
            # Detailed debug logging
            _logger.info(f"==================== WHATSAPP API CALL START ====================")
            _logger.info(f"Sending WhatsApp message to: {phone_number}")
            _logger.info(f"API URL: {url}")
            _logger.info(f"Headers: {headers}")
            _logger.info(f"Payload: {json.dumps(payload, indent=2)}")
            
            response = requests.post(url, headers=headers, data=json.dumps(payload), timeout=30)
            
            # Detailed response analysis
            _logger.info(f"Response Status Code: {response.status_code}")
            _logger.info(f"Response Headers: {dict(response.headers)}")
            _logger.info(f"Raw Response Body: {response.text}")
            
            try:
                response_data = response.json()
                _logger.info(f"Parsed Response JSON: {json.dumps(response_data, indent=2)}")
            except:
                response_data = {}
                _logger.error(f"Failed to parse response as JSON: {response.text}")
            
            if response.status_code == 200:
                # Analyze the response for potential issues
                messages = response_data.get('messages', [])
                if messages:
                    message_id = messages[0].get('id')
                    _logger.info(f"✅ Message accepted by WhatsApp API with ID: {message_id}")
                    
                    # Check for any warnings in response
                    if 'error' in response_data:
                        _logger.warning(f"⚠️ API returned success but with error: {response_data['error']}")
                    
                    return {
                        'success': True,
                        'message_id': message_id,
                        'response': response_data,
                        'debug_info': f"API accepted message. ID: {message_id}. Full response: {json.dumps(response_data)}"
                    }
                else:
                    _logger.error(f"❌ API returned 200 but no messages array: {response_data}")
                    return {
                        'success': False,
                        'error': f'API returned success but no message ID. Response: {response_data}',
                        'response': response_data
                    }
            else:
                # Detailed error analysis
                error_details = f"HTTP {response.status_code}"
                if response_data and 'error' in response_data:
                    error_obj = response_data['error']
                    error_details += f" - {error_obj.get('message', 'Unknown error')}"
                    if 'error_data' in error_obj:
                        error_details += f" | Details: {error_obj['error_data']}"
                    if 'error_subcode' in error_obj:
                        error_details += f" | Subcode: {error_obj['error_subcode']}"
                else:
                    error_details += f" - {response.text}"
                
                _logger.error(f"❌ WhatsApp API Error: {error_details}")
                
                return {
                    'success': False,
                    'error': error_details,
                    'response': response.text,
                    'debug_info': f"API Error: {error_details}. Full response: {response.text}"
                }
                
        except requests.exceptions.Timeout:
            return {'success': False, 'error': 'Request timeout'}
        except requests.exceptions.ConnectionError:
            return {'success': False, 'error': 'Connection error'}
        except Exception as e:
            return {'success': False, 'error': str(e)}

    def _create_message_log(self, patient, phone_number, message_text, status, message_id=None, error=None, debug_info=None):
        """
        Create a log entry for the sent message
        """
        try:
            # Combine error and debug info
            full_error_message = ""
            if error:
                full_error_message += f"Error: {error}\n"
            if debug_info:
                full_error_message += f"Debug Info: {debug_info}\n"
            
            self.env['hospital.whatsapp.message.log'].create({
                'patient_id': patient.id,
                'phone_number': phone_number,
                'message_text': message_text,
                'status': status,
                'whatsapp_message_id': message_id,
                'error_message': full_error_message.strip() if full_error_message else error,
                'sent_date': fields.Datetime.now(),
                'service_id': self.id,
            })
        except Exception as e:
            _logger.error(f"Failed to create message log: {str(e)}")

    def test_connection(self):
        """
        Test WhatsApp API connection
        """
        if not self.api_url or not self.api_token or not self.phone_number_id:
            raise UserError('Please configure all WhatsApp API settings first.')
        
        try:
            headers = {
                'Authorization': f'Bearer {self.api_token}',
                'Content-Type': 'application/json',
            }
            
            # Test with a simple API call (get phone number info)
            url = f'{self.api_url}/{self.phone_number_id}'
            response = requests.get(url, headers=headers, timeout=10)
            
            if response.status_code == 200:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Connection Successful',
                        'message': 'WhatsApp API connection is working properly.',
                        'type': 'success',
                        'sticky': False,
                    }
                }
            else:
                raise UserError(f'Connection failed: HTTP {response.status_code}\n{response.text}')
                
        except requests.exceptions.Timeout:
            raise UserError('Connection timeout. Please check your API URL.')
        except requests.exceptions.ConnectionError:
            raise UserError('Connection error. Please check your internet connection and API URL.')
        except Exception as e:
            raise UserError(f'Connection test failed: {str(e)}')

    def test_simple_sms(self):
        """
        Test simple SMS functionality using hello_world template
        """
        if not self.api_url or not self.api_token or not self.phone_number_id:
            raise UserError('Please configure all WhatsApp API settings first.')
        
        try:
            # Create a test patient object for the test
            test_patient = type('TestPatient', (), {
                'name': 'Test Patient',
                'contact_number': '01712345678',  # Example Bangladesh number
                'patient_id': 'TEST001',
                'registration_date': fields.Datetime.now()
            })()
            
            # Test simple SMS
            result = self._send_simple_template_message('+8801712345678', test_patient)
            
            if result.get('success'):
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Simple SMS Test Successful',
                        'message': f'Simple SMS test completed successfully! Message ID: {result.get("message_id")}\n\nThis uses the pre-approved "hello_world" template that bypasses template approval requirements.',
                        'type': 'success',
                        'sticky': True,
                    }
                }
            else:
                error_msg = result.get('error', 'Unknown error')
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': 'Simple SMS Test Failed',
                        'message': f'Simple SMS test failed: {error_msg}\n\nCommon solutions:\n• Add recipient number to test list in Facebook Developer Console\n• Ensure WhatsApp Business API is properly configured\n• Check that the hello_world template is available',
                        'type': 'warning',
                        'sticky': True,
                    }
                }
                
        except Exception as e:
            raise UserError(f'Simple SMS test failed: {str(e)}')

    def show_template_guide(self):
        """
        Show guide for creating WhatsApp message template with exact format user wants
        """
        html_guide = f"""
        <div style='max-width: 900px; font-family: Arial, sans-serif;'>
            <h3>📝 WhatsApp Template Creation Guide</h3>
            
            <div style='background: #e8f5e8; padding: 15px; border-radius: 5px; margin: 15px 0;'>
                <h4>Step 1: Go to WhatsApp Manager</h4>
                <p>Visit: <a href="https://business.facebook.com/wa/manage/message-templates/" target="_blank">https://business.facebook.com/wa/manage/message-templates/</a></p>
                <p>Login with your Facebook account that has access to your WhatsApp Business API</p>
            </div>
            
            <div style='background: #fff3cd; padding: 15px; border-radius: 5px; margin: 15px 0;'>
                <h4>Step 2: Create New Template</h4>
                <p><strong>Template Name:</strong> <code>hospital_registration</code></p>
                <p><strong>Category:</strong> UTILITY</p>
                <p><strong>Language:</strong> English</p>
            </div>
            
            <div style='background: #e7f3ff; padding: 15px; border-radius: 5px; margin: 15px 0;'>
                <h4>Step 3: Template Content (Copy Exactly)</h4>
                <p><strong>Header:</strong> None</p>
                <p><strong>Body:</strong></p>
                <pre style='background: #f8f9fa; padding: 15px; border-radius: 3px; font-size: 14px; line-height: 1.4;'>Thank you for registering with us! Your patient ID is: {{{{1}}}}

📋 Registration Details:
* Patient ID: {{{{1}}}}
* Registration Date: {{{{2}}}}
* Contact: {{{{3}}}}

We look forward to serving you!

For any queries, please contact us.

Best regards,
Avante Aesthetic & Hair Transplant Team</pre>
                <p><strong>Footer:</strong> None</p>
                <p><strong>Buttons:</strong> None</p>
            </div>
            
            <div style='background: #d1ecf1; padding: 15px; border-radius: 5px; margin: 15px 0;'>
                <h4>🔑 Template Variables Explained:</h4>
                <ul>
                    <li><code>{{{{1}}}}</code> = Patient ID (e.g., PAT0008)</li>
                    <li><code>{{{{2}}}}</code> = Registration Date (e.g., 20 July 2025 at 12:15 PM)</li>
                    <li><code>{{{{3}}}}</code> = Contact Number (e.g., 01712345678)</li>
                </ul>
                <p><strong>Note:</strong> Use curly braces {{{{}}}} exactly as shown above</p>
            </div>
            
            <div style='background: #f8d7da; padding: 15px; border-radius: 5px; margin: 15px 0;'>
                <h4>Step 4: Submit for Approval</h4>
                <p><strong>Important Tips:</strong></p>
                <ul>
                    <li>Use Category: <strong>UTILITY</strong> (not MARKETING) for faster approval</li>
                    <li>Keep the message informational, not promotional</li>
                    <li>Don't change the wording - copy exactly as shown above</li>
                    <li>Approval usually takes 1-3 business days</li>
                </ul>
            </div>
            
            <div style='background: #d4edda; padding: 15px; border-radius: 5px; margin: 15px 0;'>
                <h4>✅ After Approval</h4>
                <ol>
                    <li>Come back to this WhatsApp Service configuration</li>
                    <li>Set Template Name field to: <code>hospital_registration</code></li>
                    <li>Click "Test Simple SMS" to test with approved template</li>
                    <li>Your patients will now receive messages automatically!</li>
                </ol>
            </div>
            
            <div style='background: #fff3cd; padding: 15px; border-radius: 5px; margin: 15px 0;'>
                <h4>📱 Final Message Will Look Like:</h4>
                <pre style='background: #f8f9fa; padding: 15px; border-radius: 3px; border-left: 4px solid #28a745;'>Thank you for registering with us! Your patient ID is: PAT0008

📋 Registration Details:
* Patient ID: PAT0008
* Registration Date: 20 July 2025 at 12:15 PM
* Contact: 01712345678

We look forward to serving you!

For any queries, please contact us.

Best regards,
Avante Aesthetic & Hair Transplant Team</pre>
            </div>
        </div>
        """
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'WhatsApp Template Creation Guide',
                'message': html_guide,
                'type': 'info',
                'sticky': True,
            }
        }

    def debug_last_messages(self):
        """
        Show debug information for the last 5 messages
        """
        last_messages = self.env['hospital.whatsapp.message.log'].search([
            ('service_id', '=', self.id)
        ], order='sent_date desc', limit=5)
        
        if not last_messages:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'No Messages Found',
                    'message': 'No WhatsApp messages have been sent yet from this service.',
                    'type': 'warning',
                    'sticky': False,
                }
            }
        
        # Create detailed HTML report
        html_debug = """
        <div style='font-family: monospace; max-width: 800px;'>
            <h3>📊 WhatsApp Messages Debug Report</h3>
            <p><strong>Service:</strong> {service_name}</p>
            <p><strong>Total Messages:</strong> {total_sent} sent, {total_failed} failed</p>
            <hr>
        """.format(
            service_name=self.name,
            total_sent=self.total_sent,
            total_failed=self.total_failed
        )
        
        for i, msg in enumerate(last_messages, 1):
            status_emoji = {
                'sent': '✅',
                'delivered': '📱',
                'read': '👀',
                'failed': '❌'
            }.get(msg.status, '❓')
            
            html_debug += f"""
            <div style='border: 1px solid #ddd; padding: 10px; margin: 10px 0; border-radius: 5px;'>
                <h4>{status_emoji} Message #{i} - {msg.status.upper()}</h4>
                <p><strong>Patient:</strong> {msg.patient_id.name}</p>
                <p><strong>Phone:</strong> {msg.phone_number}</p>
                <p><strong>WhatsApp ID:</strong> {msg.whatsapp_message_id or 'None'}</p>
                <p><strong>Sent Date:</strong> {msg.sent_date}</p>
            """
            
            if msg.error_message:
                html_debug += f"<p><strong>Details:</strong><br><pre style='background: #f5f5f5; padding: 10px; border-radius: 3px; font-size: 12px;'>{msg.error_message}</pre></p>"
            
            # Show first 100 chars of message
            preview = msg.message_text[:100] + "..." if len(msg.message_text) > 100 else msg.message_text
            html_debug += f"<p><strong>Message Preview:</strong> {preview}</p>"
            html_debug += "</div>"
        
        html_debug += """
            <hr>
            <p><strong>💡 Common Issues:</strong></p>
            <ul>
                <li>❌ <strong>Failed</strong>: Check API token, phone number format, or message template</li>
                <li>✅ <strong>Sent but not received</strong>: Recipient may not have WhatsApp, or number not in test list</li>
                <li>📱 <strong>Need message template</strong>: First message to new contact requires approved template</li>
                <li>🔄 <strong>Check Odoo logs</strong>: Full API response details are in the server logs</li>
            </ul>
        </div>
        """
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'WhatsApp Debug Report',
                'message': html_debug,
                'type': 'info',
                'sticky': True,
            }
        }

    def analyze_delivery_failures(self):
        """
        Analyze recent message failures and provide solutions
        """
        failed_messages = self.env['hospital.whatsapp.message.log'].search([
            ('service_id', '=', self.id),
            ('status', '=', 'failed')
        ], order='sent_date desc', limit=10)
        
        if not failed_messages:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': 'No Failed Messages',
                    'message': 'No failed messages found. All messages are being delivered successfully!',
                    'type': 'success',
                    'sticky': False,
                }
            }
        
        # Analyze error patterns
        error_analysis = {}
        solutions = []
        
        for msg in failed_messages:
            if msg.error_message and '131026' in msg.error_message:
                error_analysis['undeliverable'] = error_analysis.get('undeliverable', 0) + 1
            elif msg.error_message and '131047' in msg.error_message:
                error_analysis['re_engagement'] = error_analysis.get('re_engagement', 0) + 1
            elif msg.error_message and '131051' in msg.error_message:
                error_analysis['unsupported'] = error_analysis.get('unsupported', 0) + 1
        
        # Generate solutions
        if error_analysis.get('undeliverable', 0) > 0:
            solutions.append("""
            🚫 <strong>Message Undeliverable (Error 131026)</strong><br>
            <strong>Cause:</strong> Recipient phone number issues<br>
            <strong>Solutions:</strong><br>
            • Verify phone numbers are correct (+880 format)<br>
            • Check if recipients have WhatsApp installed<br>
            • Add recipient numbers to your test number list in Facebook Developer Console<br>
            • Ensure numbers are registered with WhatsApp Business API
            """)
        
        if error_analysis.get('re_engagement', 0) > 0:
            solutions.append("""
            ⏰ <strong>Re-engagement Message Required (Error 131047)</strong><br>
            <strong>Cause:</strong> Need approved template for first contact<br>
            <strong>Solutions:</strong><br>
            • Use approved message templates (like 'hello_world')<br>
            • Get message templates approved in WhatsApp Manager<br>
            • Wait for customer to message you first
            """)
        
        if error_analysis.get('unsupported', 0) > 0:
            solutions.append("""
            ❌ <strong>Unsupported Message Type (Error 131051)</strong><br>
            <strong>Cause:</strong> Message format not supported<br>
            <strong>Solutions:</strong><br>
            • Use text messages instead of rich media<br>
            • Check message template format<br>
            • Verify API version compatibility
            """)
        
        if not solutions:
            solutions.append("""
            🔍 <strong>General Troubleshooting:</strong><br>
            • Check API token validity<br>
            • Verify phone number format<br>
            • Ensure WhatsApp Business account is active<br>
            • Check message logs for specific error details
            """)
        
        html_report = f"""
        <div style='max-width: 600px; font-family: Arial, sans-serif;'>
            <h3>📊 WhatsApp Delivery Failure Analysis</h3>
            <p><strong>Failed Messages:</strong> {len(failed_messages)} out of last 10</p>
            <hr>
            {'<br><br>'.join(solutions)}
            <hr>
            <p><strong>💡 Quick Fix for Error 131026:</strong></p>
            <ol>
                <li>Go to Facebook Developer Console → Your App → WhatsApp → Getting Started</li>
                <li>Add recipient phone numbers to "To" field test list</li>
                <li>Use approved message templates for first contact</li>
                <li>Verify recipients have WhatsApp installed</li>
            </ol>
        </div>
        """
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'WhatsApp Delivery Analysis',
                'message': html_report,
                'type': 'warning',
                'sticky': True,
            }
        }

    @api.model
    def get_default_service(self):
        """
        Get the default active WhatsApp service
        """
        return self.search([('active', '=', True)], limit=1)


class WhatsAppMessageLog(models.Model):
    _name = 'hospital.whatsapp.message.log'
    _description = 'WhatsApp Message Log'
    _order = 'sent_date desc'

    patient_id = fields.Many2one('hospital.patient', string='Patient', required=True, ondelete='cascade')
    phone_number = fields.Char(string='Phone Number', required=True)
    message_text = fields.Text(string='Message Content', required=True)
    status = fields.Selection([
        ('sent', 'Sent'),
        ('failed', 'Failed'),
        ('delivered', 'Delivered'),
        ('read', 'Read')
    ], string='Status', required=True)
    whatsapp_message_id = fields.Char(string='WhatsApp Message ID')
    error_message = fields.Text(string='Error Message')
    sent_date = fields.Datetime(string='Sent Date', required=True)
    service_id = fields.Many2one('hospital.whatsapp.service', string='WhatsApp Service', ondelete='cascade')

    def name_get(self):
        result = []
        for record in self:
            name = f'{record.patient_id.name} - {record.sent_date.strftime("%d/%m/%Y %H:%M")}'
            result.append((record.id, name))
        return result