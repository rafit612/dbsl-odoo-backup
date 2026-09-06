"""
aamarPay Payment Controller

Handles callbacks from aamarPay payment gateway.
"""

import logging
import pprint
from odoo import http, _
from odoo.http import request
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class AamarpayController(http.Controller):
    """Controller to handle aamarPay callbacks."""

    _success_url = '/payment/aamarpay/success'
    _fail_url = '/payment/aamarpay/fail'
    _cancel_url = '/payment/aamarpay/cancel'
    _ipn_url = '/payment/aamarpay/ipn'

    @http.route(_success_url, type='http', auth='public', methods=['GET', 'POST'], csrf=False, save_session=False)
    def aamarpay_success(self, **post):
        """Handle successful payment callback from aamarPay."""
        _logger.info("aamarPay: Entering success callback with data:")
        _logger.info(pprint.pformat(post))

        try:
            # Find the transaction
            tx = request.env['payment.transaction'].sudo()._get_tx_from_notification_data('aamarpay', post)
            # Process the notification
            tx._process_notification_data(post)
        except ValidationError as e:
            _logger.error(f"aamarPay: Validation error in success callback: {str(e)}")
            return request.redirect('/payment/status?error=' + str(e))
        except Exception as e:
            _logger.exception(f"aamarPay: Error processing success callback: {str(e)}")
            return request.redirect('/payment/status?error=processing_failed')

        return request.redirect('/payment/status')

    @http.route(_fail_url, type='http', auth='public', methods=['GET', 'POST'], csrf=False, save_session=False)
    def aamarpay_fail(self, **post):
        """Handle failed payment callback from aamarPay."""
        _logger.info("aamarPay: Entering fail callback with data:")
        _logger.info(pprint.pformat(post))

        try:
            # Find the transaction
            tx = request.env['payment.transaction'].sudo()._get_tx_from_notification_data('aamarpay', post)
            # Process the notification
            tx._process_notification_data(post)
        except ValidationError as e:
            _logger.error(f"aamarPay: Validation error in fail callback: {str(e)}")
        except Exception as e:
            _logger.exception(f"aamarPay: Error processing fail callback: {str(e)}")

        return request.redirect('/payment/status')

    @http.route(_cancel_url, type='http', auth='public', methods=['GET', 'POST'], csrf=False, save_session=False)
    def aamarpay_cancel(self, **post):
        """Handle cancelled payment callback from aamarPay."""
        _logger.info("aamarPay: Entering cancel callback with data:")
        _logger.info(pprint.pformat(post))

        try:
            # Find and cancel the transaction
            reference = post.get('mer_txnid') or post.get('tran_id')
            if reference:
                tx = request.env['payment.transaction'].sudo().search([
                    ('reference', '=', reference),
                    ('provider_code', '=', 'aamarpay')
                ], limit=1)

                if tx:
                    tx._set_canceled()
                    _logger.info(f"aamarPay: Transaction {reference} cancelled")
        except Exception as e:
            _logger.exception(f"aamarPay: Error processing cancel callback: {str(e)}")

        return request.redirect('/payment/status')

    @http.route(_ipn_url, type='http', auth='public', methods=['POST'], csrf=False, save_session=False)
    def aamarpay_ipn(self, **post):
        """Handle IPN (Instant Payment Notification) from aamarPay webhook."""
        _logger.info("aamarPay IPN: Received webhook notification")
        _logger.info(pprint.pformat(post))

        try:
            # Process IPN and create log
            request.env['aamarpay.ipn.log'].sudo().process_ipn_notification(post)
            return "OK"
        except Exception as e:
            _logger.exception(f"aamarPay IPN: Error processing webhook: {str(e)}")
            return "ERROR"
