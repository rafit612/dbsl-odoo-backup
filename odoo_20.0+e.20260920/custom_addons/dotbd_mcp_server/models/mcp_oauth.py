import base64
import datetime
import hashlib
import hmac
import ipaddress
import json
import re
import secrets
import socket
import time
from urllib.parse import urlsplit

import requests

from odoo import api, fields, models
from odoo.tools import SQL

CODE_TTL = 600
ACCESS_TTL = 3600
REFRESH_TTL = 30 * 24 * 3600
METADATA_CACHE_SECONDS = 3600
METADATA_MAX_BYTES = 64 * 1024
CIMD_FETCHES_PER_MINUTE = 30
METADATA_DEADLINE = 8
FORBIDDEN_REDIRECT_SCHEMES = {
    'javascript', 'data', 'file', 'vbscript', 'about', 'blob', 'ftp', 'http', '', 'search', 'search-ms', 'shell',
}
LOOPBACK_HOSTS = {'localhost', '127.0.0.1', '::1'}
CHALLENGE = re.compile(r'^[A-Za-z0-9._~-]{43,128}$')
SCOPES = ('mcp:read', 'mcp:write')


class OAuthError(Exception):
    def __init__(self, error, description='', status=400):
        super().__init__(description or error)
        self.error, self.description, self.status = error, description, status


def token_hash(value):
    return hashlib.sha256((value or '').encode()).hexdigest()


def _now():
    return fields.Datetime.now()


def redirect_uri_ok(uri):
    """https, loopback http, or a native app scheme. Control characters are refused
    before urlsplit, because urlsplit silently strips some of them."""
    if not isinstance(uri, str) or not uri or len(uri) > 2048 or any(ord(c) < 0x21 or ord(c) == 0x7f for c in uri):
        return False
    try:
        parts = urlsplit(uri)
    except ValueError:
        return False
    # https://claude.ai@evil.example/ goes to evil.example but reads like claude.ai on a consent page.
    if parts.fragment or '@' in parts.netloc:
        return False
    if parts.scheme.startswith('ms-'):  # Windows handlers that run programs
        return False
    if parts.scheme == 'https':
        return bool(parts.netloc)
    if parts.scheme == 'http':
        return parts.hostname in LOOPBACK_HOSTS
    return parts.scheme not in FORBIDDEN_REDIRECT_SCHEMES


def is_public_https_url(url):
    """Refuse anything that could point the server at its own network (SSRF)."""
    if not isinstance(url, str) or len(url) > 2048:
        return False
    try:
        parts = urlsplit(url)
        port = parts.port or 443
    except ValueError:
        return False
    if parts.scheme != 'https' or not parts.hostname or parts.username or parts.password or parts.fragment:
        return False
    if parts.path in ('', '/'):
        return False
    try:
        addresses = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return False
    return bool(addresses) and all(ipaddress.ip_address(item[4][0]).is_global for item in addresses)


def _lock_row(record):
    """Two parallel redemptions of one code or refresh token must not both succeed."""
    if record:
        record.env.cr.execute(SQL('SELECT 1 FROM %s WHERE id = %s FOR UPDATE', SQL.identifier(record._table), record.id))
        record.invalidate_recordset()


def verify_pkce(verifier, challenge):
    if not isinstance(verifier, str) or not CHALLENGE.match(verifier):
        return False
    digest = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    return hmac.compare_digest(digest, challenge)


def granted_scope(requested, read_only=False):
    """What a consent grants: never more than was requested. No scope, or 'mcp', means both."""
    words = set((requested or '').split())
    wants_write = not words or 'mcp' in words or 'mcp:write' in words
    return 'mcp:read mcp:write' if wants_write and not read_only else 'mcp:read'


