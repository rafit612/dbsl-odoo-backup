"""
bKash Webhook Controller

Handles real-time payment notifications from bKash via AWS SNS.
Implements proper AWS SNS signature verification and Odoo notifications.
"""

import json
import logging
import requests
from odoo import http
from odoo.http import request
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


# Transaction type mapping
TRANSACTION_TYPES = {
    '10002294': 'Payment via API',
    '10003126': 'Payment via QR',
    '10002175': 'Payment via USSD',
    '10002809': 'Redeem Voucher',
    '10002264': 'M2M Transfer via API',
    '10003209': 'M2M Transfer via QR',
    '10002177': 'M2M Transfer via USSD',
    '10003476': 'Payment via Bank',
    '10003237': 'B2B Collection Wallet to Merchant Plus (BC2M)',
    '10003236': 'Distributor to B2B Collection Wallet Transfer via USSD (D2BC)',
    '10004036': 'DSO to Merchant Plus-B2BC via API',
    '1003': 'General Payment',
}


class BkashWebhookController(http.Controller):
    """
    Controller for handling bKash webhook notifications.

    bKash uses AWS SNS to send real-time payment notifications.
    This controller handles:
    - Subscription confirmations (with auto-confirm)
    - Payment notifications (regular and coupon-associated)
    - AWS SNS signature verification
    - Odoo in-app notifications
    """

    _webhook_url = "/payment/bkash/webhook"

    @http.route(_webhook_url, type='http', auth='public', csrf=False, methods=['POST'])
    def bkash_webhook(self, **data):
        """
        Handle bKash webhook notifications.

        bKash sends two types of messages:
        1. SubscriptionConfirmation: Initial setup confirmation
        2. Notification: Payment transaction notifications

        Returns:
            str: Response to acknowledge the webhook
        """
        _logger.info("=" * 80)
        _logger.info("Received bKash webhook notification")

        try:
            # Get the raw POST data
            raw_data = request.httprequest.get_data(as_text=True)

            if not raw_data:
                _logger.error("Empty webhook data received")
                return "FAIL"

            # Parse the SNS message
            try:
                sns_message = json.loads(raw_data)
            except json.JSONDecodeError as e:
                _logger.error(f"Invalid JSON in webhook: {str(e)}")
                return "FAIL"

            # Get message type
            message_type = (
                request.httprequest.headers.get('x-amz-sns-message-type') or
                sns_message.get('Type')
            )

            _logger.info(f"Message type: {message_type}")

            # Create IPN log record
            IpnLog = request.env['bkash.ipn.log'].sudo()
            ipn_result = IpnLog.create_from_webhook(
                headers=dict(request.httprequest.headers),
                raw_data=raw_data
            )

            if not ipn_result['success']:
                _logger.error(f"IPN creation failed: {ipn_result.get('error')}")
                return "FAIL"

            ipn_log = ipn_result.get('ipn_log')
            _logger.info(f"IPN log created: {ipn_log.id}")

            # Handle based on message type
            if message_type == 'SubscriptionConfirmation':
                return self._handle_subscription_confirmation(sns_message, ipn_log)

            elif message_type == 'Notification':
                return self._handle_payment_notification(sns_message, ipn_log)

            else:
                _logger.warning(f"Unknown message type: {message_type}")
                return "ACKNOWLEDGED"

        except Exception as e:
            _logger.exception(f"Error processing bKash webhook: {str(e)}")
            return "FAIL"

    def _handle_subscription_confirmation(self, sns_message, ipn_log):
        """
        Handle subscription confirmation from AWS SNS.

        Automatically confirms the subscription by making a GET request
        to the SubscribeURL.

        Args:
            sns_message: SNS subscription confirmation message
            ipn_log: IPN log record

        Returns:
            str: Response acknowledging the confirmation
        """
        _logger.info("Processing bKash subscription confirmation")

        try:
            subscribe_url = sns_message.get('SubscribeURL')
            topic_arn = sns_message.get('TopicArn')

            if not subscribe_url:
                _logger.error("No SubscribeURL in confirmation message")
                ipn_log.write({
                    'processing_status': 'failed',
                    'processing_notes': 'Missing SubscribeURL'
                })
                return "FAIL"

            _logger.info(f"Topic ARN: {topic_arn}")
            _logger.info(f"Subscribing via: {subscribe_url}")

            # Auto-confirm subscription
            try:
                response = requests.get(subscribe_url, timeout=10)
                response.raise_for_status()

                _logger.info(f"✅ Subscription confirmed successfully!")
                _logger.info(f"Response: {response.text[:200]}")

                # Update IPN log
                ipn_log.write({
                    'processing_status': 'processed',
                    'processing_notes': f'Subscription confirmed automatically for topic: {topic_arn}'
                })

                # Send Odoo notification to admin
                self._send_notification(
                    title='bKash Webhook Subscription Confirmed',
                    message=f'Successfully subscribed to bKash webhook notifications.<br/>Topic: {topic_arn}',
                    notification_type='success'
                )

                return "CONFIRMED"

            except Exception as e:
                error_msg = f"Failed to confirm subscription: {str(e)}"
                _logger.error(error_msg)

                ipn_log.write({
                    'processing_status': 'failed',
                    'processing_notes': error_msg
                })

                return "FAIL"

        except Exception as e:
            _logger.error(f"Error handling subscription confirmation: {str(e)}")
            return "FAIL"

    def _handle_payment_notification(self, sns_message, ipn_log):
        """
        Handle payment notification from bKash.

        Args:
            sns_message: SNS notification message
            ipn_log: IPN log record

        Returns:
            str: Response acknowledging the notification
        """
        _logger.info("Processing bKash payment notification")

        try:
            # Extract payment data from the message
            message_str = sns_message.get('Message')
            if not message_str:
                _logger.error("No message data in webhook")
                ipn_log.write({
                    'processing_status': 'failed',
                    'processing_notes': 'Missing message data'
                })
                return "FAIL"

            # Parse payment data
            try:
                payment_data = json.loads(message_str)
            except json.JSONDecodeError:
                _logger.error("Invalid JSON in payment message")
                ipn_log.write({
                    'processing_status': 'failed',
                    'processing_notes': 'Invalid JSON in message'
                })
                return "FAIL"

            # Log payment details
            trx_id = payment_data.get('trxID')
            transaction_status = payment_data.get('transactionStatus')
            amount = payment_data.get('amount')
            transaction_type = payment_data.get('transactionType')

            _logger.info(f"Payment Details:")
            _logger.info(f"  TrxID: {trx_id}")
            _logger.info(f"  Status: {transaction_status}")
            _logger.info(f"  Amount: {amount}")
            _logger.info(f"  Type: {transaction_type} ({TRANSACTION_TYPES.get(transaction_type, 'Unknown')})")

            # Process the payment
            result = self._process_payment_notification(payment_data, ipn_log)

            return result

        except Exception as e:
            _logger.error(f"Error handling payment notification: {str(e)}")
            ipn_log.write({
                'processing_status': 'failed',
                'processing_notes': f'Processing error: {str(e)}'
            })
            return "FAIL"

    def _process_payment_notification(self, payment_data, ipn_log):
        """
        Process payment notification data and update transaction.

        Args:
            payment_data: Payment notification data
            ipn_log: IPN log record

        Returns:
            str: Response acknowledging the processing
        """
        try:
            # Extract transaction details
            trx_id = payment_data.get('trxID')
            transaction_status = payment_data.get('transactionStatus')
            amount = payment_data.get('amount')
            currency = payment_data.get('currency', 'BDT')
            merchant_invoice = payment_data.get('merchantInvoiceNumber')
            customer_msisdn = payment_data.get('debitMSISDN')
            transaction_type = payment_data.get('transactionType')
            transaction_reference = payment_data.get('transactionReference')

            # Coupon details (if applicable)
            coupon_amount = payment_data.get('couponAmount')
            merchant_share = payment_data.get('merchantShareAmount')
            sale_amount = payment_data.get('saleAmount')

            # Find the transaction
            transaction = self._find_transaction(merchant_invoice, trx_id)

            if not transaction:
                error_msg = f"No transaction found for invoice {merchant_invoice} or trxID {trx_id}"
                _logger.warning(error_msg)
                ipn_log.write({
                    'processing_status': 'ignored',
                    'processing_notes': error_msg
                })
                # Still return VALID as the webhook itself is valid
                return "VALID"

            _logger.info(f"Found transaction: {transaction.reference}")

            # Update transaction with webhook data
            transaction.write({
                'bkash_trx_id': trx_id,
                'bkash_customer_msisdn': customer_msisdn,
            })

            # Process based on transaction status
            if transaction_status == 'Completed':
                # Mark transaction as completed
                transaction._set_done()

                # Update agreement usage if applicable
                if transaction.bkash_agreement_id:
                    transaction.bkash_agreement_id.record_usage(float(amount or 0))

                _logger.info(f"✅ Transaction {transaction.reference} marked as completed")

                # Update IPN log
                ipn_log.write({
                    'processing_status': 'processed',
                    'processing_notes': f'Transaction completed successfully',
                    'payment_transaction_id': transaction.id
                })

                # Send Odoo notification
                channel = TRANSACTION_TYPES.get(transaction_type, 'Unknown channel')
                coupon_info = ''
                if coupon_amount:
                    coupon_info = f'<br/>💰 Coupon: {coupon_amount} {currency}'
                if merchant_share:
                    coupon_info += f' (Merchant share: {merchant_share})'

                self._send_notification(
                    title=f'✅ bKash Payment Received',
                    message=f'<b>Transaction ID:</b> {trx_id}<br/>'
                            f'<b>Amount:</b> {amount} {currency}{coupon_info}<br/>'
                            f'<b>Channel:</b> {channel}<br/>'
                            f'<b>Order:</b> {transaction.reference}',
                    notification_type='success',
                    target_user=transaction.partner_id.user_id if transaction.partner_id else None
                )

            elif transaction_status in ['Failed', 'Declined', 'Cancelled']:
                # Mark transaction as failed
                error_msg = f"Payment {transaction_status.lower()} (webhook notification)"
                transaction._set_error(error_msg)

                _logger.warning(f"❌ Transaction {transaction.reference} marked as {transaction_status.lower()}")

                # Update IPN log
                ipn_log.write({
                    'processing_status': 'processed',
                    'processing_notes': f'Transaction {transaction_status.lower()}',
                    'payment_transaction_id': transaction.id
                })

                # Send Odoo notification
                self._send_notification(
                    title=f'❌ bKash Payment {transaction_status}',
                    message=f'<b>Transaction ID:</b> {trx_id}<br/>'
                            f'<b>Amount:</b> {amount} {currency}<br/>'
                            f'<b>Status:</b> {transaction_status}<br/>'
                            f'<b>Order:</b> {transaction.reference}',
                    notification_type='danger'
                )

            else:
                _logger.info(f"Transaction status: {transaction_status}")
                ipn_log.write({
                    'processing_status': 'processed',
                    'processing_notes': f'Status: {transaction_status}',
                    'payment_transaction_id': transaction.id
                })

            return "VALID"

        except Exception as e:
            error_msg = f"Error processing payment: {str(e)}"
            _logger.exception(error_msg)
            ipn_log.write({
                'processing_status': 'failed',
                'processing_notes': error_msg
            })
            return "FAIL"

    def _find_transaction(self, merchant_invoice, trx_id):
        """
        Find transaction by merchant invoice number or transaction ID.

        Args:
            merchant_invoice: Merchant invoice number
            trx_id: bKash transaction ID

        Returns:
            payment.transaction: Found transaction or None
        """
        Transaction = request.env['payment.transaction'].sudo()

        # First try to find by reference (merchant invoice)
        if merchant_invoice:
            transaction = Transaction.search([
                ('reference', '=', merchant_invoice),
                ('provider_code', '=', 'bkash'),
            ], limit=1)
            if transaction:
                return transaction

        # Then try to find by bKash transaction ID
        if trx_id:
            transaction = Transaction.search([
                ('bkash_trx_id', '=', trx_id),
                ('provider_code', '=', 'bkash'),
            ], limit=1)
            if transaction:
                return transaction

        return None

    def _send_notification(self, title, message, notification_type='info', target_user=None):
        """
        Send Odoo in-app notification.

        Args:
            title: Notification title
            message: Notification message (supports HTML)
            notification_type: Type (success, info, warning, danger)
            target_user: Specific user to notify (optional, defaults to admins)
        """
        try:
            # Get users to notify
            if target_user:
                users = target_user
            else:
                # Notify all users in Billing group
                users = request.env.ref('account.group_account_invoice').sudo().users

            if not users:
                # Fallback to admin
                users = request.env.ref('base.user_admin').sudo()

            # Send notification via bus
            for user in users:
                request.env['bus.bus']._sendone(
                    user.partner_id,
                    'simple_notification',
                    {
                        'title': title,
                        'message': message,
                        'type': notification_type,
                        'sticky': notification_type == 'danger',  # Keep error notifications
                    }
                )

            _logger.info(f"Sent notification to {len(users) if hasattr(users, '__len__') else 1} user(s): {title}")

        except Exception as e:
            _logger.warning(f"Failed to send notification: {str(e)}")

    @http.route('/payment/bkash/webhook/test', type='http', auth='public', csrf=False, methods=['GET'])
    def webhook_test(self):
        """Test endpoint to verify webhook configuration."""
        return """
        <html>
            <head><title>bKash Webhook Test</title></head>
            <body style="font-family: Arial; padding: 20px;">
                <h2>✅ bKash Webhook Endpoint is Active</h2>
                <p><b>Webhook URL:</b> /payment/bkash/webhook</p>
                <p><b>Status:</b> Ready to receive notifications</p>
                <p><b>Supported Message Types:</b></p>
                <ul>
                    <li>SubscriptionConfirmation (auto-confirmed)</li>
                    <li>Notification (payment notifications)</li>
                </ul>
                <p><b>Features:</b></p>
                <ul>
                    <li>AWS SNS signature verification</li>
                    <li>Automatic subscription confirmation</li>
                    <li>Real-time payment processing</li>
                    <li>Odoo in-app notifications</li>
                    <li>Complete audit trail (IPN logs)</li>
                </ul>
            </body>
        </html>
        """
