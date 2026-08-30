# -*- coding: utf-8 -*-
"""Grant the new per-feature groups to everyone who already had the access.

Why this exists: v19.0.2.1.56 lowered the base User tiers on
investment.record / installment.plan from read+write+create down to
read-only, and moved write/create into the new
group_feature_investment_* / group_feature_installment_* groups. Odoo ACLs
are additive, so that is the only way to make "read-only" possible at all.

Without this script, every existing plain salesman would silently lose the
ability to create or edit a plan the moment the module upgraded — a
production outage disguised as a permission change. So on upgrade we grant
the new capability groups to exactly the users who could already do these
things, leaving their real-world access identical. An administrator can
then remove the groups from whoever should be read-only.

Managers/Admins need nothing here: the tiers imply the capability groups
directly (see security/installment_feature_groups.xml).
"""

import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    from odoo import api, SUPERUSER_ID
    env = api.Environment(cr, SUPERUSER_ID, {})

    def _ref(xmlid):
        try:
            return env.ref('installment_management.%s' % xmlid)
        except ValueError:
            _logger.warning('Feature group %s not found - skipped', xmlid)
            return env['res.groups']

    pairs = [
        # (existing tier that used to imply write/create, capability to grant)
        ('group_investment_user', 'group_feature_investment_create'),
        ('group_installment_user', 'group_feature_installment_create'),
        # The in-charge / SB line models were also lowered to read-only for
        # the base tiers, so preserve those writers too.
        ('group_investment_user', 'group_feature_incharge_write'),
        ('group_installment_user', 'group_feature_incharge_write'),
        ('group_investment_user', 'group_feature_sb_write'),
        ('group_installment_user', 'group_feature_sb_write'),
    ]
    for tier_xmlid, feature_xmlid in pairs:
        tier = _ref(tier_xmlid)
        feature = _ref(feature_xmlid)
        if not tier or not feature:
            continue
        # Users who hold the tier directly or via implication.
        users = env['res.users'].search([('group_ids', 'in', tier.ids)])
        if not users:
            continue
        feature.sudo().write({'user_ids': [(4, u.id) for u in users]})
        _logger.info(
            'Granted %s to %s existing user(s) of %s so their access is unchanged',
            feature_xmlid, len(users), tier_xmlid)
