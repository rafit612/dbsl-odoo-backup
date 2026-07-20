"""
shurjoPay Payment Controller

Handles callbacks from shurjoPay payment gateway and IPN webhooks.
"""

import logging
import pprint
from odoo import http, _
from odoo.http import request
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class ShurjopayController(http.Controller):
    """Controller to handle shurjoPay callbacks and IPN."""

    _success_url = '/payment/shurjopay/success'
    _fail_url = '/payment/shurjopay/fail'
    _cancel_url = '/payment/shurjopay/cancel'
    _ipn_url = '/payment/shurjopay/ipn'

    @http.route(_success_url, type='http', auth='public', methods=['GET', 'POST'], csrf=False, save_session=False)
    def shurjopay_success(self, **post):
        """Handle successful payment callback from shurjoPay."""
        _logger.info("shurjoPay: Entering success callback with data:")
        _logger.info(pprint.pformat(post))

        try:
            # shurjoPay sends back their sp_order_id as 'order_id'
            sp_order_id = post.get('order_id') or post.get('sp_order_id')
            if not sp_order_id:
                _logger.error("shurjoPay: No order_id in success callback")
                return request.redirect('/payment/status?error=invalid_reference')

            # Find transaction by shurjoPay's order ID
            tx = request.env['payment.transaction'].sudo().search([
                ('shurjopay_sp_order_id', '=', sp_order_id),
                ('provider_code', '=', 'shurjopay')
            ], limit=1)

            if not tx:
                _logger.error(f"shurjoPay: No transaction found for sp_order_id: {sp_order_id}")
                return request.redirect('/payment/status?error=transaction_not_found')

            _logger.info(f"shurjoPay: Found transaction {tx.reference} for sp_order_id {sp_order_id}")

            # Verify the transaction with shurjoPay API
            if tx._verify_shurjopay_transaction(sp_order_id):
                _logger.info(f"shurjoPay: Transaction {tx.reference} verified and processed (final state: {tx.state})")
            else:
                _logger.warning(f"shurjoPay: Transaction {tx.reference} verification failed")

        except ValidationError as e:
            _logger.error(f"shurjoPay: Validation error in success callback: {str(e)}")
            return request.redirect('/payment/status?error=' + str(e))
        except Exception as e:
            _logger.exception(f"shurjoPay: Error processing success callback: {str(e)}")
            return request.redirect('/payment/status?error=processing_failed')

        return request.redirect('/payment/status')

    @http.route(_fail_url, type='http', auth='public', methods=['GET', 'POST'], csrf=False, save_session=False)
    def shurjopay_fail(self, **post):
        """Handle failed payment callback from shurjoPay."""
        _logger.info("shurjoPay: Entering fail callback with data:")
        _logger.info(pprint.pformat(post))

        try:
            sp_order_id = post.get('order_id') or post.get('sp_order_id')
            if sp_order_id:
                tx = request.env['payment.transaction'].sudo().search([
                    ('shurjopay_sp_order_id', '=', sp_order_id),
                    ('provider_code', '=', 'shurjopay')
                ], limit=1)

                if tx:
                    # Re-verify with the API rather than trusting the redirect alone; this
                    # also covers the case where the bank actually succeeded after a retry.
                    verified = False
                    try:
                        verified = tx._verify_shurjopay_transaction(sp_order_id)
                    except ValidationError as verify_err:
                        _logger.warning(f"shurjoPay: Verification during fail callback failed: {verify_err}")

                    if not verified:
                        tx.shurjopay_error_message = 'Payment failed or was declined by the bank'
                        # Use the proper state-machine transition (not a raw field write) so
                        # the chatter log and any linked sale order/invoice are updated too.
                        tx._set_error(_('Payment failed or was declined by the bank'))
                    _logger.info(f"shurjoPay: Transaction {tx.reference} processed in fail callback (state: {tx.state})")
        except Exception as e:
            _logger.exception(f"shurjoPay: Error processing fail callback: {str(e)}")

        return request.redirect('/payment/status')

    @http.route(_cancel_url, type='http', auth='public', methods=['GET', 'POST'], csrf=False, save_session=False)
    def shurjopay_cancel(self, **post):
        """Handle cancelled payment callback from shurjoPay."""
        _logger.info("shurjoPay: Entering cancel callback with data:")
        _logger.info(pprint.pformat(post))

        try:
            sp_order_id = post.get('order_id') or post.get('sp_order_id')
            if sp_order_id:
                tx = request.env['payment.transaction'].sudo().search([
                    ('shurjopay_sp_order_id', '=', sp_order_id),
                    ('provider_code', '=', 'shurjopay')
                ], limit=1)

                if tx:
                    tx._set_canceled()
                    _logger.info(f"shurjoPay: Transaction {tx.reference} cancelled")
        except Exception as e:
            _logger.exception(f"shurjoPay: Error processing cancel callback: {str(e)}")

        return request.redirect('/payment/status')

    @http.route(_ipn_url, type='http', auth='public', methods=['POST'], csrf=False, save_session=False)
    def shurjopay_ipn(self, **post):
        """Handle IPN (Instant Payment Notification) from shurjoPay webhook."""
        _logger.info("shurjoPay IPN: Received webhook notification")
        _logger.info(pprint.pformat(post))

        try:
            # Process IPN and create log
            request.env['shurjopay.ipn.log'].sudo().process_ipn_notification(post)
            return "OK"
        except Exception as e:
            _logger.exception(f"shurjoPay IPN: Error processing webhook: {str(e)}")
            return "ERROR"