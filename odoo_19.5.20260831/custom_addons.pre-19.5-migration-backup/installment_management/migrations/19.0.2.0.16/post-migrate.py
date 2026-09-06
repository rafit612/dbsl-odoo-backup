# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.0.16 (In-charge Commission feature).

No new accounts/journals are needed — in-charge commissions ride the existing
commission.record → withdrawal → invoice accounting flow. Re-run setup anyway
so any missing defaults from earlier versions are provisioned.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    from odoo.addons.installment_management.hooks import _run_setup

    _logger.info("Running upgrade setup for installment_management 19.0.2.0.16...")
    env = api.Environment(cr, SUPERUSER_ID, {})
    _run_setup(env)
