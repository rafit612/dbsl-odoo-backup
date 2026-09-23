"""
bKash Payment Controller

Handles payment callbacks and user interactions.
"""

import logging
from odoo import http
from odoo.http import request
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class BkashController(http.Controller):
    """Main controller for bKash payment callbacks."""

    _success_url = "/payment/bkash/success"
    _fail_url = "/payment/bkash/fail"
    _cancel_url = "/payment/bkash/cancel"

    @http.route(_success_url, type="http", auth="public", csrf=False)
    def bkash_success(self, **data):
        """Handle successful payment callback."""
        _logger.info("bKash Success Callback: %s", data)
        try:
            tx = request.env["payment.transaction"].sudo()._get_tx_from_notification_data('bkash', data)
            tx._process_notification_data(data)
            return request.redirect("/payment/status")
        except ValidationError as e:
            _logger.error("Validation error in bKash success: %s", e)
            return request.redirect("/payment/status?error=1")
        except Exception as e:
            _logger.exception("Error in bKash success: %s", e)
            return request.redirect("/payment/status?error=1")

    @http.route(_fail_url, type="http", auth="public", csrf=False)
    def bkash_fail(self, **data):
        """Handle failed payment callback."""
        _logger.info("bKash Fail Callback: %s", data)
        try:
            tx = request.env["payment.transaction"].sudo()._get_tx_from_notification_data("bkash", data)
            tx._set_error("Payment failed on bKash.")
            return request.redirect("/payment/status?status=failed")
        except Exception as e:
            _logger.exception("Error in bKash failure: %s", e)
            return request.redirect("/payment/status?error=1")

    @http.route(_cancel_url, type="http", auth="public", csrf=False)
    def bkash_cancel(self, **data):
        """Handle payment cancellation callback."""
        _logger.info("bKash Cancel Callback: %s", data)
        try:
            tx = request.env["payment.transaction"].sudo()._get_tx_from_notification_data("bkash", data)
            tx._set_canceled()
            return request.redirect("/payment/status?status=cancelled")
        except Exception as e:
            _logger.exception("Error in bKash cancellation: %s", e)
            return request.redirect("/payment/status?error=1")