class McpOAuthClient(models.Model):
    _name = 'dotbd.mcp.oauth.client'
    _description = 'MCP OAuth Client'
    _order = 'id desc'
    _rec_name = 'client_name'

    client_id = fields.Char(required=True, index=True, readonly=True)
    client_name = fields.Char(required=True)
    client_secret_hash = fields.Char(readonly=True, groups='base.group_system')
    kind = fields.Selection([('dcr', 'Self-registered'), ('cimd', 'Metadata document')], default='dcr', readonly=True, required=True)
    redirect_uris = fields.Text(required=True, readonly=True)
    token_auth_method = fields.Selection(
        [('none', 'None (public client)'), ('client_secret_post', 'Client secret')], default='none', required=True, readonly=True)
    metadata_fetched_at = fields.Datetime(readonly=True)
    active = fields.Boolean(default=True)
    token_ids = fields.One2many('dotbd.mcp.oauth.token', 'client_id')
    # Only so the cleanup can see them. Deleting the client would silently lift a person's block.
    blocked_user_ids = fields.Many2many('res.users', 'dotbd_mcp_user_blocked_client_rel', 'client_id', 'user_id')
    allowed_user_ids = fields.Many2many('res.users', 'dotbd_mcp_user_allowed_client_rel', 'client_id', 'user_id')

    _client_id_uniq = models.Constraint('unique(client_id)', 'Duplicate client id.')

    @api.model
    def _register_dcr(self, payload):
        """RFC 7591 registration. Returns ``(client, plain secret or None)``."""
        if not isinstance(payload, dict):
            raise OAuthError('invalid_client_metadata', 'The body must be a JSON object.')
        uris = payload.get('redirect_uris')
        if not isinstance(uris, list) or not uris or len(uris) > 10 or not all(redirect_uri_ok(uri) for uri in uris):
            raise OAuthError('invalid_redirect_uri', 'redirect_uris must be https, loopback http, or an app scheme.')
        method = payload.get('token_endpoint_auth_method') or 'none'
        if method not in ('none', 'client_secret_post'):
            raise OAuthError('invalid_client_metadata', 'Unsupported token_endpoint_auth_method.')
        secret = secrets.token_urlsafe(32) if method == 'client_secret_post' else None
        # sudo: registration is anonymous by design; the client gains nothing until a user consents
        client = self.sudo().create({
            'client_id': secrets.token_urlsafe(24),
            'client_name': self._clean_name(payload.get('client_name')),
            'client_secret_hash': token_hash(secret) if secret else False,
            'redirect_uris': '\n'.join(uris),
            'token_auth_method': method,
            'kind': 'dcr',
        })
        return client, secret

    @staticmethod
    def _clean_name(name):
        if not isinstance(name, str):
            return 'MCP client'
        return ''.join(c for c in name if ord(c) >= 0x20 and ord(c) != 0x7f)[:128].strip() or 'MCP client'

    @api.model
    def _get_client(self, client_id, fetch=True):
        """Find a client. A URL client id is resolved from its metadata document.

        Anonymous routes pass fetch=False. A real client has already been through the login page,
        so its row exists, and nobody can make the server call out without logging in."""
        if not isinstance(client_id, str) or not client_id:
            return self.browse()
        if fetch and client_id.startswith('https://'):
            return self._get_cimd_client(client_id)
        # sudo: clients are looked up before any user is known
        return self.sudo().search([('client_id', '=', client_id), ('active', '=', True)], limit=1)

    @api.model
    def _get_cimd_client(self, url):
        # sudo: clients are looked up before any user is known
        client = self.sudo().with_context(active_test=False).search([('client_id', '=', url)], limit=1)
        if client and not client.active:
            return self.browse()
        if client and client.metadata_fetched_at and \
                client.metadata_fetched_at > _now() - datetime.timedelta(seconds=METADATA_CACHE_SECONDS):
            return client
        # Anonymous routes reach this, so the outbound fetch must not be a free amplifier.
        if self.env['dotbd.mcp.rate'].sudo()._hit('cimd') > CIMD_FETCHES_PER_MINUTE:
            return client
        document = self._fetch_metadata(url)
        if document is None:
            return client
        vals = {
            'client_name': self._clean_name(document.get('client_name')),
            'redirect_uris': '\n'.join(document['redirect_uris']),
            'metadata_fetched_at': _now(),
        }
        if client:
            client.write(vals)
            return client
        return self.sudo().create(dict(vals, client_id=url, kind='cimd', token_auth_method='none'))

    @api.model
    def _fetch_metadata(self, url):
        """Fetch and validate a Client ID Metadata Document, or return None."""
        if not is_public_https_url(url):
            return None
        try:
            with requests.get(url, timeout=5, allow_redirects=False, stream=True,
                              headers={'Accept': 'application/json'}) as response:
                if response.status_code != 200:
                    return None
                # The timeout covers each read only. A server dripping bytes would otherwise hold a worker.
                deadline = time.monotonic() + METADATA_DEADLINE
                body = b''
                for chunk in response.iter_content(8192):
                    body += chunk
                    if len(body) > METADATA_MAX_BYTES or time.monotonic() > deadline:
                        return None
        except (requests.RequestException, OSError):
            return None
        try:
            document = json.loads(body)
        except ValueError:
            return None
        if not isinstance(document, dict) or document.get('client_id') != url or not document.get('client_name'):
            return None
        uris = document.get('redirect_uris')
        if not isinstance(uris, list) or not uris or len(uris) > 10 or not all(redirect_uri_ok(uri) for uri in uris):
            return None
        return document

    def _redirect_allowed(self, uri):
        """Exact match. Loopback may change port (RFC 8252), since native apps pick a free one."""
        self.ensure_one()
        if not redirect_uri_ok(uri):
            return False
        registered = [line.strip() for line in (self.redirect_uris or '').splitlines() if line.strip()]
        if uri in registered:
            return True
        parts = urlsplit(uri)
        if parts.scheme != 'http' or parts.hostname not in LOOPBACK_HOSTS:
            return False
        for candidate in registered:
            other = urlsplit(candidate)
            if other.scheme == 'http' and other.hostname == parts.hostname and other.path == parts.path \
                    and other.query == parts.query:
                return True
        return False

    def _check_secret(self, secret):
        self.ensure_one()
        client = self.sudo()
        if client.token_auth_method == 'none':
            return True
        return isinstance(secret, str) and hmac.compare_digest(client.client_secret_hash or '', token_hash(secret))


