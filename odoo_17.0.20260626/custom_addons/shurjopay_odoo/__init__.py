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
    """Ensure every existing shurjoPay provider has its dedicated journal linked.

    Without this, the provider would fall back to whatever generic 'bank' journal
    already exists on the company (see account_payment's `_compute_journal_id`),
    which mixes shurjoPay settlements with unrelated bank transactions. New
    providers created later (e.g. duplicated into another company/branch) are
    covered by `PaymentProvider.create()`'s own auto-provisioning override; this
    hook only needs to cover the provider(s) created by this module's own data file.
    """
    providers = env['payment.provider'].search([('code', '=', 'shurjopay')])
    providers._ensure_shurjopay_journal()


def uninstall_hook(env):
    """Uninstallation hook to reset shurjoPay provider"""
    reset_payment_provider(env, 'shurjopay')
