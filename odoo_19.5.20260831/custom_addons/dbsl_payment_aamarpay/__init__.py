"""aamarPay Payment Gateway Integration for Odoo"""

from . import models
from . import controllers

from odoo.addons.payment import setup_provider, reset_payment_provider
import logging

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """Post-installation hook to setup aamarPay provider"""
    setup_provider(env, 'aamarpay')
    _setup_aamarpay_journal(env)


def _setup_aamarpay_journal(env):
    """Create aamarPay journal and account automatically."""
    try:
        # Get the company
        company = env.company

        # Check if aamarPay account already exists
        account = env['account.account'].search([
            ('code', '=', '101003'),
            ('company_id', '=', company.id)
        ], limit=1)

        if not account:
            # Create aamarPay account
            account = env['account.account'].create({
                'name': 'aamarPay',
                'code': '101003',
                'account_type': 'asset_cash',
                'company_id': company.id,
            })
            _logger.info("Created aamarPay account: 101003 aamarPay")

        # Check if aamarPay journal already exists
        journal = env['account.journal'].search([
            ('code', '=', 'BNK2'),
            ('company_id', '=', company.id)
        ], limit=1)

        if not journal:
            # Create aamarPay journal
            journal = env['account.journal'].create({
                'name': 'aamarPay',
                'code': 'BNK2',
                'type': 'bank',
                'company_id': company.id,
                'default_account_id': account.id,
            })
            _logger.info("Created aamarPay journal: BNK2")

        # Set outstanding accounts if not already set
        if journal:
            # Set outstanding payment accounts
            if not journal.company_id.account_journal_payment_debit_account_id:
                journal.company_id.write({
                    'account_journal_payment_debit_account_id': account.id,
                })
                _logger.info("Set company default debit account for payments")

            if not journal.company_id.account_journal_payment_credit_account_id:
                journal.company_id.write({
                    'account_journal_payment_credit_account_id': account.id,
                })
                _logger.info("Set company default credit account for payments")

            # Set payment method lines if not already set
            if not journal.inbound_payment_method_line_ids:
                # Get inbound payment method
                inbound_method = env.ref('account.account_payment_method_manual_in', raise_if_not_found=False)
                if inbound_method:
                    env['account.payment.method.line'].create({
                        'journal_id': journal.id,
                        'payment_method_id': inbound_method.id,
                    })

            if not journal.outbound_payment_method_line_ids:
                # Get outbound payment method
                outbound_method = env.ref('account.account_payment_method_manual_out', raise_if_not_found=False)
                if outbound_method:
                    env['account.payment.method.line'].create({
                        'journal_id': journal.id,
                        'payment_method_id': outbound_method.id,
                    })

        _logger.info("aamarPay journal and account setup completed successfully")

    except Exception as e:
        _logger.warning(f"Could not auto-configure aamarPay journal: {e}")


def uninstall_hook(env):
    """Uninstallation hook to reset aamarPay provider"""
    reset_payment_provider(env, 'aamarpay')
