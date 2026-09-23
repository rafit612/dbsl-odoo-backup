"""shurjoPay Payment Gateway Integration for Odoo"""

from . import models
from . import controllers

from odoo.addons.payment import setup_provider, reset_payment_provider
import logging

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """Post-installation hook to setup shurjoPay provider"""
    setup_provider(env, 'shurjopay')
    _setup_shurjopay_journal(env)


def _setup_shurjopay_journal(env):
    """Create shurjoPay journal and account automatically."""
    try:
        company = env.company

        # Check if shurjoPay account already exists
        # Odoo 20 made account.account multi-company: company_id became
        # the many2many company_ids.
        account = env['account.account'].search([
            ('code', '=', '101004'),
            ('company_ids', 'in', company.id)
        ], limit=1)

        if not account:
            # Create shurjoPay account
            account = env['account.account'].create({
                'name': 'shurjoPay',
                'code': '101004',
                'account_type': 'asset_cash',
                'company_ids': [(6, 0, [company.id])],
            })
            _logger.info("Created shurjoPay account: 101004 shurjoPay")

        # Check if shurjoPay journal already exists
        journal = env['account.journal'].search([
            ('code', '=', 'BNK3'),
            ('company_id', '=', company.id)
        ], limit=1)

        if not journal:
            # Create shurjoPay journal
            journal = env['account.journal'].create({
                'name': 'shurjoPay',
                'code': 'BNK3',
                'type': 'bank',
                'company_id': company.id,
                'default_account_id': account.id,
            })
            _logger.info("Created shurjoPay journal: BNK3")

        _logger.info("shurjoPay journal and account setup completed successfully")

    except Exception as e:
        _logger.warning(f"Could not auto-configure shurjoPay journal: {e}")


def uninstall_hook(env):
    """Uninstallation hook to reset shurjoPay provider"""
    reset_payment_provider(env, 'shurjopay')
