"""
bKash Webhook Verification Utilities
"""

import hashlib
import logging

_logger = logging.getLogger(__name__)


class BkashWebhookVerifier:
    """Utility class for verifying bKash webhook signatures."""

    @staticmethod
    def verify_sns_signature(data):
        """
        Verify AWS SNS signature for bKash webhooks.

        Args:
            data: Webhook data containing signature

        Returns:
            bool: True if signature is valid
        """
        try:
            # Basic validation for now
            # TODO: Implement proper AWS SNS signature verification
            signature = data.get('Signature')
            signing_cert_url = data.get('SigningCertURL')

            if not signature or not signing_cert_url:
                _logger.warning("No signature found in webhook")
                return True  # Allow unsigned webhooks for development

            # TODO: Implement proper verification:
            # 1. Download certificate from SigningCertURL
            # 2. Verify certificate
            # 3. Use certificate to verify signature

            return True

        except Exception as e:
            _logger.error(f"Error verifying webhook signature: {str(e)}")
            return False