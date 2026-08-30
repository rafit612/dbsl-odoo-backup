# -*- coding: utf-8 -*-
"""Default-grant the Confirm / Post Funding / Download rights (v19.0.2.1.58).

The owner's rule: "investment plan can be confirmed by investment user, by
default permission is given, then admin can remove it" — and the same for the
two batch-download rights.

Those two requirements fight each other in Odoo. A group listed in a tier's
implied_ids is granted automatically, but it also renders as a TICKED AND
DISABLED checkbox, so an admin can never take it away. So instead the groups
are standalone (removable) and this script hands them out once:

  1. to every user who already holds an Investment or Installment tier, so
     nobody has to be re-permissioned by hand after the upgrade, and
  2. to base.default_user_group — Odoo's own "new users start with this"
     template — so users created from tomorrow get them as well.

Guarded PER GROUP by its own ir.config_parameter. Without the guard, re-running
the upgrade would silently re-grant a right the admin had deliberately revoked,
which is the one outcome that would make the feature useless. Per group rather
than one shared flag so that adding a fifth default-granted right later still
gets rolled out instead of being swallowed by an already-set flag.

Note on the two Download rights: the checkbox alone grants nothing dangerous.
Both reports independently require a Sales/Investment Manager tier server-side,
so a plain salesman holding the checkbox still cannot pull the list.
"""

import logging

_logger = logging.getLogger(__name__)

FLAG_PREFIX = 'installment_management.default_granted.'

NEW_GROUPS = (
    'installment_management.group_feature_investment_confirm',
    'installment_management.group_feature_investment_post_funding',
    'installment_management.group_feature_export_commission_records',
    'installment_management.group_feature_export_investment_records',
)

TIERS = (
    'installment_management.group_investment_user',
    'installment_management.group_investment_manager',
    'installment_management.group_investment_admin',
    'installment_management.group_installment_user',
    'installment_management.group_installment_manager',
    'installment_management.group_installment_admin',
)


def migrate(cr, version):
    if not version:
        return

    from odoo import api, SUPERUSER_ID
    env = api.Environment(cr, SUPERUSER_ID, {})
    ICP = env['ir.config_parameter'].sudo()

    pending = []
    for xmlid in NEW_GROUPS:
        flag = FLAG_PREFIX + xmlid.split('.')[-1]
        if ICP.get_param(flag):
            _logger.info('%s was already default-granted once — not re-granting '
                         '(an admin may have revoked it on purpose).', xmlid)
            continue
        group = env.ref(xmlid, raise_if_not_found=False)
        if not group:
            _logger.warning('Group %s not found; skipped.', xmlid)
            continue
        pending.append((flag, group))

    if not pending:
        return

    groups = env['res.groups'].browse([g.id for _flag, g in pending])

    # 1. everyone who already holds a tier
    tier_ids = [env.ref(x).id for x in TIERS if env.ref(x, raise_if_not_found=False)]
    users = env['res.users'].sudo().search([('group_ids', 'in', tier_ids)])
    granted = 0
    for user in users:
        missing = groups - user.group_ids
        if missing:
            user.sudo().write({'group_ids': [(4, gid) for gid in missing.ids]})
            granted += 1

    # 2. the template new users are created from
    default_group = env.ref('base.default_user_group', raise_if_not_found=False)
    if default_group:
        default_group.sudo().write({'implied_ids': [(4, gid) for gid in groups.ids]})

    for flag, _group in pending:
        ICP.set_param(flag, '1')

    _logger.info(
        'Default-granted %s to %s of %s tier holders; added to '
        'base.default_user_group: %s',
        groups.mapped('name'), granted, len(users), bool(default_group),
    )
