# models/mutho_sms_service.py - Mutho SMS API Integration
from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
import requests
import logging
import json

_logger = logging.getLogger(__name__)


class MuthoSMSService(models.Model):
    _name = 'hospital.mutho.sms'
    _description = 'Mutho SMS API Service'
    _rec_name = 'name'
    _inherit = ['mail.thread']
    name = fields.Char(string="Service Name", default="Mutho SMS Service", required=True)
    
    # API Configuration
    api_token = fields.Text(
        string="API Token", 
        required=True,
        help="JWT Token for Mutho SMS API - Please enter your own token from Mutho SMS provider",
        tracking=True
    )
    api_url = fields.Char(
        string="API URL", 
        default="https://muthosms.com/muthoapi/smsapi/sendsms",
        required=True,
        tracking = True
    )
    
    # Service Status
    is_active = fields.Boolean(string="Active", default=True,tracking=True)
    mask_enabled = fields.Boolean(string="Enable SMS Masking", default=False,tracking=True)
    
    # Bulk SMS Configuration
    bulk_sms_enabled = fields.Boolean(string="Enable Bulk SMS API", default=False, 
                                     help="Use bulk SMS API for campaigns with multiple recipients",tracking=True)
    bulk_api_url = fields.Char(
        string="Bulk SMS API URL", 
        default="https://muthosms.com/muthoapi/smsapi/sendbulksms",
        help="Bulk SMS API endpoint",
        tracking=True
    )
    bulk_batch_size = fields.Integer(string="Bulk Batch Size", default=100, 
                                    help="Number of SMS to send in each bulk request",tracking=True)
    sms_mask_name = fields.Char(string="SMS Mask Name",
                               help="Company name to show as SMS sender when masking is enabled",tracking=True)
    
    # Statistics
    total_sms_sent = fields.Integer(string="Total SMS Sent", default=0, readonly=True)
    successful_sms = fields.Integer(string="Successful SMS", default=0, readonly=True)
    failed_sms = fields.Integer(string="Failed SMS", default=0, readonly=True)
    
    # Balance Monitoring
    current_balance = fields.Float(string="Current API Balance", readonly=True, help="Last known account balance")
    last_balance_check = fields.Datetime(string="Last Balance Update", readonly=True)
    low_balance_warning = fields.Float(string="Low Balance Warning", default=50.0, help="Show warning when balance goes below this amount",tracking=True)
    is_balance_low = fields.Boolean(string="Is Balance Low", compute="_compute_is_balance_low", store=True, help="True if current balance is below warning threshold")
    
    # Currency
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)

    # SMS Costing Configuration
    sms_rate_gsm7 = fields.Monetary(string="GSM-7 Rate", currency_field='currency_id', default=0.40, help="Rate per segment for English/GSM-7 SMS (160 chars)",tracking=True)
    sms_rate_unicode = fields.Monetary(string="Unicode Rate", currency_field='currency_id', default=0.40, help="Rate per segment for Bangla/Unicode SMS (70 chars)",tracking=True)

    # Cost Tracking
    total_sms_cost = fields.Monetary(string="Total SMS Cost", currency_field='currency_id', compute='_compute_total_sms_cost', help="Total amount spent on SMS")
    
    # Test Configuration
    test_mobile = fields.Char(string="Test Mobile Number", help="Mobile number for testing SMS API (e.g., 8801XXXXXXX)", tracking=True)
    
    def calculate_sms_cost(self, message_body):
        """
        Calculate SMS cost based on encoding and segments
        
        Args:
            message_body (str): SMS message content
            
        Returns:
            dict: {
                'segments': int,
                'encoding': str,  # 'gsm7' or 'unicode'
                'cost': float,
                'chars_per_segment': int,
                'total_chars': int
            }
        """
        import re
        
        if not message_body:
            return {
                'segments': 0,
                'encoding': 'gsm7',
                'cost': 0.0,
                'chars_per_segment': 160,
                'total_chars': 0
            }
        
        total_chars = len(message_body)
        
        # Check if message contains Unicode characters (Bangla, Emoji, special chars)
        # GSM-7 basic character set pattern
        gsm7_pattern = r'^[A-Za-z0-9@£$¥èéùìòÇ\nØø\rÅåΔ_ΦΓΛΩΠΨΣΘΞ\x1bÆæßÉ !"#¤%&\'()*+,\-.\/:;<=>?¡ÄÖÑÜ§¿äöñüà\[\\\]^{|}~€]*$'
        
        # Check for emojis (Unicode blocks for emojis)
        emoji_pattern = r'[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF\U0001F680-\U0001F6FF\U0001F1E0-\U0001F1FF\U00002702-\U000027B0\U000024C2-\U0001F251]'
        
        # Check for Bangla characters
        bangla_pattern = r'[\u0980-\u09FF]'
        
        # Determine encoding
        is_gsm7 = bool(re.match(gsm7_pattern, message_body))
        has_emoji = bool(re.search(emoji_pattern, message_body))
        has_bangla = bool(re.search(bangla_pattern, message_body))
        
        if has_emoji or has_bangla or not is_gsm7:
            # Unicode/UCS-2 encoding
            encoding = 'unicode'
            chars_per_segment = 70
            rate = self.sms_rate_unicode
        else:
            # GSM-7 encoding
            encoding = 'gsm7'
            chars_per_segment = 160
            rate = self.sms_rate_gsm7
        
        # Calculate segments
        if total_chars <= chars_per_segment:
            segments = 1
        else:
            # Multi-part SMS has slightly reduced chars per segment due to headers
            if encoding == 'unicode':
                segments = ((total_chars - 1) // 67) + 1  # 67 chars per segment for multi-part Unicode
            else:
                segments = ((total_chars - 1) // 153) + 1  # 153 chars per segment for multi-part GSM-7
        
        cost = segments * rate
        
        return {
            'segments': segments,
            'encoding': encoding,
            'cost': cost,
            'chars_per_segment': chars_per_segment,
            'total_chars': total_chars,
            'rate_per_segment': rate
        }

    def send_sms(self, mobile_number, message_body):
        """
        Send SMS using Mutho SMS API
        
        Args:
            mobile_number (str): Mobile number in format 8801XXXXXXX
            message_body (str): SMS message content
            
        Returns:
            dict: Response from API with success status
        """
        if not self.is_active:
            return {'success': False, 'error': 'SMS service is not active'}
        
        # Validate mobile number format
        if not mobile_number or len(mobile_number) < 11:
            return {'success': False, 'error': 'Invalid mobile number format'}
        
        # Clean mobile number (remove spaces, dashes, etc.)
        clean_mobile = ''.join(filter(str.isdigit, mobile_number))
        
        # Ensure mobile starts with 880 for Bangladesh
        if clean_mobile.startswith('01'):
            clean_mobile = '88' + clean_mobile
        elif clean_mobile.startswith('8801'):
            pass  # Already correct format
        elif not clean_mobile.startswith('880'):
            clean_mobile = '880' + clean_mobile.lstrip('0')
        
        try:
            # Prepare API parameters
            params = {
                'token': self.api_token,
                'tono': clean_mobile,
                'smsbody': message_body,
                'ismask': 'yes' if self.mask_enabled else 'no'
            }
            
            # Make API request
            response = requests.get(self.api_url, params=params, timeout=30)
            
            # Log the request for debugging
            _logger.info(f"Mutho SMS API Request: URL={self.api_url}, Mobile={clean_mobile}")
            _logger.info(f"Mutho SMS API Response: Status={response.status_code}, Text={response.text}")
            
            # Parse response and check for success
            # Calculate SMS cost before sending
            cost_info = self.calculate_sms_cost(message_body)
            
            try:
                response_data = json.loads(response.text)
                
                # Check if SMS was successful based on API response content
                is_success = (
                    response_data.get('message') == 'Success' and 
                    response_data.get('smsid') is not None
                )
                
                if is_success:
                    _logger.info(f"SMS successful, updating statistics for service ID {self.id}")
                    
                    # Update statistics using SQL for guaranteed database update
                    self.env.cr.execute("""
                        UPDATE hospital_mutho_sms 
                        SET 
                            total_sms_sent = total_sms_sent + 1,
                            successful_sms = successful_sms + 1,
                            current_balance = %s,
                            last_balance_check = %s
                        WHERE id = %s
                    """, (
                        float(response_data.get('balance', 0)),
                        fields.Datetime.now(),
                        self.id
                    ))
                    
                    # Force database commit of statistics
                    self.env.cr.commit()
                    
                    # Invalidate cache to reflect updated values
                    self.invalidate_recordset()
                    
                    # Log successful SMS
                    self.env['hospital.sms.log'].sudo().create({
                        'mobile_number': clean_mobile,
                        'message_body': message_body,
                        'status': 'sent',
                        'response_data': response.text,
                        'response_code': str(response.status_code),
                        'api_service': 'mutho_sms',
                        'sms_id': response_data.get('smsid'),
                        'api_balance': response_data.get('balance'),
                        'sms_count': response_data.get('smscount', 1),
                        'sms_encoding': cost_info['encoding'],
                        'sms_segments': cost_info['segments'],
                        'sms_cost': cost_info['cost'],
                        'chars_per_segment': cost_info['chars_per_segment'],
                        'total_characters': cost_info['total_chars']
                    })
                    
                    return {
                        'success': True,
                        'message': f'SMS sent successfully! Cost: {self.currency_id.symbol}{cost_info["cost"]:.2f} ({cost_info["segments"]} segments, {cost_info["encoding"].upper()}), Balance: {self.currency_id.symbol}{response_data.get("balance", "N/A")}',
                        'response': response.text,
                        'mobile': clean_mobile,
                        'sms_id': response_data.get('smsid'),
                        'balance': response_data.get('balance'),
                        'sms_count': response_data.get('smscount'),
                        'cost_info': cost_info
                    }
                else:
                    # SMS failed based on API response
                    _logger.warning(f"SMS failed based on API response: {response_data}")
                    
                    # Update failed statistics using SQL for guaranteed database update
                    self.env.cr.execute("""
                        UPDATE hospital_mutho_sms 
                        SET 
                            total_sms_sent = total_sms_sent + 1,
                            failed_sms = failed_sms + 1
                        WHERE id = %s
                    """, (self.id,))
                    
                    # Force database commit of statistics
                    self.env.cr.commit()
                    
                    # Invalidate cache to reflect updated values
                    self.invalidate_recordset()
                    
                    self.env['hospital.sms.log'].sudo().create({
                        'mobile_number': clean_mobile,
                        'message_body': message_body,
                        'status': 'failed',
                        'response_data': response.text,
                        'response_code': str(response.status_code),
                        'api_service': 'mutho_sms'
                    })
                    
                    # Enhanced error detection and troubleshooting
                    error_message = f'SMS API response indicates failure: {response.text}'
                    
                    # Check for specific error patterns and provide troubleshooting
                    if '"message":"Not Found!"' in response.text:
                        error_message = (
                            f"SMS API returned 'Not Found!' error. This typically happens during bulk SMS operations. "
                            f"Troubleshooting tips:\n"
                            f"• Increase SMS delay to 2-3 seconds between messages\n"
                            f"• Use smaller batch sizes (max 50 SMS at a time)\n"
                            f"• Ensure stable internet connection\n"
                            f"• Try sending one by one if bulk fails\n"
                            f"Response: {response.text}"
                        )
                    
                    return {
                        'success': False,
                        'error': error_message
                    }
                        
            except json.JSONDecodeError:
                _logger.warning(f"Response is not valid JSON: {response.text}")
                
                # For non-JSON responses, check HTTP status code
                if response.status_code in [200, 201]:
                    # Treat as successful for backward compatibility
                    _logger.info(f"Non-JSON successful response for service ID {self.id}")
                    
                    # Update statistics using SQL for guaranteed database update
                    self.env.cr.execute("""
                        UPDATE hospital_mutho_sms 
                        SET 
                            total_sms_sent = total_sms_sent + 1,
                            successful_sms = successful_sms + 1
                        WHERE id = %s
                    """, (self.id,))
                    
                    # Force database commit of statistics
                    self.env.cr.commit()
                    
                    # Invalidate cache to reflect updated values
                    self.invalidate_recordset()
                    
                    self.env['hospital.sms.log'].sudo().create({
                        'mobile_number': clean_mobile,
                        'message_body': message_body,
                        'status': 'sent',
                        'response_data': response.text,
                        'api_service': 'mutho_sms'
                    })
                    
                    return {
                        'success': True,
                        'message': 'SMS sent successfully',
                        'response': response.text,
                        'mobile': clean_mobile
                    }
                else:
                    # Non-200/201 status and non-JSON response = failure
                    _logger.warning(f"Non-JSON failed response for service ID {self.id}")
                    
                    # Update failed statistics using SQL for guaranteed database update
                    self.env.cr.execute("""
                        UPDATE hospital_mutho_sms 
                        SET 
                            total_sms_sent = total_sms_sent + 1,
                            failed_sms = failed_sms + 1
                        WHERE id = %s
                    """, (self.id,))
                    
                    # Force database commit of statistics
                    self.env.cr.commit()
                    
                    # Invalidate cache to reflect updated values
                    self.invalidate_recordset()
                    
                    self.env['hospital.sms.log'].sudo().create({
                        'mobile_number': clean_mobile,
                        'message_body': message_body,
                        'status': 'failed',
                        'response_data': response.text,
                        'response_code': str(response.status_code),
                        'api_service': 'mutho_sms'
                    })
                    
                    # Enhanced error handling with specific troubleshooting for common issues
                    error_message = f'SMS API error (HTTP {response.status_code}): {response.text}'
                    
                    # 403 Forbidden - Usually VPN/IP whitelisting issue
                    if response.status_code == 403:
                        error_message = (
                            f"❌ 403 Forbidden Error - Authentication/IP Issue\n\n"
                            f"This error typically occurs due to:\n"
                            f"• VPN connection blocking SMS API access\n"
                            f"• IP address not whitelisted with Mutho SMS\n"
                            f"• Invalid API token\n\n"
                            f"Troubleshooting Steps:\n"
                            f"1. 🔹 Turn OFF your VPN connection\n"
                            f"2. 🔹 Contact Mutho SMS support to whitelist your IP\n"
                            f"3. 🔹 Verify your API token is correct\n"
                            f"4. 🔹 Try from a different network\n\n"
                            f"Response: {response.text}"
                        )
                    
                    return {
                        'success': False,
                        'error': error_message
                    }
                    
        except requests.exceptions.RequestException as e:
            # Update failed statistics using SQL for guaranteed database update
            _logger.error(f"Request exception for service ID {self.id}: {str(e)}")
            
            self.env.cr.execute("""
                UPDATE hospital_mutho_sms 
                SET 
                    total_sms_sent = total_sms_sent + 1,
                    failed_sms = failed_sms + 1
                WHERE id = %s
            """, (self.id,))
            
            # Force database commit of statistics
            self.env.cr.commit()
            
            # Refresh record to show updated values
            self.refresh()
            
            error_message = f"SMS API connection error: {str(e)}"
            _logger.error(error_message)
            
            # Log failed SMS
            self.env['hospital.sms.log'].sudo().create({
                'mobile_number': clean_mobile,
                'message_body': message_body,
                'status': 'failed',
                'response_data': error_message,
                'response_code': 'EXCEPTION',
                'api_service': 'mutho_sms'
            })
            
            return {
                'success': False,
                'error': error_message
            }
        
        except Exception as e:
            error_message = f"Unexpected error: {str(e)}"
            _logger.error(error_message)
            return {
                'success': False,
                'error': error_message
            }

    def send_bulk_sms(self, mobile_numbers, message_body, campaign_id=None):
        """
        Send bulk SMS using Mutho Bulk SMS API
        
        Args:
            mobile_numbers (list): List of mobile numbers in format ['8801XXXXXXX', '8801YYYYYYY']
            message_body (str): SMS message content
            campaign_id (int, optional): Marketing campaign ID for cost tracking
            
        Returns:
            dict: Response from API with success status and details
        """
        if not self.is_active:
            return {'success': False, 'error': 'SMS service is not active'}
        
        if not self.bulk_sms_enabled:
            return {'success': False, 'error': 'Bulk SMS is not enabled. Please enable it in SMS service settings.'}
            
        if not mobile_numbers or len(mobile_numbers) == 0:
            return {'success': False, 'error': 'No mobile numbers provided'}
        
        # Clean and format mobile numbers
        clean_numbers = []
        for number in mobile_numbers:
            clean_mobile = ''.join(filter(str.isdigit, str(number)))
            
            # Ensure mobile starts with 880 for Bangladesh
            if clean_mobile.startswith('01'):
                clean_mobile = '88' + clean_mobile
            elif clean_mobile.startswith('8801'):
                pass  # Already correct format
            elif not clean_mobile.startswith('880'):
                clean_mobile = '880' + clean_mobile.lstrip('0')
                
            clean_numbers.append(clean_mobile)
        
        # Calculate SMS cost for bulk message
        cost_info = self.calculate_sms_cost(message_body)
        total_cost = cost_info['cost'] * len(clean_numbers)
        
        try:
            # Prepare bulk SMS payload
            payload = {
                'token': self.api_token,
                'mobileNumbers': clean_numbers,
                'message': message_body,
                'ismask': 'yes' if self.mask_enabled else 'no',
                'mask': self.sms_mask_name if self.mask_enabled else ''
            }
            
            # Log the request
            _logger.info(f"Bulk SMS API Request: URL={self.bulk_api_url}, Count={len(clean_numbers)} numbers")
            
            # Make API request using POST method
            headers = {
                'Content-Type': 'application/json',
                'x-access-token': self.api_token
            }
            
            response = requests.post(
                self.bulk_api_url, 
                headers=headers, 
                json=payload, 
                timeout=60  # Longer timeout for bulk requests
            )
            
            _logger.info(f"Bulk SMS API Response: Status={response.status_code}, Text={response.text}")
            
            # Parse response
            try:
                response_data = json.loads(response.text)
                
                # Check for success - accept 200, 201, 202 status codes
                is_success = (
                    response.status_code in [200, 201, 202] and 
                    ('success' not in response_data or response_data.get('success', True)) and
                    response_data.get('message') == 'Bulk SMS sent successfully.'
                )
                
                if is_success:
                    # Update statistics
                    sms_count = len(clean_numbers)
                    
                    self.env.cr.execute("""
                        UPDATE hospital_mutho_sms 
                        SET 
                            total_sms_sent = total_sms_sent + %s,
                            successful_sms = successful_sms + %s,
                            current_balance = COALESCE(%s, current_balance),
                            last_balance_check = NOW()
                        WHERE id = %s
                    """, (sms_count, sms_count, response_data.get('balance'), self.id))
                    
                    self.env.cr.commit()
                    self.invalidate_recordset()
                    
                    # Get campaign total cost for proper cost distribution
                    campaign_total_cost = 0.0
                    if campaign_id:
                        campaign = self.env['hospital.marketing.campaign'].browse(campaign_id)
                        if campaign.exists():
                            campaign_total_cost = campaign.actual_total_cost
                    
                    # Calculate cost per SMS (either from campaign or cost_info)
                    cost_per_sms = cost_info['cost']
                    if campaign_total_cost > 0 and len(clean_numbers) > 0:
                        cost_per_sms = campaign_total_cost / len(clean_numbers)
                    
                    # Log successful bulk SMS
                    for mobile in clean_numbers:
                        self.env['hospital.sms.log'].sudo().create({
                            'mobile_number': mobile,
                            'message_body': message_body,
                            'status': 'sent',
                            'response_data': f'Bulk SMS: {response.text}',
                            'response_code': str(response.status_code),
                            'api_service': 'mutho_bulk_sms',
                            'sms_count': cost_info['segments'],
                            'api_balance': response_data.get('balance'),
                            'sms_encoding': cost_info['encoding'],
                            'sms_segments': cost_info['segments'],
                            'sms_cost': cost_per_sms,
                            'chars_per_segment': cost_info['chars_per_segment'],
                            'total_characters': cost_info['total_chars']
                        })
                    
                    return {
                        'success': True,
                        'message': f'Bulk SMS sent successfully to {sms_count} numbers! Total Cost: {self.currency_id.symbol}{total_cost:.2f} ({cost_info["segments"]} segments each, {cost_info["encoding"].upper()}), Balance: {self.currency_id.symbol}{response_data.get("balance", "N/A")}',
                        'response': response.text,
                        'sent_count': sms_count,
                        'balance': response_data.get('balance'),
                        'total_cost': total_cost,
                        'cost_per_sms': cost_info['cost'],
                        'cost_info': cost_info
                    }
                else:
                    # Handle bulk SMS failure
                    error_message = response_data.get('message', 'Bulk SMS failed')
                    
                    # Update failed statistics
                    sms_count = len(clean_numbers)
                    self.env.cr.execute("""
                        UPDATE hospital_mutho_sms 
                        SET 
                            total_sms_sent = total_sms_sent + %s,
                            failed_sms = failed_sms + %s
                        WHERE id = %s
                    """, (sms_count, sms_count, self.id))
                    
                    self.env.cr.commit()
                    self.invalidate_recordset()
                    
                    # Log failed bulk SMS
                    for mobile in clean_numbers:
                        self.env['hospital.sms.log'].sudo().create({
                            'mobile_number': mobile,
                            'message_body': message_body,
                            'status': 'failed',
                            'response_data': f'Bulk SMS Failed: {response.text}',
                            'response_code': str(response.status_code),
                            'api_service': 'mutho_bulk_sms'
                        })
                    
                    return {
                        'success': False,
                        'error': f'Bulk SMS API error: {error_message}'
                    }
                    
            except json.JSONDecodeError:
                # Handle non-JSON response
                if response.status_code == 200:
                    # Assume success for 200 status
                    sms_count = len(clean_numbers)
                    
                    self.env.cr.execute("""
                        UPDATE hospital_mutho_sms 
                        SET 
                            total_sms_sent = total_sms_sent + %s,
                            successful_sms = successful_sms + %s
                        WHERE id = %s
                    """, (sms_count, sms_count, self.id))
                    
                    self.env.cr.commit()
                    
                    return {
                        'success': True,
                        'message': f'Bulk SMS sent successfully to {sms_count} numbers',
                        'response': response.text,
                        'sent_count': sms_count
                    }
                else:
                    # Handle HTTP error with enhanced troubleshooting
                    error_message = f'Bulk SMS API error (HTTP {response.status_code}): {response.text}'
                    
                    if response.status_code == 403:
                        error_message = (
                            f"❌ 403 Forbidden Error - Bulk SMS Authentication Issue\n\n"
                            f"Troubleshooting for Bulk SMS:\n"
                            f"• Turn OFF VPN connection\n"
                            f"• Ensure IP is whitelisted for bulk API\n"
                            f"• Verify API token has bulk SMS permissions\n"
                            f"• Check x-access-token header format\n\n"
                            f"Response: {response.text}"
                        )
                    
                    return {
                        'success': False,
                        'error': error_message
                    }
                    
        except requests.exceptions.RequestException as e:
            error_message = f"Bulk SMS API connection error: {str(e)}"
            _logger.error(error_message)
            
            return {
                'success': False,
                'error': error_message
            }
        except Exception as e:
            error_message = f"Unexpected bulk SMS error: {str(e)}"
            _logger.error(error_message)
            return {
                'success': False,
                'error': error_message
            }
    
    def action_test_sms(self):
        """Test SMS sending functionality"""
        if not self.test_mobile:
            raise UserError("Please enter a test mobile number first.")
        
        test_message = f"Test SMS from {self.env.company.name}. Hospital Management System is working properly. Time: {fields.Datetime.now()}"
        
        result = self.send_sms(self.test_mobile, test_message)
        
        if result['success']:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '✅ Test SMS Sent!',
                    'message': f'Test SMS sent successfully to {result["mobile"]}',
                    'type': 'success',
                    'sticky': False
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '❌ Test SMS Failed!',
                    'message': f'SMS failed: {result["error"]}',
                    'type': 'danger',
                    'sticky': True
                }
            }
    
    @api.depends('current_balance', 'low_balance_warning')
    def _compute_is_balance_low(self):
        """Compute if current balance is below warning threshold"""
        for record in self:
            record.is_balance_low = (
                record.current_balance > 0 and 
                record.current_balance < record.low_balance_warning
            )

    def _compute_total_sms_cost(self):
        for service in self:
            # Sum all SMS costs from logs
            total = self.env['hospital.sms.log'].search([
                ('status', '=', 'sent'),
                ('sms_cost', '>', 0)
            ])
            service.total_sms_cost = sum(total.mapped('sms_cost'))
    
    @api.model
    def get_active_service(self):
        """Get active SMS service"""
        service = self.search([('is_active', '=', True)], limit=1)
        return service  # Return None if no active service found - don't auto-create

    def action_recalculate_total_cost(self):
        """Recalculate total SMS cost from SMS logs"""
        total_cost = 0.0
        
        # Sum costs from SMS logs for this service
        sms_logs = self.env['hospital.sms.log'].search([
            ('status', '=', 'sent'),
            '|',
            ('api_service', '=', 'mutho_sms'),
            ('api_service', '=', 'mutho_bulk_sms')
        ])
        
        for log in sms_logs:
            if log.sms_cost:
                total_cost += log.sms_cost
            else:
                # Fallback calculation if cost is not stored
                if log.message_body:
                    cost_info = self.calculate_sms_cost(log.message_body)
                    total_cost += cost_info['cost']
                    # Update the log with calculated cost
                    log.write({
                        'sms_cost': cost_info['cost'],
                        'sms_encoding': cost_info['encoding'],
                        'sms_segments': cost_info['segments'],
                        'chars_per_segment': cost_info['chars_per_segment'],
                        'total_characters': cost_info['total_chars']
                    })
        
        # Update total cost
        self.write({'total_sms_cost': total_cost})
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': '💰 Cost Recalculated',
                'message': f'Total SMS cost updated: {self.currency_id.symbol}{total_cost:.2f} from {len(sms_logs)} SMS records',
                'type': 'success'
            }
        }

    def action_check_current_ip(self):
        """Check current IP address for whitelisting"""
        try:
            # Get current public IP
            ip_response = requests.get('https://api.ipify.org?format=json', timeout=10)
            ip_data = ip_response.json()
            current_ip = ip_data.get('ip', 'Unable to detect')
            
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '🌐 Current IP Address',
                    'message': f'Your current public IP: {current_ip}\n\nShare this IP with Mutho SMS support for whitelisting if you experience 403 Forbidden errors.',
                    'type': 'info',
                    'sticky': True
                }
            }
        except Exception as e:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '❌ IP Check Failed',
                    'message': f'Could not detect IP address: {str(e)}',
                    'type': 'danger'
                }
            }

    def action_validate_token(self):
        """Validate API token by making a test request"""
        try:
            # Use a minimal request to validate token
            params = {
                'token': self.api_token,
                'tono': '8801700000000',  # Test number
                'smsbody': 'Token validation test',
                'ismask': 'no'
            }
            
            response = requests.get(self.api_url, params=params, timeout=10)
            
            if response.status_code == 403:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': '❌ Token Validation Failed',
                        'message': '403 Forbidden: Token invalid or IP not whitelisted.\n\nCheck your token and ensure your IP is whitelisted.',
                        'type': 'danger',
                        'sticky': True
                    }
                }
            elif response.status_code == 200:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': '✅ Token Valid',
                        'message': 'API token is valid and connection successful.',
                        'type': 'success'
                    }
                }
            else:
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': '⚠️ Token Check',
                        'message': f'HTTP {response.status_code}: {response.text}',
                        'type': 'warning'
                    }
                }
                
        except Exception as e:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '❌ Connection Error',
                    'message': f'Could not validate token: {str(e)}',
                    'type': 'danger'
                }
            }

    def action_test_api_connection(self):
        """Test API connection without sending SMS"""
        try:
            # Simple GET request to test connectivity
            response = requests.get(self.api_url.replace('/sendsms', ''), timeout=10)
            
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '🔌 API Connection Test',
                    'message': f'Connection Status: {response.status_code}\nResponse: {response.text[:100]}...',
                    'type': 'info' if response.status_code < 400 else 'warning',
                    'sticky': True
                }
            }
        except Exception as e:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '❌ Connection Failed',
                    'message': f'Could not connect to API: {str(e)}',
                    'type': 'danger'
                }
            }

    def action_test_bulk_simulation(self):
        """Simulate bulk SMS sending to test for 404 errors"""
        if not self.test_mobile:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': '⚠️ Test Mobile Required',
                    'message': 'Please set a test mobile number first.',
                    'type': 'warning'
                }
            }
        
        # Send 3 SMS in quick succession to simulate bulk behavior
        results = []
        for i in range(3):
            message = f"Bulk SMS simulation test #{i+1} - Testing for 404 errors"
            result = self.send_sms(self.test_mobile, message)
            results.append(f"SMS {i+1}: {'✅ Success' if result['success'] else '❌ Failed - ' + result['error']}")
            
            # Small delay between messages
            import time
            time.sleep(0.5)
        
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': '📱 Bulk SMS Simulation Results',
                'message': '\n'.join(results),
                'type': 'info',
                'sticky': True
            }
        }


