# -*- coding: utf-8 -*-
###############################################################################
#
#    Dot BD Solutions Limited
#
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited(<https://www.dotbdsolutions.com>)
#    Author: Rafiur Rahman Rafit(<https://rafit.dmanfashion.com>)
#
#    You can modify it under the terms of the GNU AFFERO
#    GENERAL PUBLIC LICENSE (AGPL v3), Version 3.
#
###############################################################################
from odoo import fields, models


class PharmaApprovalHistory(models.Model):
    """Model to track the approval history for each proposal.
    Every time a proposal moves to a new stage, a log entry is created
    recording who approved it, when, and any notes."""
    _name = 'pharma.proposal.approval.history'
    _description = 'Proposal Approval History'
    _order = 'date desc, id desc'

    proposal_id = fields.Many2one(
        comodel_name='pharma.product.proposal',
        string='Proposal', required=True, ondelete='cascade')
    from_stage_id = fields.Many2one(
        comodel_name='pharma.proposal.stage',
        string='From Stage')
    to_stage_id = fields.Many2one(
        comodel_name='pharma.proposal.stage',
        string='To Stage', required=True)
    user_id = fields.Many2one(
        comodel_name='res.users', string='Approved By',
        default=lambda self: self.env.uid, readonly=True)
    date = fields.Datetime(
        string='Date', default=fields.Datetime.now, readonly=True)
    note = fields.Text(string='Note')
    action_type = fields.Selection([
        ('advance', 'Advanced'),
        ('reject', 'Rejected / Sent Back'),
        ('cancel', 'Cancelled'),
        ('reset', 'Reset to Draft'),
    ], string='Action', default='advance')
