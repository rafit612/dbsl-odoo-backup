# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.1.8: zero-configuration accounting setup."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    from odoo.addons.installment_management.hooks import _run_setup
    _run_setup(env)
    _logger.info(
        '19.0.2.1.8: accounting journals, accounts and settings were created/repaired; '
        'valid manual selections were preserved.')
