# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.1.18: flag duplicate hierarchy_level job
positions for the admin to fix.

This release adds hierarchy-level-gap commission stacking (see
mlm.commission.engine's "HIERARCHY LEVEL-GAP STACKING" section): whenever a
designation between two directly-linked employees in a sale's referral chain
has nobody occupying that exact rank, its commission is folded onto the
senior party who bridges the gap — but only when ``hr.job.hierarchy_level``
resolves the skipped rank to EXACTLY ONE designation. Existing data may
already have several job positions sharing the same level (e.g. "Chairman"
and "Company" both at level 1) — those levels are silently left unresolved
(never guessed) rather than breaking anything, but the admin should know
about them since fixing the numbers is what makes the new feature actually
useful.

The new ``hr.job._check_hierarchy_level_unique`` constraint only fires going
forward (on create/write of the touched record) — it deliberately never
retroactively blocks existing duplicate data, so this migration cannot fail
the upgrade. It only creates a To-Do activity on every duplicate job
position, assigned to an Investment Admin, so the conflict is visible in the
normal Odoo UI (Activities) rather than only in server logs.
"""
import logging
from collections import defaultdict

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})

    Job = env['hr.job'].sudo()
    jobs = Job.search([('hierarchy_level', '!=', 0)])
    groups = defaultdict(lambda: Job.browse())
    for job in jobs:
        groups[(job.hierarchy_level, job.company_id.id)] |= job

    duplicate_groups = {key: group for key, group in groups.items() if len(group) > 1}
    if not duplicate_groups:
        _logger.info('19.0.2.1.18: no duplicate hierarchy_level job positions found — '
                     'hierarchy-level-gap commission stacking can resolve every level.')
        return

    admin_user = env.ref('base.user_admin', raise_if_not_found=False) or env.user
    activity_type = env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
    for (level, _company_id), group in duplicate_groups.items():
        names = ', '.join(sorted(group.mapped('name')))
        _logger.warning(
            '19.0.2.1.18: hierarchy_level %s is shared by %d job position(s): %s. '
            'Hierarchy-level-gap commission stacking cannot resolve this level until '
            'it is made unique (each gets its own level).', level, len(group), names,
        )
        if not activity_type:
            continue
        # hr.job has no mail.activity.mixin (only mail.thread), so create the
        # activity directly rather than via activity_schedule().
        Activity = env['mail.activity'].sudo()
        summary = 'Duplicate Hierarchy Level %s' % level
        for job in group:
            already_flagged = Activity.search_count([
                ('res_model', '=', 'hr.job'), ('res_id', '=', job.id), ('summary', '=', summary),
            ])
            if already_flagged:
                continue  # idempotent: don't re-flag the same job/level pair if run more than once
            Activity.create({
                'res_model_id': env['ir.model']._get_id('hr.job'),
                'res_model': 'hr.job',
                'res_id': job.id,
                'activity_type_id': activity_type.id,
                'user_id': admin_user.id,
                'summary': 'Duplicate Hierarchy Level %s' % level,
                'note': (
                    'This job position shares Hierarchy Level %(level)s with: %(others)s. '
                    'Since v19.0.2.1.18, commission for a designation rank that is missing '
                    'from a sale\'s actual chain gets folded onto whoever bridges the gap — '
                    'but only when a level maps to exactly ONE designation. Give each of '
                    'these a unique Hierarchy Level so this works correctly.'
                ) % {'level': level, 'others': ', '.join(sorted((group - job).mapped('name')))},
            })

    _logger.info(
        '19.0.2.1.18: %d duplicate hierarchy_level group(s) found across %d job position(s) — '
        'To-Do activities created for review. These levels are silently unresolved (not '
        'guessed) by the new commission stacking until fixed.',
        len(duplicate_groups), sum(len(g) for g in duplicate_groups.values()),
    )
