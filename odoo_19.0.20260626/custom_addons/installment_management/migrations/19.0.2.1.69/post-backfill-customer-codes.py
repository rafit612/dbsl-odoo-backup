# -*- coding: utf-8 -*-
"""Give every existing contact a Customer ID (v19.0.2.1.69).

New contacts get one on create. Without this, every contact that already
existed would stay blank forever, and "search the investor by their Customer
ID" would only work for people added after the upgrade — which is not a
feature anybody could rely on.

Scope, deliberately narrow:
  * only ``type = 'contact'`` — an invoice/delivery address under a company is
    not a customer in its own right;
  * never overwrites a code that is already set;
  * skips employees' work contacts, which are staff records, not customers,
    and already carry a legacy Agent Code of their own.

Codes are issued through the same sequence the create() hook uses, so the
numbering continues rather than restarting.
"""

import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    from odoo import api, SUPERUSER_ID
    env = api.Environment(cr, SUPERUSER_ID, {})

    employee_partner_ids = set(
        env['hr.employee'].sudo().with_context(active_test=False)
        .search([('work_contact_id', '!=', False)]).mapped('work_contact_id').ids
    )

    partners = env['res.partner'].sudo().with_context(active_test=False).search([
        ('customer_code', '=', False),
        ('type', '=', 'contact'),
    ], order='id')
    targets = partners.filtered(lambda p: p.id not in employee_partner_ids)

    Sequence = env['ir.sequence'].sudo()
    issued = 0
    for partner in targets:
        code = Sequence.next_by_code('res.partner.customer.code')
        if not code:
            _logger.warning('Customer ID sequence missing; stopped after %s.', issued)
            break
        # Written in SQL: res.partner.write() would fire trackings and computes
        # across every contact in the database for a field that is pure
        # reference data.
        cr.execute("UPDATE res_partner SET customer_code = %s WHERE id = %s",
                   (code, partner.id))
        issued += 1

    _logger.info('Customer IDs issued to %s contact(s); %s employee contact(s) '
                 'deliberately skipped.', issued, len(partners) - len(targets))
