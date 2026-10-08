# -*- coding: utf-8 -*-
import re
import unicodedata

from odoo.osv import expression


class Domain(list):
    """Odoo 18 has no odoo.fields.Domain: this list-based stand-in keeps the
    19/20 code shape (Domain(f, op, v), |, &, Domain.FALSE, is_false()) and is
    a plain domain list that search() accepts."""

    def __init__(self, *args):
        if len(args) == 3:
            super().__init__([tuple(args)])
        else:
            super().__init__(*args)

    def __or__(self, other):
        return Domain(expression.OR([list(self), list(other)]))

    def __and__(self, other):
        return Domain(expression.AND([list(self), list(other)]))

    def is_false(self):
        return list(self) == list(expression.FALSE_DOMAIN)


Domain.FALSE = Domain(list(expression.FALSE_DOMAIN))

# Numbers are matched on their trailing digits so that "+880 1711-000000",
# "01711000000" and "8801711000000" all find the same contact. Eight digits
# is long enough to avoid false hits and short enough to survive any
# country/trunk prefix a PBX or desk phone adds or strips.
MATCH_DIGITS = 8


def clean_number(number):
    """Keep the characters a dial string may contain: digits, '+', '*', '#'."""
    return re.sub(r'[^0-9+*#]', '', number or '')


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
