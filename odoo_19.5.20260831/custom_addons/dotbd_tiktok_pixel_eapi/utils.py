# -*- coding: utf-8 -*-
"""
TikTok Events API utilities.

Normalization rules follow the official TikTok Events API v1.3 spec:
  https://business-api.tiktok.com/portal/docs/parameters/v1.3

PII fields that MUST be SHA-256 hashed before sending:
  email, phone_number (E.164 format), external_id

Fields that must NOT be hashed (plain text):
  ip, user_agent, ttclid, ttp

Key difference from Meta CAPI:
  - TikTok only hashes 3 PII fields (not city/state/zip/country/gender/dob)
  - Phone must be normalized to E.164 format BEFORE hashing
  - Auth uses Access-Token header (not query param)
  - Payload wraps events under data[] with event_source + event_source_id at root
"""
import hashlib
import re
import time
import logging

_logger = logging.getLogger(__name__)

# ── API constants ─────────────────────────────────────────────────────────────
TT_EVENTS_API_URL = 'https://business-api.tiktok.com/open_api/v1.3/event/track/'
TT_PARTNER_AGENT = 'odoo_dotbd_tiktok_pixel_eapi_1.0.0'


# ── Low-level helper ──────────────────────────────────────────────────────────

def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


# ── PII hashing per TikTok spec ───────────────────────────────────────────────

def hash_email(email: str):
    """
    email — Lowercase, strip whitespace, then SHA-256.
    Example: "  User@Example.COM  " → sha256("user@example.com")
    """
    if not email:
        return None
    return _sha256(email.strip().lower())


def hash_phone(phone: str):
    """
    phone — Normalize to E.164 format first, then SHA-256.

    E.164 format: +{country_code}{subscriber_number}
    Example: "+1 (555) 123-4567" → sha256("+15551234567")
    Example: "+8801711234567"    → sha256("+8801711234567")

    If the phone lacks a leading +, one is added on the assumption that a
    country code is already included (e.g. "8801711234567" → "+8801711234567").
    Phones stored without country code will not match TikTok's hashed value —
    store numbers in E.164 in Odoo for best match rates.
    """
    if not phone:
        return None
    # Keep only + and digits
    cleaned = re.sub(r'[^\d+]', '', phone.strip())
    if not cleaned:
        return None
    # Ensure E.164 + prefix
    if not cleaned.startswith('+'):
        cleaned = '+' + cleaned
    return _sha256(cleaned)


def hash_external_id(external_id) -> str:
    """
    external_id — Strip whitespace, then SHA-256.
    Use Odoo partner.id as a stable customer identifier.
    Example: partner.id = 42 → sha256("42")
    """
    if not external_id:
        return None
    return _sha256(str(external_id).strip())


# ── ttclid helpers ────────────────────────────────────────────────────────────

def extract_ttclid_from_url(url: str):
    """Extract the ttclid query parameter from a URL string."""
    if not url:
        return None
    try:
        from urllib.parse import urlparse, parse_qs
        params = parse_qs(urlparse(url).query)
        return params.get('ttclid', [None])[0]
    except Exception:
        return None


# ── Event builder ─────────────────────────────────────────────────────────────

def build_tiktok_event(
    event_name: str,
    event_id: str,
    page_url: str,
    page_referrer: str = None,
    user_data: dict = None,
    properties: dict = None,
) -> dict:
    """
    Build one server event object for the TikTok Events API v1.3 data[] array.

    Spec reference:
      https://business-api.tiktok.com/portal/docs/parameters/v1.3

    Note: this returns one item for the data[] array — NOT the full payload.
    The full payload is assembled by send_tiktok_eapi().
    """
    event = {
        'event': event_name,
        'event_time': int(time.time()),
        'event_id': event_id,
    }

    # page context
    page = {}
    if page_url:
        page['url'] = page_url
    if page_referrer:
        page['referrer'] = page_referrer
    if page:
        event['page'] = page

    # user data — strip None / empty values
    if user_data:
        clean_user = {k: v for k, v in user_data.items() if v is not None and v != ''}
        if clean_user:
            event['user'] = clean_user

    # properties — strip None and empty strings/lists; keep 0 and False intentionally.
    # Empty currency/content_name etc. trigger TikTok validation warnings.
    if properties:
        clean_props = {
            k: v for k, v in properties.items()
            if v is not None and v != '' and v != []
        }
        if clean_props:
            event['properties'] = clean_props

    return event


# ── EAPI sender ───────────────────────────────────────────────────────────────

def send_tiktok_eapi(
    pixel_id: str,
    access_token: str,
    test_event_code: str,
    events: list,
) -> dict:
    """
    POST one or more server events to the TikTok Events API v1.3.

    Full payload structure:
      event_source       — always "web" for website events
      event_source_id    — your TikTok Pixel ID
      test_event_code    — optional; from Events Manager Test Events tab
      data               — list of server event objects

    Auth: Access-Token header (plain token, no Bearer prefix).

    Returns the parsed JSON response, or None on failure.
    Errors are always logged and never re-raised so payment flows are not blocked.
    """
    try:
        import requests as req_lib

        payload = {
            'event_source': 'web',
            'event_source_id': pixel_id,
            'data': events,
        }
        if test_event_code:
            payload['test_event_code'] = test_event_code

        resp = req_lib.post(
            TT_EVENTS_API_URL,
            headers={
                'Access-Token': access_token,
                'Content-Type': 'application/json',
            },
            json=payload,
            timeout=8,
        )
        resp.raise_for_status()
        result = resp.json()
        _logger.debug('TikTok EAPI response for pixel %s: %s', pixel_id, result)
        return result
    except Exception as exc:
        _logger.error(
            'TikTok EAPI request failed (pixel=%s, events=%s): %s',
            pixel_id,
            [e.get('event') for e in events],
            exc,
        )
        return None
