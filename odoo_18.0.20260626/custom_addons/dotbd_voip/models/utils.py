# -*- coding: utf-8 -*-
import re
import unicodedata

# Numbers are matched on their trailing digits so that "+880 1711-000000",
# "01711000000" and "8801711000000" all find the same contact. Eight digits
# is long enough to avoid false hits and short enough to survive any
# country/trunk prefix a PBX or desk phone adds or strips.
MATCH_DIGITS = 8


class AiProvidersCoolingDown(Exception):
    """A transient AI provider limit with the next time a retry can run."""

    def __init__(self, retry_at):
        self.retry_at = retry_at
        super().__init__('AI speech providers are temporarily resting; the job was rescheduled.')


def translated_company_name(company, language='en_US'):
    """Get the company name in an installed language, falling back safely."""
    company.ensure_one()
    lang = company.env['res.lang'].sudo().search([
        ('code', '=', language), ('active', '=', True),
    ], limit=1)
    return company.with_context(lang=lang.code).name if lang else company.name


def clean_number(number):
    """Keep the characters a dial string may contain: digits, '+', '*', '#'."""
    return re.sub(r'[^0-9+*#]', '', number or '')


def normalize_external_transfer_number(number):
    """Normalize an administrator-approved PSTN destination for Asterisk."""
    value = re.sub(r'[\s().-]', '', str(number or ''))
    if not re.fullmatch(r'\+?[0-9]{6,20}', value):
        return ''
    return value


def external_transfer_numbers(value):
    """Parse a newline/comma separated list of approved external destinations."""
    result = []
    for raw in re.split(r'[\n,;]+', value or ''):
        number = normalize_external_transfer_number(raw.strip())
        if number and number not in result:
            result.append(number)
    return result


def digits_only(number):
    return re.sub(r'\D', '', number or '')


def number_tail(number):
    digits = digits_only(number)
    return digits[-MATCH_DIGITS:] if len(digits) >= MATCH_DIGITS else digits


def numbers_match(first, second):
    a, b = number_tail(first), number_tail(second)
    return bool(a) and a == b


T9_KEYS = {letter: digit for digit, letters in {
    '2': 'abc', '3': 'def', '4': 'ghi', '5': 'jkl',
    '6': 'mno', '7': 'pqrs', '8': 'tuv', '9': 'wxyz',
}.items() for letter in letters}


def t9_encode(name):
    """Keypad digits of a name, one word per space-prefixed group, so that
    " 5646" finds "John Smith" (" 5646 76484") at the start of any word."""
    text = unicodedata.normalize('NFKD', name or '').encode('ascii', 'ignore').decode().casefold()
    words = re.findall(r'[a-z0-9]+', text)
    encoded = [''.join(T9_KEYS.get(char, char) for char in word) for word in words]
    return ''.join(' ' + word for word in encoded if word)


# Vapi (and other APIs behind Cloudflare) answer 403 "error code: 1010" to
# Python's default "Python-urllib" User-Agent, which looks like a refused key.
HTTP_USER_AGENT = 'Odoo-dotbd_voip/20.0'


def api_request(url, headers=None, data=None, method=None):
    """urllib Request that always carries a real User-Agent."""
    from urllib.request import Request
    headers = {'User-Agent': HTTP_USER_AGENT, **(headers or {})}
    return Request(url, data=data, headers=headers, method=method)


class Domain(list):
    """Odoo 18 stand-in for ``odoo.fields.Domain`` (Odoo 19+): a plain domain
    list that also combines with ``|`` and ``&``."""

    def __init__(self, *args):
        if len(args) == 3:
            super().__init__([tuple(args)])
        elif args:
            super().__init__(args[0])
        else:
            super().__init__()

    def __or__(self, other):
        from odoo.osv import expression
        return Domain(expression.OR([list(self), list(other)]))

    def __and__(self, other):
        from odoo.osv import expression
        return Domain(expression.AND([list(self), list(other)]))


Domain.FALSE = Domain([(0, '=', 1)])
Domain.TRUE = Domain([(1, '=', 1)])
