# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.0.28 (Investor Royalty Withdraw).

Re-runs the accounting setup so every company gets the Investor Royalty
Payable account auto-provisioned. Royalty payments posted BEFORE this
version paid cash directly (Cr bank) and are left untouched — only new
postings accrue to the investor balance.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    from odoo.addons.installment_management.hooks import _run_setup

    _logger.info("Running upgrade setup for installment_management 19.0.2.0.28...")
    env = api.Environment(cr, SUPERUSER_ID, {})
    _run_setup(env)