class McpOAuthCode(models.Model):
    _name = 'dotbd.mcp.oauth.code'
    _description = 'MCP OAuth Authorization Code'

    code_hash = fields.Char(required=True, index=True)
    client_id = fields.Many2one('dotbd.mcp.oauth.client', required=True, ondelete='cascade')
    user_id = fields.Many2one('res.users', required=True, ondelete='cascade')
    redirect_uri = fields.Char(required=True)
    code_challenge = fields.Char(required=True)
    scope = fields.Char(required=True)
    resource = fields.Char()
    expires_at = fields.Datetime(required=True)
    used = fields.Boolean(default=False)

    @api.model
    def _issue(self, client, user_id, redirect_uri, challenge, scope, resource):
        code = secrets.token_urlsafe(32)
        # sudo: no user has access to this table, only the flow writes it
        self.sudo().create({
            'code_hash': token_hash(code), 'client_id': client.id, 'user_id': user_id,
            'redirect_uri': redirect_uri, 'code_challenge': challenge, 'scope': scope, 'resource': resource,
            'expires_at': _now() + datetime.timedelta(seconds=CODE_TTL),
        })
        return code

    @api.model
    def _consume(self, code, client, redirect_uri, verifier):
        # sudo: the token endpoint is anonymous; possession of the code is the credential
        rec = self.sudo().search([('code_hash', '=', token_hash(code))], limit=1)
        _lock_row(rec)
        if rec.used:
            # A second use means the code may have been stolen, so what it gave out stops working.
            self.env['dotbd.mcp.oauth.token'].sudo().search([
                ('client_id', '=', rec.client_id.id), ('user_id', '=', rec.user_id.id), ('create_date', '>=', rec.create_date),
            ]).write({'revoked': True})
        if not rec or rec.used or rec.expires_at < _now():
            raise OAuthError('invalid_grant', 'The code is invalid, expired or already used.')
        rec.used = True
        if rec.client_id != client or rec.redirect_uri != redirect_uri or not verify_pkce(verifier, rec.code_challenge):
            raise OAuthError('invalid_grant', 'The code does not match this request.')
        return rec


