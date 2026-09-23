"""
bKash API Constants and Configuration
"""

# API Base URLs
BKASH_SANDBOX_BASE_URL = "https://tokenized.sandbox.bka.sh"
BKASH_PRODUCTION_BASE_URL = "https://tokenized.pay.bka.sh"

# Alternative base URLs for some endpoints
BKASH_CHECKOUT_SANDBOX_URL = "https://checkout.sandbox.bka.sh"
BKASH_CHECKOUT_PRODUCTION_URL = "https://checkout.pay.bka.sh"

# API Endpoints
ENDPOINTS = {
    # Authentication
    'grant_token': '/v1.2.0-beta/tokenized/checkout/token/grant',
    'refresh_token': '/v1.2.0-beta/tokenized/checkout/token/refresh',

    # Payments
    'create_payment': '/v1.2.0-beta/tokenized/checkout/create',
    'execute_payment': '/v1.2.0-beta/tokenized/checkout/execute',
    'query_payment': '/v1.2.0-beta/tokenized/checkout/payment/status',

    # Agreements
    'create_agreement': '/v1.2.0-beta/tokenized/checkout/create',
    'execute_agreement': '/v1.2.0-beta/tokenized/checkout/execute',
    'query_agreement': '/v1.2.0-beta/tokenized/checkout/agreement/status',
    'cancel_agreement': '/v1.2.0-beta/tokenized/checkout/agreement/cancel',

    # Transaction Management
    'search_transaction': '/v1.2.0-beta/tokenized/checkout/general/searchTransaction',

    # Refunds
    'refund_transaction': '/v2/tokenized-checkout/refund/payment/transaction',
    'refund_status': '/v2/tokenized-checkout/refund/payment/status',

    # Disbursement - Organization
    'organization_balance': '/checkout/payment/organizationBalance',
    'intra_account_transfer': '/checkout/payment/intraAccountTransfer',
    'b2c_payout': '/checkout/payment/b2cPayment',

    # Disbursement - B2B
    'initiate_payout': '/v1.2.0-beta/tokenized/payout/initiate',
    'b2b_payout': '/v1.2.0-beta/tokenized/payout/b2b',
    'query_payout': '/v1.2.0-beta/tokenized/payout/status',
}

# Payment Modes
PAYMENT_MODES = {
    'agreement': '0000',      # Agreement creation
    'tokenized': '0001',      # Tokenized payment with agreement
    'checkout': '0011',       # URL-based checkout
}

# Transaction Status
TRANSACTION_STATUS = {
    'initiated': 'Initiated',
    'completed': 'Completed',
    'cancelled': 'Cancelled',
    'failed': 'Failed',
}

# Agreement Status
AGREEMENT_STATUS = {
    'initiated': 'Initiated',
    'completed': 'Completed',
    'cancelled': 'Cancelled',
}

# Refund Status
REFUND_STATUS = {
    'completed': 'Completed',
    'failed': 'Failed',
    'processing': 'Processing',
}

# Currency
SUPPORTED_CURRENCY = 'BDT'

# Token Configuration
TOKEN_LIFETIME = 3600  # 1 hour in seconds
TOKEN_REFRESH_THRESHOLD = 300  # Refresh 5 minutes before expiry

# API Configuration
DEFAULT_TIMEOUT = 30  # seconds
MAX_REFUNDS_PER_TRANSACTION = 10

# Transaction Types (from webhook)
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
}

# Error Codes
ERROR_CODES = {
    # Token errors
    '2079': 'Invalid app Token',

    # Refund specific errors
    '2082': 'The merchant is not permitted to initiate this transaction',
    '2081': 'The identity of the debit or credit party is in a state which prohibits the execution of this transaction',
    '2080': 'The identity is not permitted to initiate this transaction',
    '2078': 'Invalid Reason',
    '2077': 'Invalid TrxID',
    '2076': 'Reason Character Limit Exceeded',
    '2075': 'SKU Character Limit Exceeded',
    '2074': 'The transaction cannot be reversed',
    '2073': 'Invalid SKU',
    '2072': 'Refund amount not valid',
    '2071': 'Refund after specified days not allowed',
    '2127': 'Transaction not yet completed',
    '2023': 'Insufficient Balance',
}

# Request Headers
DEFAULT_HEADERS = {
    'Content-Type': 'application/json',
    'Accept': 'application/json',
}

# Validation Rules
MAX_REFERENCE_LENGTH = 255
MAX_INVOICE_LENGTH = 255
MAX_REASON_LENGTH = 255
MAX_SKU_LENGTH = 255

# Forbidden Characters
FORBIDDEN_CHARS = ['<', '>', '&']