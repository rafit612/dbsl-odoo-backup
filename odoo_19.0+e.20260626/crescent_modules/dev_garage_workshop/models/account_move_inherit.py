# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models, fields,api


class AccountMove(models.Model):
    _inherit = 'account.move'

    job_type = fields.Selection([
        ('projects', 'Projects'),
        ('service', 'Service'),
        ('others', 'Others'),
    ], string="Job Type", tracking=True)

    cost_center_id = fields.Many2one('account.analytic.account', string="Cost Center", tracking=True)

    invoice_type_custom = fields.Selection([
        ('project_invoice', 'Project Invoice'),
        ('service_invoice', 'Service Invoice'),
    ], string="Invoice Type", tracking=True)
    remarks = fields.Text(string="Remarks", tracking=True)
    stax_invoice_no = fields.Char(string="STax Invoice #", tracking=True)
    work_order_no = fields.Char(string="Work Order #", tracking=True)
    work_order_date = fields.Date(string="Work Order Date", tracking=True)

    voucher_no = fields.Char(string="Voucher #", tracking=True)
    
    supplier_strn = fields.Char(string="Supplier STRN", tracking=True)
    supplier_of_sap = fields.Char(string="Supplier# in OF/SAP", tracking=True)
    contract_ref = fields.Char(string="Contract Ref" , tracking=True)
    from_date = fields.Date(string="From Date", tracking=True)
    to_date = fields.Date(string="To Date", tracking=True)
    accounts_invoice_no = fields.Char(string="Accounts Invoice #", tracking=True)

    selection_type = fields.Selection([
        ('by_job', 'By Job'),
        ('by_requisition', 'By Requisition Req No'),
    ], string="Select Charges By", default='by_job', tracking=True)

    job_no = fields.Char(string="Job No", tracking=True)
    # requisition_req_no = fields.Many2one('purchase.requisition', string="Requisition Req No", tracking=True)
    report_details_ids = fields.One2many('dev.report.details', 'move_id', string="Report Details")


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    ro_no = fields.Char(string="RO No#", tracking=True)
    ro_line_no = fields.Char(string="RO Line#", tracking=True)