# -*- coding: utf-8 -*-
"""Shared precision helpers for configurable commission/rate percentages.

Odoo's ``decimal.precision`` records control display and storage precision for
fields declared with ``digits='Commission Rate'``.  Business calculations and
validations must use the same precision; otherwise a value that is valid at
four decimal places can still be rounded or rejected by hard-coded two-decimal
logic.
"""

from odoo.tools import float_compare, float_round


RATE_PRECISION_NAME = 'Commission Rate'


def rate_precision(env):
    """Return the administrator-configured number of decimal places."""
    return env['decimal.precision'].precision_get(RATE_PRECISION_NAME)


def rate_round(env, value):
    """Round a percentage/rate using the configured Commission Rate precision."""
    return float_round(value or 0.0, precision_digits=rate_precision(env))


def rate_compare(env, value1, value2):
    """Compare two percentages/rates using the configured precision."""
    return float_compare(
        value1 or 0.0,
        value2 or 0.0,
        precision_digits=rate_precision(env),
    )
