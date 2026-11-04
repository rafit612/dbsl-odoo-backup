# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##########################################################################

from odoo import models, fields, api
import base64
import xlwt
from xlwt import easyxf
from io import BytesIO
class IncidentReportWizard(models.TransientModel):
    _name = "incident.report.wizard"
    _description = "Incident Report Wizard"

    from_date = fields.Date(string="From Date")
    to_date = fields.Date(string="To Date")
    category_id = fields.Many2one("dev.incident.category", string="Category")
    excel_file = fields.Binary("Excel File")
    file_name = fields.Char("Filename", default="incident_report.xls")
    
    def action_export_incident_excel(self):
        domain = []

        # Apply From Date filter
        if self.from_date:
            domain.append(('incident_date', '>=', self.from_date))

        # Apply To Date filter
        if self.to_date:
            domain.append(('incident_date', '<=', self.to_date))

      
        print("domain============",domain)
        incident_ids = self.env['dev.incident'].search(domain, order="incident_date asc")


        workbook = xlwt.Workbook()

        header_style = easyxf('font:height 220, color black, bold True;''pattern: pattern solid, fore_color 0x1F;''align: horiz center;')


        content_style = easyxf('font:height 240;')
        editable_style = easyxf('protection: cell_locked 0; font:height 240;')

        sheet = workbook.add_sheet('Incident Report', cell_overwrite_ok=True)
        sheet.protect = True

        # Column Widths
        sheet.col(0).width = 2600
        sheet.col(1).width = 4500
        sheet.col(2).width = 4500
        sheet.col(3).width = 12000
        sheet.col(4).width = 3000
        sheet.col(5).width = 4500
        sheet.col(6).width = 3500
        sheet.col(7).width = 3500
        
        sheet.row(0).height = 300

        # Headers
        headers = [
            'ID', 'Incident Name', 'Incident Date', 'Description',
            'Status', 'Category','Incident Type','Location','Investigation By','Vehicle#','Internal Driver', 'External Driver', 'Designation','Loss Type','Loss Value','Loss Level', 'Insurance Company','Net Payable','Received','Claim Status'
        ]
        date_style = easyxf(
    'font:height 240;',
    num_format_str='DD/MM/YYYY'
)

        for col, name in enumerate(headers):
            sheet.write(0, col, name, header_style)

        # Fill data
        row = 1
        for rec in incident_ids:
            sheet.write(row, 0, rec.id, content_style)
            sheet.write(row, 1, rec.incident_no or "", content_style)
            #sheet.write(row, 2, rec.incident_date or "", content_style)
            sheet.write(row, 2, rec.incident_date, date_style)
            sheet.write(row, 3, rec.incident_description or "", editable_style)  # editable
            sheet.write(row, 4, rec.status or "", content_style)
            sheet.write(row, 5, rec.category_id.name or "", content_style)
            sheet.write(row, 6, rec.type_id.name or "", content_style)
            sheet.write(row, 7, rec.location.name or "", content_style)
            sheet.write(row, 8, rec.investigation_by.name or "", editable_style)
            sheet.write(row, 9, rec.vehicle_id.name or "", editable_style)
            internal_driver = ', '.join(rec.involved_emp_ids.mapped('internal_driver_id.name'))
            external_driver = ', '.join(rec.involved_emp_ids.mapped('external_driver'))
            designation = ', '.join(rec.involved_emp_ids.mapped('designation_id.name'))

            sheet.write(row, 10, internal_driver, editable_style)
            sheet.write(row, 11, external_driver, editable_style)
            sheet.write(row, 12, designation, editable_style)
            
            # --- Loss Detail Fields ---
            loss_type = ', '.join(rec.loss_detail_ids.mapped('loss_type') or [])
            loss_value = ', '.join([str(val) for val in rec.loss_detail_ids.mapped('loss_value')])
            loss_level = ', '.join(rec.loss_detail_ids.mapped('loss_level') or [])

            sheet.write(row, 13, loss_type, content_style)
            sheet.write(row, 14, loss_value, content_style)
            sheet.write(row, 15, loss_level, content_style)
            
            # --- Insurance Settlement Fields ---
            insurance_company = ', '.join(rec.insurance_settlement_ids.mapped('insurance_company') or [])
            net_payable = ', '.join([str(val) for val in rec.insurance_settlement_ids.mapped('net_payable')])
            received = ', '.join([str(val) for val in rec.insurance_settlement_ids.mapped('received')])
            claim_status = ', '.join(rec.insurance_settlement_ids.mapped('claim_status') or [])

            sheet.write(row, 16, insurance_company, content_style)
            sheet.write(row, 17, net_payable, content_style)
            sheet.write(row, 18, received, content_style)
            sheet.write(row, 19, claim_status, content_style)

                       
            row += 1

        fp = BytesIO()
        workbook.save(fp)
        fp.seek(0)

        self.excel_file = base64.encodebytes(fp.read())
        fp.close()

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/?model={self._name}&id={self.id}&field=excel_file&download=true&filename=incident_report.xls',
            'target': 'self',
        }

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
