# -*- coding: utf-8 -*-
# models/mutho_sms_service.py - Mutho SMS API Integration

from odoo import models, fields, api
from odoo.exceptions import UserError, ValidationError
import requests
import logging
import json

_logger = logging.getLogger(__name__)


class MuthoSMSService(models.Model):
    _name = 'mutho.sms.service'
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
        tracking=True
    )

    # Service Status
    is_active = fields.Boolean(string="Active", default=True, tracking=True)
    mask_enabled = fields.Boolean(string="Enable SMS Masking", default=False, tracking=True)

    # Bulk SMS Configuration
    bulk_sms_enabled = fields.Boolean(
        string="Enable Bulk SMS API",
        default=False,
        help="Use bulk SMS API for campaigns with multiple recipients",
        tracking=True
    )
    bulk_api_url = fields.Char(
        string="Bulk SMS API URL",
        default="https://muthosms.com/muthoapi/smsapi/sendbulksms",
        help="Bulk SMS API endpoint",
        tracking=True
    )
    bulk_batch_size = fields.Integer(
        string="Bulk Batch Size",
        default=100,
        help="Number of SMS to send in each bulk request",
        tracking=True
    )
    sms_mask_name = fields.Char(
        string="SMS Mask Name",
        help="Company name to show as SMS sender when masking is enabled",
        tracking=True
    )

    # Statistics
    total_sms_sent = fields.Integer(string="Total SMS Sent", default=0, readonly=True)
    successful_sms = fields.Integer(string="Successful SMS", default=0, readonly=True)
    failed_sms = fields.Integer(string="Failed SMS", default=0, readonly=True)

    # Balance Monitoring
    current_balance = fields.Float(
        string="Current API Balance",
        readonly=True,
        help="Last known account balance"
    )
    last_balance_check = fields.Datetime(string="Last Balance Update", readonly=True)
    low_balance_warning = fields.Float(
        string="Low Balance Warning",
        default=50.0,
        help="Show warning when balance goes below this amount",
        tracking=True
    )
    is_balance_low = fields.Boolean(
        string="Is Balance Low",
        compute="_compute_is_balance_low",
        store=True,
        help="True if current balance is below warning threshold"
    )

    # SMS Costing Configuration
    sms_rate_gsm7 = fields.Float(
        string="GSM-7 Rate (৳)",
        default=0.40,
        help="Rate per segment for English/GSM-7 SMS (160 chars)",
        tracking=True
    )
    sms_rate_unicode = fields.Float(
        string="Unicode Rate (৳)",
        default=0.40,
        help="Rate per segment for Bangla/Unicode SMS (70 chars)",
        tracking=True
    )

    # Cost Tracking
    total_sms_cost = fields.Float(
        string="Total SMS Cost (৳)",
        default=0.0,
        help="Total amount spent on SMS"
    )

    # Test Configuration
    test_mobile = fields.Char(
        string="Test Mobile Number",
        help="Mobile number for testing SMS API (e.g., 8801XXXXXXX)",
        tracking=True
    )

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
            mobile_number (str): Mobile number in format 8801XXXXXXX or international format
            message_body (str): SMS message content

        Returns:
            dict: Response from API with success status
        """
        if not self.is_active:
            return {'success': False, 'error': 'SMS service is not active'}

        # Validate mobile number format
        if not mobile_number or len(str(mobile_number).strip()) < 10:
            return {'success': False, 'error': 'Invalid mobile number format'}

        # Format phone number for Bangladesh using phonenumbers library
        try:
            import phonenumbers
            from phonenumbers import NumberParseException

            # Try to parse the number
            # If it starts with '+', parse as-is
            # If it starts with '0', assume Bangladesh
            # Otherwise, try to parse with country code

            parsed_number = None
            original_number = str(mobile_number).strip()

            try:
                # First, try parsing as international format
                if original_number.startswith('+'):
                    parsed_number = phonenumbers.parse(original_number, None)
                elif original_number.startswith('00'):
                    # 00 is international prefix
                    parsed_number = phonenumbers.parse('+' + original_number[2:], None)
                elif original_number.startswith('01'):
                    # Local Bangladesh format
                    parsed_number = phonenumbers.parse(original_number, 'BD')
                elif original_number.startswith('88'):
                    # Bangladesh with country code (880)
                    parsed_number = phonenumbers.parse('+' + original_number, None)
                else:
                    # Try parsing as-is, default to Bangladesh
                    try:
                        parsed_number = phonenumbers.parse(original_number, 'BD')
                    except:
                        parsed_number = phonenumbers.parse('+' + original_number, None)
            except NumberParseException:
                _logger.warning(f"Could not parse phone number: {original_number}")
                # Fall back to old logic if parsing fails
                parsed_number = None

            # If we successfully parsed the number, check if it's Bangladesh
            if parsed_number:
                country_code = parsed_number.country_code

                # MuthoSMS only supports Bangladesh numbers (country code 880)
                if country_code != 880:
                    return {
                        'success': False,
                        'error': f'MuthoSMS only supports Bangladesh numbers. Detected country code: +{country_code}. Please use a Bangladesh phone number.'
                    }

                # Format for Bangladesh: 880XXXXXXXXXX (13 digits) or 880XXXXXXXXX (12 digits for mobile)
                national_number = str(parsed_number.national_number)
                clean_mobile = f"880{national_number}"

                # Validate final format
                if len(clean_mobile) not in [13, 14]:
                    # Try without leading zero from national number
                    national_number = national_number.lstrip('0')
                    clean_mobile = f"880{national_number}"

                _logger.info(f"Parsed number: {original_number} -> {clean_mobile}")
            else:
                # Fallback to simple digit extraction for Bangladesh numbers only
                clean_mobile = ''.join(filter(str.isdigit, original_number))

                # Only handle Bangladesh local numbers
                if clean_mobile.startswith('01'):
                    clean_mobile = '88' + clean_mobile
                elif clean_mobile.startswith('8801'):
                    pass  # Already correct format
                elif clean_mobile.startswith('880'):
                    pass  # Already has country code
                else:
                    # Unknown format - reject international numbers in fallback mode
                    return {
                        'success': False,
                        'error': f'Invalid phone number format: {original_number}. Please use Bangladesh format: 01XXXXXXXXX or +8801XXXXXXXXX'
                    }

        except ImportError:
            # phonenumbers not installed - use basic Bangladesh-only logic
            _logger.warning("phonenumbers library not installed. Only Bangladesh local numbers supported.")
            clean_mobile = ''.join(filter(str.isdigit, mobile_number))

            # Only handle Bangladesh local numbers
            if clean_mobile.startswith('01'):
                clean_mobile = '88' + clean_mobile
            elif clean_mobile.startswith('8801'):
                pass  # Already correct format
            elif clean_mobile.startswith('880'):
                pass  # Already has country code
            else:
                return {
                    'success': False,
                    'error': 'Install phonenumbers library for international number support. Currently only Bangladesh format supported: 01XXXXXXXXX or +8801XXXXXXXXX'
                }

        # Final validation for MuthoSMS requirements (11 or 13 digits)
        if len(clean_mobile) not in [11, 13, 14]:
            return {
                'success': False,
                'error': f'Invalid mobile number length: {len(clean_mobile)} digits. MuthoSMS requires 11 or 13 digits. Formatted number: {clean_mobile}'
            }

        try:
            # Prepare API parameters
            params = {
                'token': self.api_token,
                'tono': clean_mobile,
                'smsbody': message_body,
                'ismask': 'yes' if self.mask_enabled else 'no'
            }
            
            # Add mask parameter if masking is enabled
            if self.mask_enabled and self.sms_mask_name:
                params['mask'] = self.sms_mask_name

            # Make API request
            response = requests.get(self.api_url, params=params, timeout=30)

            # Log the request for debugging
            _logger.info(f"Mutho SMS API Request: URL={self.api_url}, Mobile={clean_mobile}")
            _logger.info(f"Mutho SMS API Response: Status={response.status_code}, Text={response.text}")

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

                    # DO NOT update statistics here to avoid concurrent update issues
                    # Statistics will be updated in batch after all sends complete
                    # Just update balance and timestamp using SQL to avoid serialization conflicts
                    self.env.cr.execute("""
                        UPDATE mutho_sms_service
                        SET current_balance = %s,
                            last_balance_check = %s
                        WHERE id = %s
                    """, (float(response_data.get('balance', 0)), fields.Datetime.now(), self.id))

                    # Log successful SMS
                    self.env['mutho.sms.log'].sudo().create({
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
                        'message': f'SMS sent successfully! Cost: ৳{cost_info["cost"]:.2f} ({cost_info["segments"]} segments, {cost_info["encoding"].upper()}), Balance: ৳{response_data.get("balance", "N/A")}',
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

                    # Update failed statistics
                    self.write({
                        'total_sms_sent': self.total_sms_sent + 1,
                        'failed_sms': self.failed_sms + 1,
                    })

                    self.env['mutho.sms.log'].sudo().create({
                        'mobile_number': clean_mobile,
                        'message_body': message_body,
                        'status': 'failed',
                        'response_data': response.text,
                        'response_code': str(response.status_code),
                        'api_service': 'mutho_sms'
                    })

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
                    self.write({
                        'total_sms_sent': self.total_sms_sent + 1,
                        'successful_sms': self.successful_sms + 1,
                    })

                    self.env['mutho.sms.log'].sudo().create({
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
                    # Handle errors with specific troubleshooting
                    self.write({
                        'total_sms_sent': self.total_sms_sent + 1,
                        'failed_sms': self.failed_sms + 1,
                    })

                    self.env['mutho.sms.log'].sudo().create({
                        'mobile_number': clean_mobile,
                        'message_body': message_body,
                        'status': 'failed',
                        'response_data': response.text,
                        'response_code': str(response.status_code),
                        'api_service': 'mutho_sms'
                    })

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
            # Update failed statistics
            _logger.error(f"Request exception for service ID {self.id}: {str(e)}")

            self.write({
                'total_sms_sent': self.total_sms_sent + 1,
                'failed_sms': self.failed_sms + 1,
            })

            error_message = f"SMS API connection error: {str(e)}"
            _logger.error(error_message)

            # Log failed SMS
            self.env['mutho.sms.log'].sudo().create({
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

    def action_test_sms(self):
        """Test SMS sending functionality"""
        if not self.test_mobile:
            raise UserError("Please enter a test mobile number first.")

        test_message = f"Test SMS from {self.env.company.name}. MuthoSMS Integration is working properly. Time: {fields.Datetime.now()}"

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


    def update_sms_statistics(self, success_count=0, failed_count=0):
        """
        Update SMS statistics in batch to avoid concurrent update conflicts.
        Uses SQL UPDATE with atomic increment to prevent serialization errors.

        Args:
            success_count (int): Number of successful SMSs
            failed_count (int): Number of failed SMSs
        """
        self.ensure_one()

        if success_count == 0 and failed_count == 0:
            return

        # Use SQL UPDATE with atomic increment to avoid concurrency issues
        self.env.cr.execute("""
            UPDATE mutho_sms_service
            SET total_sms_sent = total_sms_sent + %s,
                successful_sms = successful_sms + %s,
                failed_sms = failed_sms + %s,
                write_date = %s,
                write_uid = %s
            WHERE id = %s
        """, (
            success_count + failed_count,  # total
            success_count,
            failed_count,
            fields.Datetime.now(),
            self.env.uid,
            self.id
        ))

        # Invalidate cache to force re-read of updated values
        self.invalidate_recordset(['total_sms_sent', 'successful_sms', 'failed_sms'])

        _logger.info(f"Updated statistics for service {self.id}: +{success_count} successful, +{failed_count} failed")

    @api.model
    def get_active_service(self):
        """Get active SMS service"""
        service = self.search([('is_active', '=', True)], limit=1)
        return service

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


class SMSLog(models.Model):
    _name = 'mutho.sms.log'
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

    # SMS Cost Information
    sms_encoding = fields.Selection([
        ('gsm7', 'English (GSM-7)'),
        ('unicode', 'Bangla/Unicode')
    ], string="SMS Encoding", help="Character encoding used for this SMS")
    sms_segments = fields.Integer(string="SMS Segments", default=1, help="Number of SMS segments")
    sms_cost = fields.Float(string="SMS Cost (৳)", help="Calculated cost for this SMS")
    chars_per_segment = fields.Integer(string="Chars per Segment", help="Character limit per segment")
    total_characters = fields.Integer(string="Total Characters", help="Total characters in message")

    # Related Information (can be extended by other modules)
    related_record_model = fields.Char(string="Related Model")
    related_record_id = fields.Integer(string="Related Record ID")

    create_date = fields.Datetime(string="Sent Date", readonly=True)
    create_uid = fields.Many2one('res.users', string="Sent By", readonly=True)
