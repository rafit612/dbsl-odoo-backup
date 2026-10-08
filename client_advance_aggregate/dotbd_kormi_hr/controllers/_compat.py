# -*- coding: utf-8 -*-
"""Cross-version compatibility layer for Odoo 18.0 / 19.0 / 19.5.

Every shim here corresponds to a difference measured on a running server during
Phase 0, not inferred from source. See docs/PROTOCOL_NOTES.md.
"""
import functools
import logging

from odoo import release
from odoo.http import request

_logger = logging.getLogger(__name__)

MAJOR = release.version_info[0]
MINOR = release.version_info[1]

# ── Route type ──────────────────────────────────────────────────────────────
# 18.0 has no 'jsonrpc' dispatcher: @route(type='jsonrpc') trips an assert at
# module load, so the whole module fails to install. 19.0+ accepts 'json' as a
# deprecated alias but logs a warning on every registration.
JSON = 'json' if MAJOR < 19 else 'jsonrpc'

# ── Session.finalize ────────────────────────────────────────────────────────
# 19.5 moved odoo/http.py to the package odoo/http/ and turned Session methods
# into module-level functions. The body of finalize() is byte-identical across
# all three versions; only the calling convention changed.
try:                                                          # 19.5
    from odoo.http.session import finalize as _finalize_fn
except ImportError:                                           # 18.0 / 19.0
    _finalize_fn = None


def finalize_session(session, env):
    """Convert a pre-session into a logged-in one, on any supported version."""
    if _finalize_fn is not None:
        _finalize_fn(session, env)
    else:
        session.finalize(env)


# ── Session.authenticate ────────────────────────────────────────────────────
# Three different shapes, measured on each server rather than assumed:
#   18.0  session.authenticate(dbname, credential)          — method, takes a db name
#   19.0  session.authenticate(env, credential)              — method, takes an env
#   19.5  odoo.http.session.authenticate(session, env, cred) — module-level function
# The first-argument change between 18.0 and 19.0 is the dangerous one: passing
# an env where a dbname is expected does not raise, it just fails to find the
# database, so this must branch on the real signature and not on a guess.
try:                                                          # 19.5
    from odoo.http.session import authenticate as _authenticate_fn
except ImportError:                                           # 18.0 / 19.0
    _authenticate_fn = None


def authenticate_session(session, env, credential):
    """Verify a password and log the session in, on any supported version.

    Returns Odoo's own auth info dict. When the account has MFA armed this
    leaves the session in a *pre*-authenticated state rather than a logged-in
    one — the caller must check, because a pre-session looks superficially
    successful.
    """
    if _authenticate_fn is not None:                          # 19.5
        return _authenticate_fn(session, env, credential)
    if MAJOR >= 19:                                           # 19.0
        return session.authenticate(env, credential)
    return session.authenticate(env.cr.dbname, credential)    # 18.0


def session_is_logged_in(session, uid):
    """True when the session is fully authenticated, not merely pre-authenticated.

    `authenticate()` stores `pre_uid` and only promotes it to `uid` once MFA is
    satisfied. Treating a pre-session as signed in would hand out access that
    sidesteps someone's second factor.
    """
    return bool(session.get('uid')) and session.get('uid') == uid


def groups_field(env):
    """'group_ids' on 19.0+, 'groups_id' on 18.0.

    Detected from the registry rather than branched on the version number, so a
    future rename does not silently produce wrong writes.
    """
    return 'group_ids' if 'group_ids' in env['res.users']._fields else 'groups_id'


# ── Response envelope ───────────────────────────────────────────────────────

def ok(data=None, **extra):
    payload = {'success': True, 'data': data if data is not None else {}}
    payload.update(extra)
    return payload


def err(code, message=None, **extra):
    """Machine-readable `code` first; `message` is for humans and may change."""
    payload = {'success': False, 'error': code}
    if message:
        payload['message'] = message
    payload.update(extra)
    return payload


# ── Grant enforcement ───────────────────────────────────────────────────────

class GrantDenied(Exception):
    """Raised when the caller has no grant covering the requested capability."""

    def __init__(self, code='no_grant', message=None):
        self.code = code
        self.message = message
        super().__init__(code)


def requires_grant(*capabilities):
    """Refuse the call unless the caller's grant carries every capability.

    Applied to every portal endpoint. `KormiPortalController` asserts in its own
    test that no `/kormi/api/v1/portal/*` route is missing it, so forgetting the
    decorator fails the suite rather than opening a hole.

    The resolved grant is attached to the request as `request.kormi_grant`, so
    the endpoint never re-reads it and cannot accidentally use a different one.
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(self, *args, **kwargs):
            grant = request.env['kormi.access.grant'].sudo()._resolve_for_user(
                request.env.uid)
            if not grant:
                _logger.info('kormi: no active grant for uid %s on %s',
                             request.env.uid, func.__name__)
                return err('no_grant', 'No active access grant for this user.')
            missing = [c for c in capabilities if not getattr(grant, c, False)]
            if missing:
                _logger.info('kormi: uid %s lacks %s on %s',
                             request.env.uid, missing, func.__name__)
                return err('capability_denied',
                           'This account is not allowed to perform that action.',
                           missing=missing)
            request.kormi_grant = grant
            return func(self, *args, **kwargs)

        wrapper._kormi_requires_grant = capabilities
        return wrapper
    return decorator
