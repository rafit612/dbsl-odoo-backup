# -*- coding: utf-8 -*-
# models/sms_api_override.py - Override Odoo's default SMS API with MuthoSMS using Monkey Patching

from odoo import models, api
from odoo.exceptions import UserError
from odoo.addons.sms.tools.sms_api import SmsApi
import logging

_logger = logging.getLogger(__name__)


# ========================================
# Monkey Patch: Override SmsApi class
# ========================================

# Store original method for potential fallback
_original_send_sms_batch = SmsApi._send_sms_batch


def _mutho_send_sms_batch(self, messages, delivery_reports_url=False):
    """
    Monkey-patched version of _send_sms_batch to use MuthoSMS instead of Odoo IAP.

    This method completely replaces the default IAP SMS sending with MuthoSMS.

    Args:
        messages (list): List of message dictionaries formatted as:
            [
                {
                    'content' : str,
                    'numbers' : [
                        { 'uuid' : str, 'number' : str },
                        { 'uuid' : str, 'number' : str },
                        ...
                    ]
                }, ...
            ]
        delivery_reports_url (str): URL for delivery reports (ignored for MuthoSMS)

    Returns:
        list: Response formatted as IAP expects:
            [
                {
                    'uuid': UUID of the request,
                    'state': 'success' or 'error state',
                    'credit': Optional credits spent
                }, ...
            ]
    """
    _logger.info(f"MuthoSMS Monkey Patch: Processing {len(messages)} message groups")

    # Get MuthoSMS service from the environment
    try:
        env = self.env
        sms_service = env['mutho.sms.service'].sudo().get_active_service()

        if not sms_service:
            _logger.error("No active MuthoSMS service found")
            # Return error state for all messages
            results = []
            for msg_group in messages:
                for number_info in msg_group.get('numbers', []):
                    results.append({
                        'uuid': number_info.get('uuid'),
                        'state': 'server_error',
                        'credit': 0
                    })
            return results

    except Exception as e:
        _logger.error(f"Error accessing MuthoSMS service: {str(e)}")
        # Return server error for all
        results = []
        for msg_group in messages:
            for number_info in msg_group.get('numbers', []):
                results.append({
                    'uuid': number_info.get('uuid'),
                    'state': 'server_error',
                    'credit': 0
                })
        return results

    # Process all messages
    results = []
    total_sms = 0
    success_count = 0
    failed_count = 0

    for msg_group in messages:
        content = msg_group.get('content', '')
        numbers = msg_group.get('numbers', [])

        for number_info in numbers:
            uuid = number_info.get('uuid')
            number = number_info.get('number')
            total_sms += 1

            if not number:
                _logger.warning(f"Skipping SMS with UUID {uuid}: missing number")
                results.append({
                    'uuid': uuid,
                    'state': 'wrong_number_format',
                    'credit': 0
                })
                failed_count += 1
                continue

            try:
                # Send via MuthoSMS
                result = sms_service.send_sms(number, content)

                if result.get('success'):
                    # Get cost/segment info
                    cost_info = result.get('cost_info', {})
                    segments = cost_info.get('segments', 1)

                    results.append({
                        'uuid': uuid,
                        'state': 'success',  # IAP expects 'success'
                        'credit': segments
                    })
                    success_count += 1
                    _logger.info(f"MuthoSMS: SMS sent to {number} (UUID: {uuid})")
                else:
                    # Failed - determine appropriate error state
                    error_msg = result.get('error', '')
                    state = 'server_error'  # Default error state

                    # Map MuthoSMS errors to IAP error states
                    if '403' in error_msg or 'Forbidden' in error_msg:
                        state = 'server_error'
                    elif 'Invalid mobile number' in error_msg:
                        state = 'wrong_number_format'
                    elif 'balance' in error_msg.lower():
                        state = 'insufficient_credit'

                    results.append({
                        'uuid': uuid,
                        'state': state,
                        'credit': 0
                    })
                    failed_count += 1
                    _logger.warning(f"MuthoSMS: Failed to send to {number} (UUID: {uuid}): {error_msg}")

            except Exception as e:
                _logger.error(f"MuthoSMS: Exception sending to {number} (UUID: {uuid}): {str(e)}")
                results.append({
                    'uuid': uuid,
                    'state': 'server_error',
                    'credit': 0
                })
                failed_count += 1

    _logger.info(
        f"MuthoSMS Monkey Patch Complete: {success_count}/{total_sms} sent successfully, "
        f"{failed_count} failed"
    )

    # Update statistics in batch to avoid concurrent update issues
    try:
        if success_count > 0 or failed_count > 0:
            sms_service.update_sms_statistics(
                success_count=success_count,
                failed_count=failed_count
            )
            _logger.info(f"Statistics updated: +{success_count} successful, +{failed_count} failed")
    except Exception as e:
        _logger.error(f"Failed to update statistics: {str(e)}")

    return results


def _mutho_get_sms_api_error_messages(self):
    """
    Monkey-patched error messages for MuthoSMS.

    Returns dict mapping error states to user-friendly messages.
    """
    return {
        'server_error': 'MuthoSMS server error. Please check your API configuration.',
        'sms_number_missing': 'Phone number is missing.',
        'wrong_number_format': 'Invalid phone number format.',
        'insufficient_credit': 'Insufficient balance in your MuthoSMS account.',
        'unregistered': 'MuthoSMS account not configured. Please check your API token.',
    }


# Apply the monkey patch
SmsApi._send_sms_batch = _mutho_send_sms_batch
SmsApi._get_sms_api_error_messages = _mutho_get_sms_api_error_messages

_logger.info("MuthoSMS Monkey Patch Applied: SmsApi._send_sms_batch has been overridden")


# ========================================
# Odoo Model Overrides (for integration)
# ========================================

class SmsSms(models.Model):
    """
    Override sms.sms model to integrate with MuthoSMS logging and tracking.
    """
    _inherit = 'sms.sms'

    def _send(self, unlink_failed=False, unlink_sent=True, raise_exception=False):
        """
        Override the _send method to add MuthoSMS-specific logging.

        The actual sending happens through the monkey-patched SmsApi._send_sms_batch,
        so we just call super and let it work its magic.
        """
        _logger.info(f"MuthoSMS: Preparing to send {len(self)} SMS record(s)")

        # Call parent which will eventually use our monkey-patched _send_sms_batch
        result = super()._send(
            unlink_failed=unlink_failed,
            unlink_sent=unlink_sent,
            raise_exception=raise_exception
        )

        # Additional logging for successfully sent SMS via MuthoSMS
        for sms in self.filtered(lambda s: s.state in ['sent', 'pending', 'process']):
            if sms.mail_message_id and sms.mail_message_id.model and sms.mail_message_id.res_id:
                try:
                    record = self.env[sms.mail_message_id.model].browse(sms.mail_message_id.res_id)
                    if record.exists() and hasattr(record, 'message_post'):
                        record.message_post(
                            body=f"SMS sent via MuthoSMS to {sms.number}<br/>Message: {sms.body}",
                            message_type='notification',
                            subtype_xmlid='mail.mt_note'
                        )
                except Exception as e:
                    _logger.warning(f"Could not post to chatter for sms {sms.id}: {str(e)}")

        return result
