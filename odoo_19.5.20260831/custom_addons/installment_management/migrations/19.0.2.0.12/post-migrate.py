# -*- coding: utf-8 -*-
"""Post-migration script for 19.0.2.0.12.

Investment commission phase: the funding/royalty account fallbacks were
replaced by strict configuration errors, so re-run the accounting setup to
make sure every company has the Investment Liability / Royalty Expense
accounts and the receipt/royalty journals configured. Also ensures the new
INVEST payment type and commission structure snapshots work out of the box.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    from odoo.addons.installment_management.hooks import _run_setup

    _logger.info("Running upgrade setup for installment_management 19.0.2.0.12...")
    env = api.Environment(cr, SUPERUSER_ID, {})
    _run_setup(env)
