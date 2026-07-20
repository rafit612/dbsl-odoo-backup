# -*- coding: utf-8 -*-
#
#    Copyright (C) 2024 DOTSPRIME SYSTEM LLP
#    All Rights Reserved.
########################################################

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from datetime import datetime


class AddMissingLogsWizard(models.TransientModel):
    _name = 'add.missing.logs.wizard'
    _description = 'Re-Fetch Attendance Logs Wizard (ADMS Mode)'

    device_id = fields.Many2one(
        'zkteco.device.setting',
        string="Device",
        required=True,
        readonly=True,
        help="ADMS biometric device from which attendance logs will be re-fetched."
    )
    date_from = fields.Date(string="From Date")
    date_to = fields.Date(string="To Date")

    def action_fetch_missing_logs(self):
        """
        Force attendance logs from ADMS device.

        Many ZKTeco firmwares do not reliably support date-ranged
        DATA QUERY ATTLOG commands. The reliable recovery method is:
        1) queue DATA UPDATE ATTLOG,
        2) reset Stamp to 0 while this command is pending,
        3) let duplicate protection skip logs already imported.
        """
        self.ensure_one()
        device = self.device_id

        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise UserError(_("From Date cannot be after To Date."))

        Command = self.env['zkteco.dcmmand'].sudo()

        # Clear old/stuck attendance commands for this device.
        old_commands = Command.search([
            ('device_id', '=', device.id),
            ('status', 'in', ['pending', 'executed']),
            ('name', 'in', ['ATTLOG', 'DATA UPDATE ATTLOG'])
        ])
        old_commands.write({'status': 'failed'})

        cmd = Command.create({
            'name': 'DATA UPDATE ATTLOG',
            'device_id': device.id,
            'status': 'pending',
        })
        cmd.execution_log = f"C:{cmd.id}:DATA UPDATE ATTLOG\n"

        self.env.cr.commit()

        if self.date_from and self.date_to:
            msg = _(
                "Full attendance re-sync queued for this device.\n"
                "The module will pull all device logs; duplicate logs will be skipped.\n"
                "After sync, verify logs from %s to %s in Punching Logs."
            ) % (self.date_from, self.date_to)
        else:
            msg = _(
                "Full attendance re-sync queued for this device.\n"
                "The module will pull all device logs; duplicate logs will be skipped."
            )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("ATTLOG Command Queued"),
                'message': msg,
                'type': 'success',
            },
        }
