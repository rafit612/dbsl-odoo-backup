# -*- coding: utf-8 -*-
"""Post-migration script for 19.0.2.0.1

Replaces the former (unsupported) ``post_upgrade_hook`` manifest key:
re-runs the idempotent environment setup so upgraded databases pick up
journals, accounts, payment methods, cron alignment and data fixes.
"""
import logging

from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    from odoo.addons.installment_management.hooks import _run_setup

    _logger.info("Running upgrade setup for installment_management 19.0.2.0.1...")
    env = api.Environment(cr, SUPERUSER_ID, {})
    _run_setup(env)
