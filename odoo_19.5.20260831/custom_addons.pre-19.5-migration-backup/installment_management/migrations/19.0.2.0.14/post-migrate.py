# -*- coding: utf-8 -*-
"""Post-migration script for 19.0.2.0.14.

Company commission deduction feature: re-run the accounting setup so every
company gets a Commission Retention Income account auto-provisioned, and the
system-wide deduction percent config parameter gets its 12.5 default.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    from odoo.addons.installment_management.hooks import _run_setup

    _logger.info("Running upgrade setup for installment_management 19.0.2.0.14...")
    env = api.Environment(cr, SUPERUSER_ID, {})
    _run_setup(env)