class McpOAuthToken(models.Model):
    """Tokens are stored only as SHA-256 hashes."""
    _name = 'dotbd.mcp.oauth.token'
    _description = 'MCP Connection'
    _order = 'id desc'
    _rec_name = 'client_name'

    access_hash = fields.Char(required=True, index=True, groups='base.group_system')
    refresh_hash = fields.Char(required=True, index=True, groups='base.group_system')
    family = fields.Char(required=True, index=True, groups='base.group_system')
    client_id = fields.Many2one('dotbd.mcp.oauth.client', required=True, ondelete='cascade')
    client_name = fields.Char(related='client_id.client_name')
    user_id = fields.Many2one('res.users', required=True, ondelete='cascade', index=True)
    scope = fields.Char(required=True)
    resource = fields.Char()
    access_expires_at = fields.Datetime(required=True)
    refresh_expires_at = fields.Datetime(required=True)
    revoked = fields.Boolean(default=False)
    last_used_at = fields.Datetime()

    @api.model
    def _issue(self, client, user_id, scope, resource, family=None):
        access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        # sudo: tokens are only ever written by the OAuth flow
        self.sudo().create({
            'access_hash': token_hash(access), 'refresh_hash': token_hash(refresh),
            'family': family or secrets.token_urlsafe(16),
            'client_id': client.id, 'user_id': user_id, 'scope': scope, 'resource': resource,
            'access_expires_at': _now() + datetime.timedelta(seconds=ACCESS_TTL),
            'refresh_expires_at': _now() + datetime.timedelta(seconds=REFRESH_TTL),
        })
        return {'access_token': access, 'token_type': 'Bearer', 'expires_in': ACCESS_TTL,
                'refresh_token': refresh, 'scope': scope}

    @api.model
    def _resolve_access(self, token):
        """Return the live token row for a bearer value, or an empty recordset."""
        # sudo: bearer lookup happens before any user is bound
        rec = self.sudo().search([
            ('access_hash', '=', token_hash(token)), ('revoked', '=', False), ('client_id.active', '=', True),
        ], limit=1)
        if not rec or rec.access_expires_at < _now() or not rec.user_id.active:
            return self.browse()
        now = _now()
        # Avoid one write per request.
        if not rec.last_used_at or rec.last_used_at < now - datetime.timedelta(seconds=60):
            rec.last_used_at = now
        return rec

    @api.model
    def _refresh(self, refresh_token, client):
        # sudo: the token endpoint is anonymous; possession of the token is the credential
        rec = self.sudo().with_context(active_test=False).search([('refresh_hash', '=', token_hash(refresh_token))], limit=1)
        _lock_row(rec)
        if not rec or rec.client_id != client:
            raise OAuthError('invalid_grant', 'The refresh token is invalid.')
        if rec.revoked:
            # A replayed token means it may have been stolen: end the whole chain.
            self.sudo().search([('family', '=', rec.family)]).write({'revoked': True})
            raise OAuthError('invalid_grant', 'The refresh token was already used.')
        if rec.refresh_expires_at < _now() or not rec.user_id.active or not client.active:
            raise OAuthError('invalid_grant', 'The refresh token has expired.')
        rec.revoked = True
        return self._issue(client, rec.user_id.id, rec.scope, rec.resource, family=rec.family)

    @api.model
    def _revoke_value(self, token, client):
        digest = token_hash(token)
        # sudo: revocation is anonymous; it only needs the token and its client
        rows = self.sudo().search([
            '|', ('access_hash', '=', digest), ('refresh_hash', '=', digest), ('client_id', '=', client.id),
        ])
        if rows:
            self.sudo().search([('family', 'in', rows.mapped('family'))]).write({'revoked': True})

    def action_revoke(self):
        # sudo: the record rule already limits self to rows this user may see; the table is read-only by ACL
        self.check_access('read')
        self.sudo().write({'revoked': True})

    @api.model
    def _cleanup(self):
        now = _now()
        # sudo: housekeeping from the cron
        self.env['dotbd.mcp.oauth.code'].sudo().search([('expires_at', '<', now)]).unlink()
        self.sudo().search(['|', ('refresh_expires_at', '<', now - datetime.timedelta(days=30)), '&',
                            ('revoked', '=', True), ('write_date', '<', now - datetime.timedelta(days=30))]).unlink()
        self.env['dotbd.mcp.oauth.client'].sudo().search([
            ('token_ids', '=', False), ('create_date', '<', now - datetime.timedelta(days=1)),
            ('blocked_user_ids', '=', False), ('allowed_user_ids', '=', False),
        ]).unlink()
