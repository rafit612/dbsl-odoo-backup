"""MCP protocol rules for one request, with no Odoo imports.

Dual-era per https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning:
requests with per-request ``_meta`` are served as 2026-07-28, an ``initialize`` selects the
legacy revisions. Both are stateless here, so no session id is ever minted.
"""
import base64
import binascii

MODERN_VERSION = '2026-07-28'
LEGACY_VERSIONS = ('2025-11-25', '2025-06-18')
SUPPORTED_VERSIONS = (MODERN_VERSION,) + LEGACY_VERSIONS

META_VERSION = 'io.modelcontextprotocol/protocolVersion'
META_CAPABILITIES = 'io.modelcontextprotocol/clientCapabilities'
META_CLIENT = 'io.modelcontextprotocol/clientInfo'
META_SERVER = 'io.modelcontextprotocol/serverInfo'

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602
INTERNAL_ERROR = -32603
SERVER_ERROR = -32000
LEGACY_RESOURCE_NOT_FOUND = -32002
HEADER_MISMATCH = -32020
UNSUPPORTED_VERSION = -32022

NAMED_METHODS = ('tools/call', 'resources/read', 'prompts/get')
# Modern results that must say how long they may be cached.
CACHEABLE_METHODS = ('tools/list', 'prompts/list', 'resources/list', 'resources/read', 'resources/templates/list')


class ProtocolError(Exception):
    def __init__(self, code, message, status=400, data=None):
        super().__init__(message)
        self.code, self.message, self.status, self.data = code, message, status, data


def error_body(request_id, code, message, data=None):
    error = {'code': code, 'message': message}
    if data is not None:
        error['data'] = data
    body = {'jsonrpc': '2.0', 'error': error}
    if request_id is not None:
        body['id'] = request_id
    return body


def result_body(request_id, result):
    return {'jsonrpc': '2.0', 'id': request_id, 'result': result}


def parse_envelope(payload):
    """Return ``(method, params, request_id, is_notification)`` or raise ProtocolError."""
    if not isinstance(payload, dict) or payload.get('jsonrpc') != '2.0':
        raise ProtocolError(INVALID_REQUEST, 'Expected one JSON-RPC 2.0 object.')
    method = payload.get('method')
    if not isinstance(method, str) or not method:
        raise ProtocolError(INVALID_REQUEST, 'Expected a method name.')
    is_notification = 'id' not in payload
    request_id = payload.get('id')
    if not is_notification and (isinstance(request_id, bool) or not isinstance(request_id, (str, int))):
        raise ProtocolError(INVALID_REQUEST, 'The request id must be a string or an integer.')
    params = payload.get('params')
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise ProtocolError(INVALID_PARAMS, 'params must be an object.')
    return method, params, request_id, is_notification


def decode_header_value(value):
    """Decode the ``=?base64?...?=`` form of Mcp-Name. None when it is malformed."""
    if not (value.startswith('=?base64?') and value.endswith('?=')):
        return value
    try:
        return base64.b64decode(value[len('=?base64?'):-2], validate=True).decode('utf-8')
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return None


def select_era(headers, method, params):
    """Return the revision serving this request and validate its headers.

    :param headers: mapping with case-insensitive ``get``.
    :raise ProtocolError: on unsupported versions and header mismatches, with status 400.
    """
    header_version = headers.get('MCP-Protocol-Version')
    meta = params.get('_meta') if isinstance(params.get('_meta'), dict) else {}
    meta_version = meta.get(META_VERSION)
    if isinstance(meta_version, str) or header_version == MODERN_VERSION:
        return _validate_modern(headers, method, params, header_version, meta, meta_version)
    if header_version and header_version not in SUPPORTED_VERSIONS:
        raise _unsupported(header_version)
    if method == 'initialize':
        requested = params.get('protocolVersion')
        return requested if requested in LEGACY_VERSIONS else LEGACY_VERSIONS[0]
    # A client that omits the header predates it. Serve the oldest revision we speak.
    return header_version or LEGACY_VERSIONS[-1]


def _unsupported(requested):
    return ProtocolError(
        UNSUPPORTED_VERSION, 'Unsupported protocol version',
        data={'supported': list(SUPPORTED_VERSIONS), 'requested': requested},
    )


def _validate_modern(headers, method, params, header_version, meta, meta_version):
    if not isinstance(meta_version, str):
        raise ProtocolError(INVALID_PARAMS, 'Missing _meta field: %s' % META_VERSION)
    if meta_version not in SUPPORTED_VERSIONS:
        raise _unsupported(meta_version)
    if meta_version != MODERN_VERSION:
        return meta_version
    if not header_version:
        raise ProtocolError(HEADER_MISMATCH, 'Missing MCP-Protocol-Version header.')
    if header_version != meta_version:
        raise ProtocolError(HEADER_MISMATCH, 'MCP-Protocol-Version does not match _meta.')
    if method != 'server/discover' and not isinstance(meta.get(META_CAPABILITIES), dict):
        raise ProtocolError(INVALID_PARAMS, 'Missing _meta field: %s' % META_CAPABILITIES)
    sent_method = headers.get('Mcp-Method')
    if not sent_method:
        raise ProtocolError(HEADER_MISMATCH, 'Missing Mcp-Method header.')
    if sent_method != method:
        raise ProtocolError(HEADER_MISMATCH, 'Mcp-Method does not match the request body.')
    if method in NAMED_METHODS:
        expected = params.get('name') if method != 'resources/read' else params.get('uri')
        sent_name = headers.get('Mcp-Name')
        if not sent_name:
            raise ProtocolError(HEADER_MISMATCH, 'Missing Mcp-Name header.')
        if decode_header_value(sent_name) != expected:
            raise ProtocolError(HEADER_MISMATCH, 'Mcp-Name does not match the request body.')
    return meta_version
