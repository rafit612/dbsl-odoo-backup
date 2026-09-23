"""
bKash Disbursement API Client (Placeholder)

This will be implemented in future versions for B2C and B2B payouts.
"""

import logging

_logger = logging.getLogger(__name__)


class BkashDisbursementAPI:
    """Placeholder for bKash disbursement API client."""

    def __init__(self, is_sandbox: bool = True, username: str = '', password: str = '',
                 app_key: str = '', app_secret: str = ''):
        """Initialize placeholder."""
        _logger.info("bKash Disbursement API - Future implementation")
        pass

    def b2c_payout(self, amount: float, receiver_msisdn: str, invoice_number: str):
        """Placeholder for B2C payout."""
        raise NotImplementedError("B2C payout will be implemented in future versions")

    def b2b_payout(self, amount: float, receiver_msisdn: str, invoice_number: str):
        """Placeholder for B2B payout."""
        raise NotImplementedError("B2B payout will be implemented in future versions")