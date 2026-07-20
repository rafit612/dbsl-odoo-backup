# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.0.18 (owner follow-up feedback after Maryland2 QA).

No data backfill needed:
- The in-charge group-total constraint is enforced going forward on
  create/write; it deliberately does NOT retroactively touch existing rows
  (a pre-existing 90%/110% total on an already-confirmed record is left
  alone — re-saving those lines will now be blocked until fixed).
- referrer_employee_id is required only via the form (UI) and at
  action_confirm; no DB-level NOT NULL was added, so no backfill is needed.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})

    # Flag any pre-existing in-charge line groups that don't total 100 so
    # the admin can find and fix them (the new constraint blocks future
    # edits, but doesn't touch data it didn't write).
    for model_name, parent_field in (
        ('investment.incharge.line', 'record_id'),
        ('installment.plan.incharge.line', 'plan_id'),
        ('project.incharge.line', 'project_id'),
    ):
        Model = env[model_name].sudo()
        lines = Model.search([])
        seen = set()
        bad_parents = []
        for line in lines:
            parent = line[parent_field]
            if not parent or parent.id in seen:
                continue
            seen.add(parent.id)
            siblings = lines.filtered(lambda l: l[parent_field].id == parent.id)
            total = sum(siblings.mapped('share_percent'))
            if abs(total - 100.0) > 0.01:
                bad_parents.append('%s (%.2f%%)' % (parent.display_name, total))
        if bad_parents:
            _logger.warning(
                '%s: %d existing record(s) have in-charge shares that do not total 100%%: %s',
                model_name, len(bad_parents), ', '.join(bad_parents),
            )
