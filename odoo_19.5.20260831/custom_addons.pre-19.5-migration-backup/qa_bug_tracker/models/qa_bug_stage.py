# -*- coding: utf-8 -*-
# Part of DBSL. See LICENSE file for full copyright and licensing details.

from odoo import api, fields, models, _


class QaBugStage(models.Model):
    _name = 'qa.bug.stage'
    _description = 'Bug Report Stage'
    _order = 'sequence, id'

    name = fields.Char(string='Stage Name', required=True, translate=True)
    sequence = fields.Integer(string='Sequence', default=10)
    fold = fields.Boolean(
        string='Folded in Kanban',
        help="This stage is folded in the Kanban view when there are no records in that stage to display.",
    )
    description = fields.Text(string='Description', translate=True)
    is_closed = fields.Boolean(
        string='Closing Stage',
        help="Bugs in this stage are considered as closed/resolved.",
    )
    mail_template_id = fields.Many2one(
        'mail.template',
        string='Email Template',
        domain="[('model', '=', 'qa.bug.report')]",
        help="If set, an email will be sent to the assignee when the bug reaches this stage.",
    )
    legend_priority = fields.Char(
        string='Kanban Priority Description',
        default='Normal Bug',
        translate=True,
        help="Description for the priority level in kanban tooltips.",
    )
    active = fields.Boolean(default=True)

    # Color for kanban
    color = fields.Integer(string='Color Index')

    def _get_default_stage_id(self):
        """Return the first stage (New) as default."""
        return self.search([], order='sequence, id', limit=1)
