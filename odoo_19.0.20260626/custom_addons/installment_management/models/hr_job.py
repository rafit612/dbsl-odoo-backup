# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class HrJob(models.Model):
    """Job Position == MLM Designation.

    Commission rates are no longer stored on the job itself; they live on
    `designation.commission.rule` (per designation × project × payment type).
    The job carries only its hierarchy level and an enable flag.
    """
    _inherit = 'hr.job'

    hierarchy_level = fields.Integer(
        string='Hierarchy Level',
        default=0,
        help='Level in organizational hierarchy (lower number = higher position):\n'
             '1 = Senior Management (CEO, Directors, VP)\n'
             '2 = Division Head (Regional Manager, Sales Director)\n'
             '3 = Department Head (General Manager, Area Manager)\n'
             '4 = Team Leader (Sales Manager, Team Lead)\n'
             '5+ = Entry level (Sales Executive, Sales Representative)\n'
             '0 = Not in sales hierarchy (No commission)'
    )

    enable_commission = fields.Boolean(
        string='Enable Commission',
        default=False,
        help='Enable commission tracking for employees with this job position'
    )

    designation_rule_ids = fields.One2many(
        'designation.commission.rule',
        'designation_level_id',
        string='Designation Commission Rules',
        help='Multi-stream commission rules for this designation (configured under MLM Configuration → Designation Rules).',
    )

    @api.constrains('hierarchy_level')
    def _check_hierarchy_level(self):
        for job in self:
            if job.hierarchy_level < 0:
                raise ValidationError(_('Hierarchy level cannot be negative!'))
            if job.hierarchy_level > 50:
                raise ValidationError(_('Hierarchy level cannot exceed 50!'))

    @api.constrains('hierarchy_level', 'company_id')
    def _check_hierarchy_level_unique(self):
        """Each hierarchy level must map to exactly ONE designation (per
        company) — the direct-sale/hierarchy-level-gap commission stacking
        (mlm.commission.engine) resolves "the designation for level N" by
        that number alone, and can only do so safely when it's unique.
        0 is exempt ("not in the sales hierarchy" — many jobs may share it).
        Only fires on live admin edits (create/write via the UI/API) — NEVER
        during module install/upgrade. This module's own default designations
        (data/investment_data.xml, e.g. "Chairman" at level 1) are re-synced
        on every upgrade regardless of noupdate, and a real server may already
        have an unrelated job manually created at that same level (e.g.
        "Company" also at level 1) — without this guard, upgrading would be
        permanently blocked the moment this constraint shipped, on exactly
        the servers this feature is meant to help. Existing duplicate data is
        therefore never retroactively blocked; fix it by editing/renumbering
        the conflicting job positions after the upgrade (see the companion
        migration's To-Do activities)."""
        if not self.env.registry.ready:
            return
        for job in self:
            if not job.hierarchy_level:
                continue
            dupes = self.search([
                ('hierarchy_level', '=', job.hierarchy_level),
                ('company_id', '=', job.company_id.id),
                ('id', '!=', job.id),
            ])
            if dupes:
                raise ValidationError(_(
                    'Hierarchy Level %(level)s is already used by %(names)s. Each level must '
                    'map to exactly one designation so commission stacking can resolve it '
                    'unambiguously — pick a different level, or merge these designations. '
                    'Tip: use Job Positions list > Renumber Hierarchy Levels to fix every '
                    'duplicate at once.'
                ) % {'level': job.hierarchy_level, 'names': ', '.join(dupes.mapped('name'))})

    @api.model
    def action_renumber_hierarchy_levels(self):
        """Renumber every designation's Hierarchy Level serially (1, 2, 3, …)
        so no two share a level, which is what commission stacking needs to
        resolve "the designation for level N" unambiguously.

        Existing RANK ORDER is preserved: designations are sorted by their
        current level first, then by creation order, so a duplicate pair keeps
        its relative seniority and simply gets consecutive numbers. Level 0
        ("not in the sales hierarchy") is left alone entirely.

        Real production need (2026-08-06 audit of the maryland2 database):
        four pairs shared a level (Chairman/Company at 1, Managing Director/
        Board Director at 2, Executive Director/Director at 3, Deputy Director/
        Joint Director at 4), so levels 2-4 could never be resolved for
        hierarchy-level-gap bridging — that commission silently stayed
        unclaimed. Fixing them one at a time through the form is blocked by
        the uniqueness constraint itself (the level you want is still taken),
        so this does it in one atomic two-pass pass instead.
        """
        jobs = self.search([('hierarchy_level', '!=', 0)]).sorted(
            key=lambda j: (j.hierarchy_level, j.id))
        if not jobs:
            return self._renumber_notification(0, [])
        if len(jobs) > 50:
            raise UserError(_(
                'Cannot renumber serially: there are %(count)d designations with a '
                'hierarchy level, but a level cannot exceed 50. Set the levels of the '
                'ones outside the sales hierarchy to 0 first.'
            ) % {'count': len(jobs)})
        # Renumber in ONE set-based UPDATE rather than record-by-record: any
        # intermediate per-record write would either collide with a number
        # another row still occupies (rejected by the uniqueness constraint)
        # or need temporary levels above the max of 50. A single statement has
        # no intermediate state, and the FINAL state is what gets validated.
        changes = [(job.name, index) for index, job in enumerate(jobs, start=1)]
        self.env.cr.execute(
            "UPDATE hr_job SET hierarchy_level = data.lvl FROM (VALUES %s) "
            "AS data(job_id, lvl) WHERE hr_job.id = data.job_id" % (
                ', '.join(['(%s, %s)'] * len(jobs))),
            [value for index, job in enumerate(jobs, start=1) for value in (job.id, index)],
        )
        jobs.invalidate_recordset(['hierarchy_level'])
        # Re-assert the invariants on the final state (raw SQL bypasses
        # @api.constrains, so prove it explicitly rather than assume).
        jobs._check_hierarchy_level()
        jobs._check_hierarchy_level_unique()
        return self._renumber_notification(len(jobs), changes)

    @api.model
    def _renumber_notification(self, count, changes):
        if not count:
            return {
                'type': 'ir.actions.client', 'tag': 'display_notification',
                'params': {'title': _('Nothing to renumber'),
                           'message': _('No designations have a hierarchy level set.'),
                           'type': 'warning', 'sticky': False},
            }
        summary = ', '.join('%s=%s' % (name, level) for name, level in changes)
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {
                'title': _('Hierarchy Levels Renumbered'),
                'message': _('%(count)d designation(s) renumbered serially, rank order '
                             'preserved: %(summary)s') % {'count': count, 'summary': summary},
                'type': 'success', 'sticky': True, 'next': {'type': 'ir.actions.act_window_close'},
            },
        }
