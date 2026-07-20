# -*- coding: utf-8 -*-
"""Post-migration script for 19.0.2.0.3.

Auto-fills investment funding and royalty accounting settings introduced for
the real estate investment workflow.
"""
import logging

from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    from odoo.addons.installment_management.hooks import _setup_investment_accounting_defaults

    _logger.info("Running investment accounting default setup for 19.0.2.0.3...")
    env = api.Environment(cr, SUPERUSER_ID, {})
    for company in env['res.company'].search([]):
        company_env = env(context=dict(env.context, allowed_company_ids=[company.id]))
        _setup_investment_accounting_defaults(company_env)
