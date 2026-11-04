"""Rules with no setting to switch them off. No Odoo imports, so they stay easy to test."""

# Never exposed, whatever an administrator configures. Dotted entries also cover their children.
BLOCKED_MODELS = (
    'ir',
    'auth.oauth.provider',
    'auth.passkey',
    'auth.totp',
    'auth_totp',
    'bus',
    'fetchmail.server',
    'iap',
    'mail.ice.server',
    'mail.mail',
    'mail.template',
    'payment.provider',
    'payment.token',
    'res.device',
    'res.groups',
    'res.users.apikeys',
    'res.users.log',
    'sms',
    'website',
    'dotbd.mcp',
    'base',
)

# Readable if an administrator exposes them, but never changed: 'res.users.role' alone sets a user's groups.
READ_ONLY_MODELS = ('res.users',)

# Aggregates that return one value per record could pull a whole table past the record limit.
ALLOWED_AGGREGATORS = {'count', 'count_distinct', 'sum', 'avg', 'min', 'max', 'bool_and', 'bool_or', 'sum_currency'}

# What each operation needs from a user's AI access level. See res.users._mcp_level.
LEVEL_RANK = {'none': 0, 'read': 1, 'write': 2, 'full': 3}
OPERATION_NEEDS = {'read': 1, 'create': 2, 'write': 2, 'method': 2, 'unlink': 3}

# Field names ending in one of these hold a credential, unless an admin allow-lists the field.
SENSITIVE_LAST_SEGMENTS = {
    'password', 'passwd', 'pass', 'passphrase', 'secret', 'apikey', 'token', 'totp', 'pin', 'otp', 'salt',
    'hmac', 'crypt', 'hash', 'credential', 'credentials',
}
SENSITIVE_SEQUENCES = (
    ('api', 'key'), ('private', 'key'), ('secret', 'key'), ('access', 'key'), ('totp', 'secret'), ('auth', 'key'),
    ('hmac', 'key'), ('signature', 'key'), ('signing', 'key'), ('transaction', 'key'), ('shared', 'key'),
    ('encryption', 'key'), ('license', 'key'), ('ssh', 'key'),
)
NOT_CREDENTIAL_PREFIXES = {'is', 'has', 'can', 'show', 'use'}

# Domain operators with a sub-domain could reach fields the path check cannot see.
BLOCKED_DOMAIN_OPERATORS = {'any', 'not any', 'any!', 'not any!'}

NOISE_FIELD_PREFIXES = ('message_', 'activity_', 'website_message_', 'rating_', '__')
NOISE_FIELDS = {'create_uid', 'create_date', 'write_uid', 'write_date', 'access_token', 'access_url', 'access_warning'}
ESSENTIAL_FIELDS = ('id', 'display_name', 'name', 'active')
TYPE_SCORES = {
    'char': 200, 'boolean': 170, 'selection': 180, 'integer': 150, 'float': 150, 'monetary': 170,
    'date': 160, 'datetime': 160, 'many2one': 140, 'text': 80,
}
BUSINESS_WORDS = ('state', 'status', 'stage', 'amount', 'total', 'date', 'partner', 'email', 'phone', 'ref', 'number', 'code')


def is_model_blocked(model_name):
    return any(model_name == entry or model_name.startswith(entry + '.') for entry in BLOCKED_MODELS)


def is_model_read_only(model_name):
    return model_name in READ_ONLY_MODELS


def is_sensitive_field(field_name):
    segments = field_name.lower().split('_')
    if segments[-1] in ('id', 'ids', 'date', 'expiry') or segments[0] in NOT_CREDENTIAL_PREFIXES:
        return False
    for sequence in SENSITIVE_SEQUENCES:
        width = len(sequence)
        if any(tuple(segments[i:i + width]) == sequence for i in range(len(segments) - width + 1)):
            return True
    return segments[-1] in SENSITIVE_LAST_SEGMENTS


def score_field(name, info):
    """Rank a field for the default read. 0 means leave it out."""
    if name in ESSENTIAL_FIELDS:
        return 1000
    if name in NOISE_FIELDS or name.startswith(NOISE_FIELD_PREFIXES) or is_sensitive_field(name):
        return 0
    field_type = info.get('type')
    if field_type not in TYPE_SCORES:
        return 0
    score = TYPE_SCORES[field_type]
    if info.get('required'):
        score += 400
    if info.get('store', True):
        score += 60
    else:
        return min(score, 30)
    if any(word in name for word in BUSINESS_WORDS):
        score += 60
    return score


def smart_fields(fields_info, limit=15):
    scored = sorted(
        ((score_field(name, info), name) for name, info in fields_info.items()),
        key=lambda item: (-item[0], item[1]),
    )
    chosen = [name for score, name in scored[:limit] if score > 0]
    for name in ESSENTIAL_FIELDS:
        if name in fields_info and name not in chosen:
            chosen.append(name)
    return chosen
