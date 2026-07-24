# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.1.6 (Installment/Investment permission split).

Before this version, ONE group (`group_installment_manager`, and its parent
`group_installment_user`) gated every manager/user action on BOTH the
installment-plan side AND the investment side. This release splits them into
two independent axes (Installment: User/Manager/Admin, Investment: User/
Manager/Admin) so an employee's access level can differ per side.

Every investment-specific `has_group()` check, ACL row, and view now checks
the NEW `group_investment_user`/`group_investment_manager` groups instead of
the old installment ones. Without this migration, every existing user who
relied on `group_installment_manager`/`group_installment_user` for investment
work would silently lose that access the moment this version installs.

Owner's explicit choice: auto-migrate so nobody is locked out — everyone
currently in Installment Manager/User also gets Investment Manager/User at
the same tier. Narrow specific people down afterward via Settings > Users.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})

    installment_manager = env.ref(
        'installment_management.group_installment_manager', raise_if_not_found=False)
    installment_user = env.ref(
        'installment_management.group_installment_user', raise_if_not_found=False)
    investment_manager = env.ref(
        'installment_management.group_investment_manager', raise_if_not_found=False)
    investment_user = env.ref(
        'installment_management.group_investment_user', raise_if_not_found=False)
    if not all([installment_manager, installment_user, investment_manager, investment_user]):
        _logger.warning(
            '19.0.2.1.6: could not resolve all installment/investment groups — skipping '
            'the permission-split migration. Assign Investment groups manually if needed.')
        return

    managers = installment_manager.user_ids
    if managers:
        managers.write({'group_ids': [(4, investment_manager.id)]})

    # Plain users (not already managers, who got Investment Manager — which
    # implies Investment User — above) get Investment User only.
    plain_users = installment_user.user_ids - managers
    if plain_users:
        plain_users.write({'group_ids': [(4, investment_user.id)]})

    _logger.info(
        '19.0.2.1.6: granted Investment Manager to %d existing Installment Manager(s) '
        'and Investment User to %d existing Installment User(s). Nobody\'s access changed '
        'today — narrow specific people down via Settings > Users if desired. Note: the '
        'Royalty Percent / Fixed Royalty Amount fields are now Investment ADMIN-only and '
        'nobody was auto-granted that tier — assign it explicitly to whoever should '
        'still see/edit those rates.',
        len(managers), len(plain_users),
    )
