"""
AWS SNS Signature Validator for bKash Webhooks

Validates AWS SNS message signatures to ensure webhooks are authentic.
Based on AWS SNS signature verification specification.
"""

import base64
import hashlib
import logging
import requests
from urllib.parse import urlparse
from cryptography import x509
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.exceptions import InvalidSignature

_logger = logging.getLogger(__name__)


class SNSMessageValidator:
    """
    Validates AWS SNS message signatures.

    Implements the AWS SNS signature verification algorithm:
    1. Download the certificate from SigningCertURL
    2. Verify the certificate is from AWS
    3. Extract the public key from the certificate
    4. Build the string-to-sign from message fields
    5. Verify the signature using the public key
    """

    # Allowed AWS SNS certificate domains
    ALLOWED_CERT_DOMAINS = [
        'sns.amazonaws.com',
        'sns.ap-southeast-1.amazonaws.com',
        'sns.us-west-2.amazonaws.com',
    ]

    # Fields used in signature for Notification messages
    NOTIFICATION_FIELDS = [
        'Message',
        'MessageId',
        'Subject',
        'Timestamp',
        'TopicArn',
        'Type',
    ]

    # Fields used in signature for SubscriptionConfirmation messages
    SUBSCRIPTION_FIELDS = [
        'Message',
        'MessageId',
        'SubscribeURL',
        'Timestamp',
        'Token',
        'TopicArn',
        'Type',
    ]

    def __init__(self):
        """Initialize the validator."""
        self._cert_cache = {}

    def validate(self, message_data):
        """
        Validate an AWS SNS message signature.

        Args:
            message_data (dict): Parsed SNS message data

        Returns:
            tuple: (is_valid, error_message)
        """
        try:
            # Check required fields
            if not self._has_required_fields(message_data):
                return False, "Missing required fields"

            # Validate certificate URL
            cert_url = message_data.get('SigningCertURL')
            if not self._is_valid_cert_url(cert_url):
                return False, f"Invalid certificate URL: {cert_url}"

            # Download and parse certificate
            cert = self._get_certificate(cert_url)
            if not cert:
                return False, "Failed to download or parse certificate"

            # Build string to sign
            string_to_sign = self._build_string_to_sign(message_data)

            # Decode signature
            try:
                signature = base64.b64decode(message_data.get('Signature', ''))
            except Exception as e:
                return False, f"Invalid signature encoding: {str(e)}"

            # Verify signature
            try:
                public_key = cert.public_key()
                public_key.verify(
                    signature,
                    string_to_sign.encode('utf-8'),
                    padding.PKCS1v15(),
                    hashes.SHA1()
                )
                return True, None

            except InvalidSignature:
                return False, "Signature verification failed"
            except Exception as e:
                return False, f"Signature verification error: {str(e)}"

        except Exception as e:
            _logger.exception("Error validating SNS message")
            return False, f"Validation error: {str(e)}"

    def _has_required_fields(self, message_data):
        """Check if message has required fields."""
        required = ['Type', 'MessageId', 'Timestamp', 'Signature', 'SigningCertURL']
        return all(field in message_data for field in required)

    def _is_valid_cert_url(self, url):
        """
        Validate that certificate URL is from AWS.

        Args:
            url (str): Certificate URL

        Returns:
            bool: True if URL is valid
        """
        if not url:
            return False

        try:
            parsed = urlparse(url)

            # Must use HTTPS
            if parsed.scheme != 'https':
                return False

            # Must be from allowed AWS domains
            if not any(parsed.netloc == domain or parsed.netloc.endswith('.' + domain)
                      for domain in self.ALLOWED_CERT_DOMAINS):
                return False

            # Path should end with .pem
            if not parsed.path.endswith('.pem'):
                return False

            return True

        except Exception:
            return False

    def _get_certificate(self, cert_url):
        """
        Download and parse X.509 certificate.

        Args:
            cert_url (str): Certificate URL

        Returns:
            x509.Certificate: Parsed certificate or None
        """
        # Check cache first
        if cert_url in self._cert_cache:
            return self._cert_cache[cert_url]

        try:
            # Download certificate
            response = requests.get(cert_url, timeout=10)
            response.raise_for_status()

            # Parse certificate
            cert = x509.load_pem_x509_certificate(
                response.content,
                default_backend()
            )

            # Cache it
            self._cert_cache[cert_url] = cert

            return cert

        except Exception as e:
            _logger.error(f"Failed to download certificate from {cert_url}: {str(e)}")
            return None

    def _build_string_to_sign(self, message_data):
        """
        Build the string-to-sign from message fields.

        Args:
            message_data (dict): SNS message data

        Returns:
            str: String to sign
        """
        message_type = message_data.get('Type')

        # Select fields based on message type
        if message_type == 'SubscriptionConfirmation':
            fields = self.SUBSCRIPTION_FIELDS
        else:
            fields = self.NOTIFICATION_FIELDS

        # Build string
        parts = []
        for field in fields:
            if field in message_data:
                value = message_data[field]
                if value is not None:  # Include even empty strings
                    parts.append(f"{field}\n{value}\n")

        return ''.join(parts)


def validate_sns_message(message_data):
    """
    Convenience function to validate an SNS message.

    Args:
        message_data (dict): Parsed SNS message data

    Returns:
        tuple: (is_valid, error_message)
    """
    validator = SNSMessageValidator()
    return validator.validate(message_data)
