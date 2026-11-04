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
from odoo.exceptions import UserError
import base64
import xlwt
from xlwt import easyxf
from io import BytesIO
from odoo.tools import html2plaintext

class CompiledReportType(models.Model):
    _name = "compiled.report.type"
    _description = "Compiled Report Type"

    name = fields.Char(string="Name", required=True)
    code = fields.Char(string="Code", required=True)

class CompiledReportWizard(models.TransientModel):
    _name = "compiled.report.wizard"
    _description = "Compiled Report Wizard"

    from_date = fields.Date(string="Start Date" , required=True)
    to_date = fields.Date(string="End Date" , required=True)
    
    report_type_ids = fields.Many2many('compiled.report.type', string="Action")
    
    excel_file = fields.Binary("Excel File")
    file_name = fields.Char("Filename", default="compiled_report.xls")

    @api.model
    def default_get(self, fields_list):
        res = super(CompiledReportWizard, self).default_get(fields_list)
        report_types = self.env['compiled.report.type'].search([])
        if report_types:
            res.update({'report_type_ids': [(6, 0, report_types.ids)]})
        return res

    def action_export_compiled_excel(self):
        workbook = xlwt.Workbook()
        # styles
        title_style = easyxf('font:height 240, color black, bold True; align: horiz center, vert center;')
        
        # Style for "Meeting Report", "Audit Report", etc.
        section_title_style = easyxf(
            'font:height 220, color black, bold True;'
            'align: horiz center, vert center;'
            'pattern: pattern solid, fore_color grey25;'
            'border: top thin, bottom thin, left thin, right thin;'
        )
        
        subtitle_style = easyxf('font:height 200, color black; align: horiz left;')
        
        # Style for Table Headers (Meeting#:, Seq#, Action Item, etc.)
        header_style = easyxf(
            'font:height 210, color black, bold True;'
            'pattern: pattern solid, fore_color grey25;'
            'align: horiz center;'
            'border: top thin, bottom thin, left thin, right thin;'
        )
        
        content_style = easyxf('font:height 180; align: horiz left; border: top thin, bottom thin, left thin, right thin;')
        
        # Style for Parent IDs (APT0001, etc.)
        seq_style = easyxf(
            'font: bold on, height 180;'
            'align: horiz center;'
            'border: top thin, bottom thin, left thin, right thin;'
            'pattern: pattern solid, fore_color ivory;'
        )
        
        date_style_border = easyxf('font:height 180; align: horiz left; border: top thin, bottom thin, left thin, right thin;', num_format_str='DD/MM/YYYY')
        label_style = easyxf('font:bold on, height 200; align: horiz left;')
        
        data_found = False
        sheet = workbook.add_sheet('Action Items Report', cell_overwrite_ok=True)
        
        # Column width settings
        sheet.col(0).width = 4500 # Parent Labels / IDs
        sheet.col(1).width = 5000 # Seq# / Action#
        sheet.col(2).width = 15000 # Action Item
        sheet.col(3).width = 7000 # Responsibility / Assigned
        sheet.col(4).width = 4500 # Analysis Date
        sheet.col(5).width = 4500 # Target Date
        sheet.col(6).width = 4500 # Close / Closed Date
        sheet.col(7).width = 4000 # Status
        sheet.col(8).width = 8000 # Remarks / Follow up
        
        # Row 4: Main Header
        row = 3
        sheet.write_merge(row, row, 3, 6, "ACTION ITEMS REPORT", title_style)
        
        # Row 5-6: Dates
        row = 4
        from_date_str = self.from_date.strftime('%d-%m-%Y') if self.from_date else '-'
        to_date_str = self.to_date.strftime('%d-%m-%Y') if self.to_date else '-'
        sheet.write(row, 0, "From Date:", subtitle_style)
        sheet.write(row, 1, from_date_str, subtitle_style)
        row += 1
        sheet.write(row, 0, "To Date:", subtitle_style)
        sheet.write(row, 1, to_date_str, subtitle_style)
        
        row += 3 # Start Meeting Report near Row 9
        selected_codes = self.report_type_ids.mapped('code')

        # --- Meeting Action Items Section ---
        if 'meeting' in selected_codes:
            domain_mt_items = []
            if self.from_date:
                domain_mt_items.append(('action_analysis_date', '>=', self.from_date))
            if self.to_date:
                domain_mt_items.append(('action_analysis_date', '<=', self.to_date))
            
            mt_items = self.env['calendar.event.action.item'].search(domain_mt_items, order="action_analysis_date asc")
            if mt_items:
                data_found = True
                # Section Title (Grey background, merged)
                # sheet.write_merge(row, row, 0, 8, "Meeting Report", section_title_style)
                row += 1
                
                # Table Headers with Grey background
                sheet.write(row, 0, "Meeting#:", header_style)
                headers_mt = ['Sequence', 'Action Item', 'Assigned To', 'Analysis Date', 'Target Date', 'Close Date', 'Status', 'Remarks']
                for h_col, h_name in enumerate(headers_mt):
                    sheet.write(row, h_col + 1, h_name, header_style)
                row += 1
                
                unique_meetings = mt_items.mapped('event_id')
                for meeting in unique_meetings:
                    # Parent ID Row with Ivory (Light Yellow) background
                    sheet.write(row, 0, meeting.ref_name or "", seq_style)
                    row += 1
                    
                    meeting_lines = mt_items.filtered(lambda x: x.event_id == meeting)
                    for item in meeting_lines:
                        seq_val = f"MET-{item.sequence_no}" if item.sequence_no else ""
                        sheet.write(row, 1, seq_val, content_style)
                        sheet.write(row, 2, item.name or "", content_style)
                        sheet.write(row, 3, item.assign_to.name or "", content_style)
                        sheet.write(row, 4, item.action_analysis_date or "", date_style_border if item.action_analysis_date else content_style)
                        sheet.write(row, 5, item.target_date or "", date_style_border if item.target_date else content_style)
                        sheet.write(row, 6, item.close_date or "", date_style_border if item.close_date else content_style)
                        sheet.write(row, 7, dict(item._fields['status'].selection).get(item.status, ""), content_style)
                        sheet.write(row, 8, html2plaintext(item.remarks or ""), content_style)
                        row += 1
                row += 2 # Spacer between sections

        # --- Audit Action Items Section ---
        if 'audit' in selected_codes:
            domain_au_items = []
            if self.from_date:
                domain_au_items.append(('action_analysis_date', '>=', self.from_date))
            if self.to_date:
                domain_au_items.append(('action_analysis_date', '<=', self.to_date))
            
            au_items = self.env['audit.action.item'].search(domain_au_items, order="action_analysis_date asc")
            if au_items:
                data_found = True
                # Section Title
                # sheet.write_merge(row, row, 0, 8, "Audit Report", section_title_style)
                row += 1
                
                # Table Headers
                sheet.write(row, 0, "Audit#:", header_style)
                headers_au = ['Sequence', 'Action Item', 'Action Taken By', 'Analysis Date', 'Target Date', 'Close Date', 'Status', 'Action Taken']
                for h_col, h_name in enumerate(headers_au):
                    sheet.write(row, h_col + 1, h_name, header_style)
                row += 1
                
                unique_audits = au_items.mapped('audit_id')
                for audit in unique_audits:
                    # Parent ID Row
                    sheet.write(row, 0, audit.audit_no or "", seq_style)
                    row += 1
                    
                    audit_lines = au_items.filtered(lambda x: x.audit_id == audit)
                    for item in audit_lines:
                        seq_val = f"AUD-{item.action_number}" if item.action_number else ""
                        sheet.write(row, 1, seq_val, content_style)
                        sheet.write(row, 2, item.audit_action_item or "", content_style)
                        sheet.write(row, 3, item.action_taken_by_id.name or "", content_style)
                        sheet.write(row, 4, item.action_analysis_date or "", date_style_border if item.action_analysis_date else content_style)
                        sheet.write(row, 5, item.target_date or "", date_style_border if item.target_date else content_style)
                        sheet.write(row, 6, item.close_date or "", date_style_border if item.close_date else content_style)
                        sheet.write(row, 7, dict(item._fields['status'].selection).get(item.status, ""), content_style)
                        sheet.write(row, 8, item.action_taken or "", content_style)
                        row += 1
                row += 2 # Spacer between sections

        # --- Incident Report Section ---
        if 'incident' in selected_codes:
            domain_rec_items = []
            if self.from_date:
                domain_rec_items.append(('action_analysis_date', '>=', self.from_date))
            if self.to_date:
                domain_rec_items.append(('action_analysis_date', '<=', self.to_date))
            
            reco_items = self.env['dev.recommendation'].search(domain_rec_items, order="action_analysis_date asc")
            if reco_items:
                data_found = True
                # Section Title
                # sheet.write_merge(row, row, 0, 8, "Incident Report", section_title_style)
                row += 1
                
                # Table Headers
                sheet.write(row, 0, "Incident#:", header_style)
                headers_inc = ['Sequence', 'Action Item', 'Responsibility', 'Analysis Date', 'Target Date', 'Closed Date', 'Status', 'Follow Up']
                for h_col, h_name in enumerate(headers_inc):
                    sheet.write(row, h_col + 1, h_name, header_style)
                row += 1
                
                unique_incidents = reco_items.mapped('incident_id')
                inc_counter = 1
                for incident in unique_incidents:
                    # Parent ID Row
                    sheet.write(row, 0, incident.incident_no or "", seq_style)
                    row += 1
                    
                    incident_lines = reco_items.filtered(lambda x: x.incident_id == incident)
                    for item in incident_lines:
                        seq_val = f"INC-{inc_counter:04d}"
                        sheet.write(row, 1, seq_val, content_style)
                        sheet.write(row, 2, item.action_item or "", content_style)
                        sheet.write(row, 3, item.responsibility.name or "", content_style)
                        sheet.write(row, 4, item.action_analysis_date or "", date_style_border if item.action_analysis_date else content_style)
                        sheet.write(row, 5, item.target_date or "", date_style_border if item.target_date else content_style)
                        sheet.write(row, 6, item.closed_date or "", date_style_border if item.closed_date else content_style)
                        sheet.write(row, 7, dict(item._fields['status'].selection).get(item.status, ""), content_style)
                        sheet.write(row, 8, item.follow_up or "", content_style)
                        row += 1
                        inc_counter += 1
                row += 2

        # drill====
        if 'drill' in selected_codes:
            domain_drill_items = []
            if self.from_date:
                domain_drill_items.append(('action_analysis_date', '>=', self.from_date))
            if self.to_date:
                domain_drill_items.append(('action_analysis_date', '<=', self.to_date))
            
            drill_items = self.env['dev.drill.action.item'].search(domain_drill_items, order="action_analysis_date asc")
            if drill_items:
                data_found = True
                # Section Title (Grey background, merged)
                sheet.write_merge(row, row, 0, 8, "Drill Report", section_title_style)
                row += 1
                
                # Table Headers with Grey background
                sheet.write(row, 0, "Drill#:", header_style)
                headers_drill = ['Sequence', 'Action Item', 'Assigned To', 'Analysis Date', 'Target Date', 'Close Date', 'Status', 'Remarks']
                for h_col, h_name in enumerate(headers_drill):
                    sheet.write(row, h_col + 1, h_name, header_style)
                row += 1
                
                unique_drills = drill_items.mapped('drill_id')
                drill_counter = 1
                for drill in unique_drills:
                    # Parent ID Row with Ivory (Light Yellow) background
                    sheet.write(row, 0, drill.drill_number or "", seq_style)
                    row += 1
                    
                    drill_lines = drill_items.filtered(lambda x: x.drill_id == drill)
                    for item in drill_lines:
                        seq_val = f"DRL-{item.action_number}" if item.action_number else ""
                        sheet.write(row, 1, seq_val, content_style)
                        sheet.write(row, 2, item.drill_action_item or "", content_style)
                        sheet.write(row, 3, item.action_taken_by_id.name or "", content_style)
                        sheet.write(row, 4, item.action_analysis_date or "", date_style_border if item.action_analysis_date else content_style)
                        sheet.write(row, 5, item.target_date or "", date_style_border if item.target_date else content_style)
                        sheet.write(row, 6, item.close_date or "", date_style_border if item.close_date else content_style)
                        sheet.write(row, 7, dict(item._fields['status'].selection).get(item.status, ""), content_style)
                        sheet.write(row, 8, item.action_taken or "", content_style)
                        row += 1
                        drill_counter += 1
                row += 2

        # training====
        if 'training' in selected_codes:
            domain_train_items = []
            if self.from_date:
                domain_train_items.append(('action_analysis_date', '>=', self.from_date))
            if self.to_date:
                domain_train_items.append(('action_analysis_date', '<=', self.to_date))
            
            train_items = self.env['fleet.training.action.item'].search(domain_train_items, order="action_analysis_date asc")
            if train_items:
                data_found = True
                # Section Title (Grey background, merged)
                sheet.write_merge(row, row, 0, 8, "Training Report", section_title_style)
                row += 1
                
                # Table Headers with Grey background
                sheet.write(row, 0, "Training#:", header_style)
                headers_train = ['Sequence', 'Action Item', 'Assigned To', 'Analysis Date', 'Target Date', 'Close Date', 'Status', 'Remarks']
                for h_col, h_name in enumerate(headers_train):
                    sheet.write(row, h_col + 1, h_name, header_style)
                row += 1
                
                unique_trainings = train_items.mapped('training_id')
                train_counter = 1
                for training in unique_trainings:
                    # Parent ID Row with Ivory (Light Yellow) background
                    sheet.write(row, 0, training.name or "", seq_style)
                    row += 1
                    
                    train_lines = train_items.filtered(lambda x: x.training_id == training)
                    for item in train_lines:
                        seq_val = f"TRN-{item.action_number}" if item.action_number else ""
                        # seq_val = f"TRAIN-{item.action_number:04d}"
                        sheet.write(row, 1, seq_val, content_style)
                        sheet.write(row, 2, item.training_action_item or "", content_style)
                        sheet.write(row, 3, item.action_taken_by_id.name or "", content_style)
                        sheet.write(row, 4, item.action_analysis_date or "", date_style_border if item.action_analysis_date else content_style)
                        sheet.write(row, 5, item.target_date or "", date_style_border if item.target_date else content_style)
                        sheet.write(row, 6, item.close_date or "", date_style_border if item.close_date else content_style)
                        sheet.write(row, 7, dict(item._fields['status'].selection).get(item.status, ""), content_style)
                        sheet.write(row, 8, item.action_taken or "", content_style)
                        row += 1
                        train_counter += 1
                row += 1


        # --- Soc Action Items Section ---
        if 'soc' in selected_codes:
            domain_au_items = []
            if self.from_date:
                domain_au_items.append(('action_analysis_date', '>=', self.from_date))
            if self.to_date:
                domain_au_items.append(('action_analysis_date', '<=', self.to_date))
            
            au_items = self.env['soc.action.item'].search(domain_au_items, order="action_analysis_date asc")
            if au_items:
                data_found = True
                # Section Title
                # sheet.write_merge(row, row, 0, 8, "Audit Report", section_title_style)
                row += 1
                
                # Table Headers
                sheet.write(row, 0, "Soc#:", header_style)
                headers_au = ['Sequence', 'Action Item', 'Action Taken By', 'Analysis Date', 'Target Date', 'Close Date', 'Status', 'Action Taken']
                for h_col, h_name in enumerate(headers_au):
                    sheet.write(row, h_col + 1, h_name, header_style)
                row += 1
                
                unique_audits = au_items.mapped('soc_card_id')
                for audit in unique_audits:
                    # Parent ID Row
                    sheet.write(row, 0, audit.name or "", seq_style)
                    row += 1
                    
                    audit_lines = au_items.filtered(lambda x: x.soc_card_id == audit)
                    for item in audit_lines:
                        seq_val = f"SOC-{item.action_number}" if item.action_number else ""
                        sheet.write(row, 1, seq_val, content_style)
                        sheet.write(row, 2, item.soc_action_item or "", content_style)
                        sheet.write(row, 3, item.action_taken_by_id.name or "", content_style)
                        sheet.write(row, 4, item.action_analysis_date or "", date_style_border if item.action_analysis_date else content_style)
                        sheet.write(row, 5, item.target_date or "", date_style_border if item.target_date else content_style)
                        sheet.write(row, 6, item.close_date or "", date_style_border if item.close_date else content_style)
                        sheet.write(row, 7, dict(item._fields['status'].selection).get(item.status, ""), content_style)
                        sheet.write(row, 8, item.action_taken or "", content_style)
                        row += 1
                row += 2 # Spacer between sections

        if not data_found:
             raise UserError(_("No records found for the selected criteria."))

        fp = BytesIO()
        workbook.save(fp)
        fp.seek(0)
        self.excel_file = base64.encodebytes(fp.read())
        fp.close()

        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/?model={self._name}&id={self.id}&field=excel_file&download=true&filename=compiled_report.xls',
            'target': 'self',
        }
