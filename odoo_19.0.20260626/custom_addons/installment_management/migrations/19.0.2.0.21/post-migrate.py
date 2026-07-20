# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.0.21 (Employee Balance Adjustments).

Re-runs the accounting setup so every company gets the new Balance Adjustment
journal (EBADJ) and the three supporting accounts (Employee Adjustment
Expense, Employee Advances, Employee Balance Clearing) auto-provisioned.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    from odoo.addons.installment_management.hooks import _run_setup

    _logger.info("Running upgrade setup for installment_management 19.0.2.0.21...")
    env = api.Environment(cr, SUPERUSER_ID, {})
    _run_setup(env)
