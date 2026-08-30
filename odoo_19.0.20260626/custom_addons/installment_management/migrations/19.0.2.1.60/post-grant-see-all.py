# -*- coding: utf-8 -*-
"""Grant "Investment Plans: See All Records" to Managers/Admins (v19.0.2.1.60).

New behaviour: an investment USER now sees only the plans they own or created,
which is what the owner asked for ("by default it is off, so he will not see
others' investment plan records").

Managers and Administrators can see everything today, and that must not change
underneath them, so they are granted the new right once here. Plain Users are
deliberately NOT granted it — for them the restriction is the new default, and
an admin ticks the box per user when someone should see everything.

Also backfills `user_id` (Salesperson) on any existing investment plan from its
creator, so nothing becomes invisible to everyone the moment the rules apply.

Guarded by its own one-shot flag, so re-upgrading never re-grants a right an
admin deliberately revoked.
"""

import logging

_logger = logging.getLogger(__name__)

FLAG = 'installment_management.default_granted.group_feature_investment_see_all'
GROUP = 'installment_management.group_feature_investment_see_all'

MANAGER_TIERS = (
    'installment_management.group_investment_manager',
    'installment_management.group_investment_admin',
    'installment_management.group_installment_manager',
    'installment_management.group_installment_admin',
)


def migrate(cr, version):
    if not version:
        return

    from odoo import api, SUPERUSER_ID
    env = api.Environment(cr, SUPERUSER_ID, {})

    # Backfill the new Salesperson field from the creator. Done in SQL because
    # it must run before any rule is evaluated and it touches every row.
    cr.execute("""
        UPDATE investment_record
           SET user_id = create_uid
         WHERE user_id IS NULL AND create_uid IS NOT NULL
    """)
    _logger.info('Backfilled Salesperson on %s investment plan(s).', cr.rowcount)

    ICP = env['ir.config_parameter'].sudo()
    if ICP.get_param(FLAG):
        _logger.info('See-All was already granted once — not re-granting.')
        return

    group = env.ref(GROUP, raise_if_not_found=False)
    if not group:
        _logger.warning('%s not found; skipped.', GROUP)
        return

    tier_ids = [env.ref(t).id for t in MANAGER_TIERS
                if env.ref(t, raise_if_not_found=False)]
    managers = env['res.users'].sudo().search([('group_ids', 'in', tier_ids)])
    granted = 0
    for user in managers:
        if group not in user.group_ids:
            user.sudo().write({'group_ids': [(4, group.id)]})
            granted += 1

    ICP.set_param(FLAG, '1')
    _logger.info('Granted "See All Records" to %s of %s manager/admin users; '
                 'plain Users are restricted to their own plans by design.',
                 granted, len(managers))
