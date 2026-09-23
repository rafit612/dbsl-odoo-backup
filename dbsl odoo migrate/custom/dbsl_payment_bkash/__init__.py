from . import models
from . import controllers
from . import bkash

from odoo.addons.payment import setup_provider, reset_payment_provider
import logging

_logger = logging.getLogger(__name__)


def post_init_hook(env):
    """Post-installation hook to setup bKash payment provider."""
    setup_provider(env, 'bkash')
    _setup_bkash_journal(env)


def _setup_bkash_journal(env):
    """Create bKash journal and account automatically."""
    try:
        # Get the company
        company = env.company

        # Check if Bkash account already exists
        account = env['account.account'].search([
            ('code', '=', '101002'),
            ('company_id', '=', company.id)
        ], limit=1)

        if not account:
            # Find the Bank and Cash account type
            account_type = env.ref('account.data_account_type_liquidity', raise_if_not_found=False)
            if not account_type:
                account_type = env['account.account.type'].search([('type', '=', 'liquidity')], limit=1)

            # Create Bkash account
            account = env['account.account'].create({
                'name': 'Bkash',
                'code': '101002',
                'account_type': 'asset_cash',
                'company_id': company.id,
            })
            _logger.info("Created Bkash account: 101002 Bkash")

        # Check if Bkash journal already exists
        journal = env['account.journal'].search([
            ('code', '=', 'BNK1'),
            ('company_id', '=', company.id)
        ], limit=1)

        if not journal:
            # Create Bkash journal
            journal = env['account.journal'].create({
                'name': 'Bkash',
                'code': 'BNK1',
                'type': 'bank',
                'company_id': company.id,
                'default_account_id': account.id,
            })
            _logger.info("Created Bkash journal: BNK1")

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
                # Get or create inbound payment method
                inbound_method = env.ref('account.account_payment_method_manual_in', raise_if_not_found=False)
                if inbound_method:
                    env['account.payment.method.line'].create({
                        'journal_id': journal.id,
                        'payment_method_id': inbound_method.id,
                    })

            if not journal.outbound_payment_method_line_ids:
                # Get or create outbound payment method
                outbound_method = env.ref('account.account_payment_method_manual_out', raise_if_not_found=False)
                if outbound_method:
                    env['account.payment.method.line'].create({
                        'journal_id': journal.id,
                        'payment_method_id': outbound_method.id,
                    })

        _logger.info("Bkash journal and account setup completed successfully")

    except Exception as e:
        _logger.warning(f"Could not auto-configure Bkash journal: {e}")


def uninstall_hook(env):
    """Pre-uninstall hook to reset bKash payment provider."""
    reset_payment_provider(env, 'bkash')