class SMSTemplate(models.Model):
    _name = 'hospital.sms.template'
    _description = 'SMS Templates for Hospital'
    _rec_name = 'name'
    _inherit = ['mail.thread']

    name = fields.Char(string="Template Name", required=True,tracking=True)
    template_type = fields.Selection([
        ('patient_registration', 'Patient Registration'),
        ('appointment_confirmation', 'Appointment Confirmation'),
        ('appointment_reminder', 'Appointment Reminder'),
        ('payment_confirmation', 'Payment Confirmation'),
        ('treatment_reminder', 'Treatment Reminder'),
        ('booking_fee_payment', 'Booking Fee Payment'),
        ('full_package_payment', 'Full Package Payment'),
        ('session_payment', 'Session Payment'),
        ('advance_payment', 'Advance/Partial Payment'),
        ('session_reminder_paid', 'Session Reminder - Paid'),
        ('session_reminder_unpaid', 'Session Reminder - Unpaid'),
        ('missed_session_paid', 'Missed Session - Paid'),
        ('missed_session_unpaid', 'Missed Session - Unpaid'),
        ('custom', 'Custom Template')
    ], string="Template Type", required=True,tracking=True)
    
    message_template = fields.Text(
        string="Message Template", 
        required=True,
        help="Use placeholders: {patient_name}, {patient_id}, {contact_number}, {registration_date}, {company_name}, {appointment_date}, {doctor_name}, etc.",
        tracking=True
    )
    
    is_active = fields.Boolean(string="Active", default=True,tracking=True)
    
    # Template Variables Help
    available_variables = fields.Text(
        string="Available Variables",
        default="""
Patient Registration:
- {patient_name}: Patient's full name
- {patient_id}: Patient ID number
- {contact_number}: Patient's mobile number
- {registration_date}: Registration date
- {company_name}: Hospital/Company name
- {address}: Patient's address

Appointment:
- {appointment_date}: Appointment date (25 December 2023)
- {appointment_time}: Appointment time (07:30 PM)
- {appointment_datetime}: Full appointment (25 December 2023 at 07:30 PM)
- {doctor_name}: Doctor's name
- {doctor_title}: Doctor's title (Dr., Prof., etc.)
- {appointment_fee}: Appointment fee amount (e.g., $500 or 500)
- {service_name}: Service name (Hair Transplant, Consultation)
- {service_type}: Service type (skin, ht, etc.)
- {hospital_name}: Hospital/Company name
- {hospital_address}: Hospital full address
- {hospital_phone}: Hospital contact number

Payment:
- {payment_amount}: Payment amount
- {service_name}: Service/package name
- {payment_date}: Payment date

General:
- {current_date}: Current date
- {current_time}: Current time
        """,
        readonly=True,
        tracking = True
    )
    
    @api.model
    def get_default_templates(self):
        """Default templates are now created via data files - this method is deprecated"""
        # Templates are automatically created via data/sms_templates_data.xml
        # This ensures consistent templates across installations
        pass
    
    def format_message(self, **kwargs):
        """Format message template with provided variables"""
        try:
            return self.message_template.format(**kwargs)
        except KeyError as e:
            _logger.warning(f"Missing template variable: {e}")
            return self.message_template
        except Exception as e:
            _logger.error(f"Template formatting error: {e}")
            return self.message_template


