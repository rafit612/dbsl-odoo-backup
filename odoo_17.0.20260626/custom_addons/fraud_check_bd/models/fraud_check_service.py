"""
Thin API clients for the two supported fraud-check providers.

Both providers return slightly different JSON shapes; every public method here
returns a normalized dict so the rest of the module never has to care which
provider produced it:

    {'success': True, 'total_parcels': int, 'total_delivered': int, 'total_cancelled': int,
     'success_ratio': float, 'lines': [{'courier_name', 'total_parcel', 'success_parcel',
     'cancelled_parcel', 'success_ratio'}], 'fraud_reports': [...], 'raw': dict}

or, on failure:

    {'success': False, 'error_type': 'auth'|'quota'|'request'|'connection'|'api'|'unknown'|'config',
     'error_message': str}
"""

import logging

import requests

from odoo import api, models, _

_logger = logging.getLogger(__name__)

FRAUDCHECKER_URL = 'https://fraudchecker.link/api/v1/qc/'
BDCOURIER_CHECK_URL = 'https://api.bdcourier.com/courier-check'
BDCOURIER_CONNECTION_URL = 'https://api.bdcourier.com/check-connection'
REQUEST_TIMEOUT = 20


class FraudCheckService(models.AbstractModel):
    _name = 'fraud.check.service'
    _description = "Fraud Check API Client"

    @api.model
    def _error(self, error_type, message):
        return {'success': False, 'error_type': error_type, 'error_message': message}

    @api.model
    def check_phone(self, provider, api_key, phone):
        """Dispatch a fraud check to the configured provider."""
        if not provider or not api_key:
            return self._error('config', _("Fraud check is not configured: missing provider or API key."))
        if provider == 'fraudchecker':
            return self._check_fraudchecker(api_key, phone)
        elif provider == 'bdcourier':
            return self._check_bdcourier(api_key, phone)
        return self._error('config', _("Unknown fraud check provider: %s") % provider)

    @api.model
    def test_connection(self, provider, api_key):
        """Validate credentials without necessarily consuming a real lookup credit."""
        if not provider or not api_key:
            return self._error('config', _("Missing provider or API key."))
        if provider == 'bdcourier':
            return self._test_bdcourier_connection(api_key)
        elif provider == 'fraudchecker':
            return self._test_fraudchecker_connection(api_key)
        return self._error('config', _("Unknown fraud check provider: %s") % provider)

    # ------------------------------------------------------------------
    # FraudChecker.link
    # ------------------------------------------------------------------

    @api.model
    def _check_fraudchecker(self, api_key, phone):
        try:
            resp = requests.post(
                FRAUDCHECKER_URL,
                headers={'Authorization': f'Bearer {api_key}'},
                data={'phone': phone},
                timeout=REQUEST_TIMEOUT,
            )
        except requests.exceptions.RequestException as e:
            _logger.warning("FraudChecker.link request failed: %s", e)
            return self._error('connection', _("Could not connect to FraudChecker.link: %s") % e)

        if resp.status_code == 401:
            return self._error('auth', _("FraudChecker.link: Authorization header missing."))
        if resp.status_code == 403:
            return self._classify_fraudchecker_403(resp)
        if resp.status_code == 400:
            return self._error('request', _("FraudChecker.link: phone number is required or invalid."))
        if resp.status_code in (402, 429):
            return self._error('quota', _(
                "FraudChecker.link: your plan's call limit has been exceeded. "
                "Please upgrade your plan or wait for it to reset."
            ))
        if not resp.ok:
            return self._error('unknown', _(
                "FraudChecker.link returned an unexpected error (HTTP %s)."
            ) % resp.status_code)

        try:
            data = resp.json()
        except ValueError:
            return self._error('unknown', _("FraudChecker.link returned an invalid (non-JSON) response."))

        lines = []
        for name, info in (data.get('apis') or {}).items():
            if not isinstance(info, dict):
                continue
            total = info.get('total_parcels') or 0
            delivered = info.get('total_delivered_parcels') or 0
            cancelled = info.get('total_cancelled_parcels') or 0
            ratio = (delivered / total * 100.0) if total else 0.0
            lines.append({
                'courier_name': name,
                'total_parcel': total,
                'success_parcel': delivered,
                'cancelled_parcel': cancelled,
                'success_ratio': ratio,
            })

        total_parcels = data.get('total_parcels') or 0
        total_delivered = data.get('total_delivered') or 0
        total_cancel = data.get('total_cancel') or 0
        success_ratio = (total_delivered / total_parcels * 100.0) if total_parcels else 0.0

        return {
            'success': True,
            'total_parcels': total_parcels,
            'total_delivered': total_delivered,
            'total_cancelled': total_cancel,
            'success_ratio': success_ratio,
            'lines': lines,
            'fraud_reports': [],
            'risk_verdict': {},
            'raw': data,
        }

    @api.model
    def _test_fraudchecker_connection(self, api_key):
        # FraudChecker.link has no dedicated "check connection" endpoint. Calling the
        # check endpoint without a phone number cleanly distinguishes an invalid key
        # (401/403) from a valid one (400, "phone number required") without spending
        # a real lookup credit.
        try:
            resp = requests.post(
                FRAUDCHECKER_URL, headers={'Authorization': f'Bearer {api_key}'}, timeout=REQUEST_TIMEOUT,
            )
        except requests.exceptions.RequestException as e:
            return self._error('connection', _("Could not connect to FraudChecker.link: %s") % e)
        if resp.status_code == 401:
            return self._error('auth', _("FraudChecker.link: Authorization header missing."))
        if resp.status_code == 403:
            return self._classify_fraudchecker_403(resp)
        if resp.status_code == 400:
            return {'success': True, 'raw': {}}
        return self._error('unknown', _(
            "FraudChecker.link returned an unexpected response while testing the connection (HTTP %s)."
        ) % resp.status_code)

    @api.model
    def _classify_fraudchecker_403(self, resp):
        """A 403 from FraudChecker.link can mean either an invalid API key or a
        lapsed/missing subscription; the body message is the only way to tell them
        apart, so surface it directly rather than guessing.
        """
        try:
            message = (resp.json() or {}).get('message') or ''
        except ValueError:
            message = ''
        lowered = message.lower()
        if any(kw in lowered for kw in ('subscription', 'plan', 'payment', 'expired', 'limit')):
            return self._error('quota', _("FraudChecker.link: %s") % message)
        return self._error('auth', _("FraudChecker.link: %s") % (message or _("invalid or expired API key.")))

    # ------------------------------------------------------------------
    # BD Courier
    # ------------------------------------------------------------------

    @api.model
    def _check_bdcourier(self, api_key, phone):
        try:
            resp = requests.post(
                BDCOURIER_CHECK_URL,
                headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
                json={'phone': phone},
                timeout=REQUEST_TIMEOUT,
            )
        except requests.exceptions.RequestException as e:
            _logger.warning("BD Courier request failed: %s", e)
            return self._error('connection', _("Could not connect to BD Courier: %s") % e)

        if resp.status_code in (401, 403):
            return self._error('auth', _("BD Courier: invalid or expired API key."))
        if resp.status_code == 400:
            return self._error('request', _("BD Courier: phone number is required or invalid."))
        if resp.status_code in (402, 429):
            return self._error('quota', _(
                "BD Courier: your plan's call limit has been exceeded. "
                "Please upgrade your plan or wait for it to reset."
            ))
        if not resp.ok:
            return self._error('unknown', _("BD Courier returned an unexpected error (HTTP %s).") % resp.status_code)

        try:
            payload = resp.json()
        except ValueError:
            return self._error('unknown', _("BD Courier returned an invalid (non-JSON) response."))

        if payload.get('status') != 'success':
            message = payload.get('message') or _("BD Courier reported an error.")
            # BD Courier's "My Plan" payload uses this shape for "no subscription"/limit issues.
            if 'limit' in message.lower() or 'plan' in message.lower() or 'subscription' in message.lower():
                return self._error('quota', message)
            return self._error('api', message)

        data = payload.get('data') or {}
        summary = data.get('summary') or {}
        lines = []
        for key, info in data.items():
            if key == 'summary' or not isinstance(info, dict):
                continue
            lines.append({
                'courier_name': info.get('name') or key.capitalize(),
                'total_parcel': info.get('total_parcel') or 0,
                'success_parcel': info.get('success_parcel') or 0,
                'cancelled_parcel': info.get('cancelled_parcel') or 0,
                'success_ratio': info.get('success_ratio') or 0.0,
            })

        return {
            'success': True,
            'total_parcels': summary.get('total_parcel') or 0,
            'total_delivered': summary.get('success_parcel') or 0,
            'total_cancelled': summary.get('cancelled_parcel') or 0,
            'success_ratio': summary.get('success_ratio') or 0.0,
            'lines': lines,
            'fraud_reports': payload.get('reports') or [],
            'risk_verdict': payload.get('risk_verdict') or {},
            'raw': payload,
        }

    @api.model
    def _test_bdcourier_connection(self, api_key):
        try:
            resp = requests.get(
                BDCOURIER_CONNECTION_URL, headers={'Authorization': f'Bearer {api_key}'}, timeout=REQUEST_TIMEOUT,
            )
        except requests.exceptions.RequestException as e:
            return self._error('connection', _("Could not connect to BD Courier: %s") % e)
        if resp.status_code in (401, 403):
            return self._error('auth', _("BD Courier: invalid or expired API key."))
        if not resp.ok:
            return self._error('unknown', _(
                "BD Courier returned an unexpected response while testing the connection (HTTP %s)."
            ) % resp.status_code)
        try:
            data = resp.json()
        except ValueError:
            data = {}
        if data and data.get('status') and data.get('status') != 'success':
            return self._error('auth', data.get('message') or _("BD Courier connection test failed."))
        return {'success': True, 'raw': data}
