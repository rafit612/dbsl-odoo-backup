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


class wasteDisposalHistoryReport(models.AbstractModel):
    _name = 'report.dev_vehicle_incident.waste_disposal_history_template'
    _description ='Waste Disposal History Report'

    def get_waste_disposal_details(self, wizard_id):
        domain = [('disposal_date', '>=', wizard_id.start_date), ('disposal_date', '<=', wizard_id.end_date)]
        waste_disposal_ids = self.env['waste.disposal'].search(domain, order='id desc')
        if waste_disposal_ids:
            return waste_disposal_ids
        else:
            return False

    def _get_report_values(self, docids, data=None):
        docs = self.env['waste.disposal.wizard'].browse(docids)
        return {
            'doc_ids': docs.ids,
            'doc_model': 'waste.disposal.wizard',
            'get_waste_disposal_details': self.get_waste_disposal_details,
            'docs': docs,
        }

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