class SMSLog(models.Model):
    _name = 'hospital.sms.log'
    _description = 'SMS Sending Log'
    _order = 'create_date desc'
    _rec_name = 'mobile_number'

    mobile_number = fields.Char(string="Mobile Number", required=True)
    message_body = fields.Text(string="Message Content", required=True)
    status = fields.Selection([
        ('sent', 'Sent Successfully'),
        ('failed', 'Failed'),
        ('pending', 'Pending')
    ], string="Status", required=True)
    
    response_data = fields.Text(string="API Response")
    response_code = fields.Char(string="Response Code", help="API response code (200, 202, 400, etc.)")
    api_service = fields.Char(string="SMS Service", default="mutho_sms")

    # Enhanced API Response Fields
    sms_id = fields.Char(string="SMS ID", help="Unique SMS ID from API response")
    api_balance = fields.Float(string="API Account Balance", help="Remaining balance in SMS account")
    sms_count = fields.Integer(string="SMS Count", default=1, help="Number of SMS units consumed")

    # Currency
    currency_id = fields.Many2one('res.currency', string='Currency', default=lambda self: self.env.company.currency_id)

    # SMS Cost Information
    sms_encoding = fields.Selection([
        ('gsm7', 'English (GSM-7)'),
        ('unicode', 'Bangla/Unicode')
    ], string="SMS Encoding", help="Character encoding used for this SMS")
    sms_segments = fields.Integer(string="SMS Segments", default=1, help="Number of SMS segments")
    sms_cost = fields.Monetary(string="SMS Cost", currency_field='currency_id', help="Calculated cost for this SMS")
    chars_per_segment = fields.Integer(string="Chars per Segment", help="Character limit per segment")
    total_characters = fields.Integer(string="Total Characters", help="Total characters in message")
    
    # Related Information
    patient_id = fields.Many2one('hospital.patient', string="Related Patient")
    appointment_id = fields.Many2one('hospital.appointment', string="Related Appointment")
    
    create_date = fields.Datetime(string="Sent Date", readonly=True)
    create_uid = fields.Many2one('res.users', string="Sent By", readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to log SMS activity"""
        sms_logs = super().create(vals_list)
        
        for sms_log in sms_logs:
            # Log SMS sending activity if successful
            if sms_log.status == 'sent':
                self.env['hospital.user.activity.log'].log_activity(
                    user_id=sms_log.create_uid.id,
                    activity_type='sms_sent',
                    patient_id=sms_log.patient_id.id if sms_log.patient_id else None,
                    description=f"SMS sent to {sms_log.mobile_number}: {sms_log.message_body[:50]}..."
                )
        
        return sms_logs