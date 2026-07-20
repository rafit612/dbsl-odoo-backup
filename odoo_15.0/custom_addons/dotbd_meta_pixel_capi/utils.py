# -*- coding: utf-8 -*-
"""
Facebook Conversions API utilities.

Normalization rules follow the official CAPI spec:
  https://developers.facebook.com/docs/marketing-api/conversions-api/parameters/customer-information-parameters

All PII fields must be SHA-256 hashed.  Non-PII fields (IP, UA, fbp, fbc) must
NOT be hashed — they are sent in plain text.
"""
import hashlib
import re
import time
import logging

_logger = logging.getLogger(__name__)

# ── API constants ─────────────────────────────────────────────────────────────
FB_GRAPH_API_VERSION = 'v21.0'
FB_CAPI_BASE = 'https://graph.facebook.com/{version}/{pixel_id}/events'
# Identifies this Odoo module as the sending partner
FB_PARTNER_AGENT = 'odoo_dotbd_meta_pixel_capi_3.0.0'


# ── Low-level helper ──────────────────────────────────────────────────────────

def _sha256(value: str) -> str:
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


# ── Normalization + hashing per Facebook field spec ───────────────────────────

def hash_email(email: str):
    """
    em — Lowercase, strip whitespace, then SHA-256.
    Example: "  User@Example.COM  " → sha256("user@example.com")
    """
    if not email:
        return None
    return _sha256(email.strip().lower())


def hash_phone(phone: str):
    """
    ph — Remove all non-digit characters (country code included, no + prefix).
    Example: "+1 (555) 123-4567" → sha256("15551234567")
    """
    if not phone:
        return None
    digits = re.sub(r'\D', '', phone)
    return _sha256(digits) if digits else None


def hash_fn(first_name: str):
    """
    fn — Lowercase, strip, remove punctuation (hyphens kept for compound names).
    Example: "John-Paul" → sha256("john-paul")
    """
    if not first_name:
        return None
    val = first_name.strip().lower()
    val = re.sub(r"[^\w\-]", '', val, flags=re.UNICODE).strip()
    return _sha256(val) if val else None


def hash_ln(last_name: str):
    """ln — Same normalization rules as fn."""
    return hash_fn(last_name)


def hash_city(city: str):
    """
    ct — Lowercase, remove all spaces and punctuation.
    Example: "New York" → sha256("newyork")
    """
    if not city:
        return None
    val = re.sub(r'[^a-z]', '', city.strip().lower())
    return _sha256(val) if val else None


def hash_state(state_code: str = None, state_name: str = None):
    """
    st — 2-character ANSI code (lowercase) for US states; full name lowercase elsewhere.
    Example US: "CA" → sha256("ca")
    Example international: "Bavaria" → sha256("bavaria")
    """
    if state_code:
        val = state_code.strip().lower()
        if val:
            return _sha256(val)
    if state_name:
        val = state_name.strip().lower()
        return _sha256(val) if val else None
    return None


def hash_zip(zip_code: str):
    """
    zp — Lowercase, remove spaces and dashes.
    Example: "SW1A 1AA" → sha256("sw1a1aa"),  "94103" → sha256("94103")
    """
    if not zip_code:
        return None
    val = zip_code.strip().lower().replace(' ', '').replace('-', '')
    return _sha256(val) if val else None


def hash_country(country_code: str):
    """
    country — ISO 3166-1 alpha-2, lowercase, 2 characters.
    Example: "US" → sha256("us")
    """
    if not country_code:
        return None
    return _sha256(country_code.strip().lower())


def hash_gender(gender: str):
    """
    ge — Single character: 'm' or 'f', lowercase.
    Accepts 'male'/'female'/etc. and takes the first character.
    """
    if not gender:
        return None
    g = gender.strip().lower()[:1]
    return _sha256(g) if g in ('m', 'f') else None


def hash_dob(dob) -> str:
    """
    db — Date of birth in YYYYMMDD format before hashing.
    Accepts a date/datetime object or a string in any format (non-digits stripped).
    """
    if not dob:
        return None
    if hasattr(dob, 'strftime'):
        val = dob.strftime('%Y%m%d')
    else:
        val = re.sub(r'\D', '', str(dob))
    return _sha256(val) if len(val) == 8 else None


def hash_external_id(external_id) -> str:
    """
    external_id — Any unique customer identifier (e.g. Odoo partner.id).
    Should be hashed consistently across all events for the same customer.
    """
    if not external_id:
        return None
    return _sha256(str(external_id).strip())


# ── fbc / fbp helpers ─────────────────────────────────────────────────────────

def build_fbc_from_fbclid(fbclid: str) -> str:
    """
    Construct the _fbc cookie format when the cookie is absent but fbclid is
    available in the page URL.  Format: fb.1.<creation_timestamp_ms>.<fbclid>
    """
    if not fbclid:
        return None
    return 'fb.1.{}.{}'.format(int(time.time() * 1000), fbclid)


def extract_fbclid_from_url(url: str):
    """Extract the fbclid query parameter from a URL string."""
    if not url:
        return None
    try:
        from urllib.parse import urlparse, parse_qs
        params = parse_qs(urlparse(url).query)
        return params.get('fbclid', [None])[0]
    except Exception:
        return None


# ── Event builder ─────────────────────────────────────────────────────────────

def build_capi_event(
    event_name: str,
    event_id: str,
    event_source_url: str,
    user_data: dict,
    custom_data: dict = None,
) -> dict:
    """
    Build one server event object per the CAPI spec.

    Spec reference:
      https://developers.facebook.com/docs/marketing-api/conversions-api/parameters/server-event
    """
    # Strip None / empty values from user_data
    clean_ud = {}
    for k, v in user_data.items():
        if v is None or v == '' or v == []:
            continue
        if isinstance(v, list):
            filtered = [x for x in v if x]
            if filtered:
                clean_ud[k] = filtered
        else:
            clean_ud[k] = v

    event = {
        'event_name': event_name,
        'event_time': int(time.time()),
        'event_id': event_id,
        'event_source_url': event_source_url or '',
        'action_source': 'website',
        'user_data': clean_ud,
    }
    if custom_data:
        # Strip None values; keep zero/empty-string intentionally
        event['custom_data'] = {k: v for k, v in custom_data.items()
                                 if v is not None}
    return event


# ── CAPI sender ───────────────────────────────────────────────────────────────

def send_fb_capi(
    pixel_id: str,
    access_token: str,
    test_event_code: str,
    events: list,
) -> dict:
    """
    POST one or more server events to the Facebook Conversions API.

    Main body params sent:
      data            — list of server event objects  (required)
      partner_agent   — identifies this integration    (recommended)
      test_event_code — for Events Manager test tool   (optional)

    Returns the parsed JSON response, or None on failure.
    Errors are always logged and never re-raised so payment flows are not blocked.
    """
    try:
        import requests as req_lib

        payload = {
            'data': events,
            'partner_agent': FB_PARTNER_AGENT,
        }
        if test_event_code:
            payload['test_event_code'] = test_event_code

        url = FB_CAPI_BASE.format(
            version=FB_GRAPH_API_VERSION,
            pixel_id=pixel_id,
        )
        resp = req_lib.post(
            url,
            params={'access_token': access_token},
            json=payload,
            timeout=8,
        )
        resp.raise_for_status()
        result = resp.json()
        _logger.debug('Facebook CAPI response for pixel %s: %s', pixel_id, result)
        return result
    except Exception as exc:
        _logger.error('Facebook CAPI request failed (pixel=%s, events=%s): %s',
                      pixel_id, [e.get('event_name') for e in events], exc)
        return None
