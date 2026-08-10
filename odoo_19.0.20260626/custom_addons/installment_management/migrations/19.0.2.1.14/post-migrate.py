# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.1.14: Administration Account.

New 6th bucket in the investment funding split (Company + Agency +
Administration + Commission + In-charge + SB = 100), and a new uniform
Administration Deduction on commission payouts (installment AND investment),
same mechanism as the existing Company Commission Deduction. Both new
percent fields default to 0 on every existing project/product/system
setting, so no existing funded investment or paid commission changes value —
Administration only applies where an admin explicitly configures a % going
forward. Re-runs the accounting bootstrap to auto-provision the new
Administration Payable and Administration Retention Income accounts.
"""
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
        '19.0.2.1.14: Administration Payable and Administration Retention Income '
        'accounts were created/repaired. Administration % defaults to 0 everywhere '
        '(no retroactive change to existing splits/commissions) until an admin '
        'configures a project/product/system value.')
