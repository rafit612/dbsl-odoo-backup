# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class purchase_order(models.Model):
    _inherit = "purchase.order"
    
    project_task_id = fields.Many2one('project.task', string='Project Task')
    repair_request_id = fields.Many2one('dev.repair.request', string='Repair Request')
    vehicle_id = fields.Many2one('fleet.vehicle', string='Vehicle')
    license_plate = fields.Char(string='License Plate', related='vehicle_id.license_plate', store=True)
    job_analytic_account_id = fields.Many2one(related='repair_request_id.analytic_account_id',
                                              string='Job Card Analytic Account')

    def write(self, vals):
        previous = {order.id: order.job_analytic_account_id for order in self} if 'repair_request_id' in vals else {}
        res = super().write(vals)
        # Taking the job card off an order also takes its analytic account off the lines.
        for order in self.filtered(lambda o: previous.get(o.id) and not o.job_analytic_account_id):
            job_distribution = {str(previous[order.id].id): 100}
            order.order_line.filtered(lambda l: l.analytic_distribution == job_distribution).analytic_distribution = False
        return res


class PurchaseOrderLine(models.Model):
    _inherit = "purchase.order.line"

    @api.depends('order_id.repair_request_id.analytic_account_id')
    def _compute_analytic_distribution(self):
        """Lines of an order raised for a job card cost that job card's analytic account."""
        super()._compute_analytic_distribution()
        for line in self:
            analytic = line.order_id.repair_request_id.analytic_account_id
            if analytic and not line.display_type and line.order_id.state in ('draft', 'sent'):
                line.analytic_distribution = {str(analytic.id): 100}
    
# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
