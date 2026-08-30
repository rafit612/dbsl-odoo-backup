# -*- coding: utf-8 -*-
"""Default-grant "Customer: Edit" to plain Users (v19.0.2.1.74).

Owner: "salesman also can do it — give that permission, or add permission to
create contact / edit. Also individual contact. By default it will be on for
salesman / normal user."

Manager and Admin already inherit this right through their tier. Plain Users
did not have it at all, so a salesperson could not create or correct a customer
record — which they need in order to fetch a Customer ID and link it to their
own plans.

Granted the same way as Confirm / Post Funding in v58, and for the same reason:
the right must be ON by default yet still REMOVABLE per user. A group listed in
a tier's implied_ids is granted automatically but renders ticked-and-disabled,
so it could never be taken away again. Instead the group stays standalone and
this script hands it out once:

  1. to every user who already holds an Investment or Installment tier, and
  2. to base.default_user_group, so users created from now on start with it.

Guarded by its own one-shot flag, so re-running an upgrade never re-grants a
right an administrator deliberately revoked.

Scope note: this is not a licence to edit anybody. The record rule
"Customer: Investment User - No Write on Existing Customers" still stops a plain
User from writing to a contact that already has an investment or installment
plan — they can create new customers and correct ones that have not transacted
yet, and nothing more.
"""

import logging

_logger = logging.getLogger(__name__)

FLAG = 'installment_management.default_granted.group_feature_customer_edit'
GROUP = 'installment_management.group_feature_customer_edit'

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

    if ICP.get_param(FLAG):
        _logger.info('Customer: Edit was already default-granted once — not re-granting.')
        return

    group = env.ref(GROUP, raise_if_not_found=False)
    if not group:
        _logger.warning('%s not found; skipped.', GROUP)
        return

    tier_ids = [env.ref(t).id for t in TIERS if env.ref(t, raise_if_not_found=False)]
    users = env['res.users'].sudo().search([('group_ids', 'in', tier_ids)])
    granted = 0
    for user in users:
        if group not in user.group_ids:
            user.sudo().write({'group_ids': [(4, group.id)]})
            granted += 1

    default_group = env.ref('base.default_user_group', raise_if_not_found=False)
    if default_group:
        default_group.sudo().write({'implied_ids': [(4, group.id)]})

    ICP.set_param(FLAG, '1')
    _logger.info('Granted "Customer: Edit" to %s of %s tier holders; added to '
                 'base.default_user_group: %s', granted, len(users), bool(default_group))
