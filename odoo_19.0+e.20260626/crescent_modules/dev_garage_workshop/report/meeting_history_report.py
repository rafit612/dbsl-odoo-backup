# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import api, models


class meetingHistoryReport(models.AbstractModel):
    _name = 'report.dev_garage_workshop.meeting_plan_history_template'
    _description = "Meeting History Report"

    def get_meeting_plan_details(self, wizard_id):
        domain = [('start', '>=', wizard_id.start_date), ('start', '<=', wizard_id.end_date)]
        meeting_ids = self.env['calendar.event'].search(domain, order='id desc')
        if meeting_ids:
            return meeting_ids
        else:
            return False

    def _get_report_values(self, docids, data=None):
        docs = self.env['meeting.plan.wizard'].browse(docids)
        return {
            'doc_ids': docs.ids,
            'doc_model': 'meeting.plan.wizard',
            'get_meeting_plan_details': self.get_meeting_plan_details,
            'docs': docs,
        }

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
