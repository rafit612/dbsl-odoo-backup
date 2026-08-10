# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.1.16: rename display labels only.

'Commission Deduction' / 'Commission Retention Income' -> 'Agency Deduction' /
'Agency Retention Income' everywhere in the UI (field labels, help text,
error messages, invoice line text). The underlying field names and
config_parameter keys are UNCHANGED (commission_deduction_percent,
commission_retention_income_account_id) — only the account.account record's
own `name` is a real stored value that needs an explicit rename here, since
the code only creates/keeps existing accounts, it never renames one that
already exists.

No money, calculation, or configuration value changes — purely a label/name
update. Also (re-)provisions the new Special Bonus report action so the
existing wizard can find it if this module was ever partially upgraded.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})

    Account = env['account.account']
    accounts = Account.search([('name', '=', 'Commission Retention Income')])
    if accounts:
        accounts.write({'name': 'Agency Retention Income'})
        _logger.info(
            '19.0.2.1.16: renamed %d account(s) "Commission Retention Income" -> '
            '"Agency Retention Income".', len(accounts))

    from odoo.addons.installment_management.hooks import _run_setup
    _run_setup(env)
    _logger.info(
        '19.0.2.1.16: Agency Deduction / Agency Retention Income renamed '
        'everywhere in the UI (display labels only, no config/money change). '
        'Special Bonus dedicated menus + PDF/Excel report wizard added.')
