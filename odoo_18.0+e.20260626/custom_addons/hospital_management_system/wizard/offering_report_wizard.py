from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
import io
import base64
import xlsxwriter
from datetime import datetime, date, timedelta
from dateutil.relativedelta import relativedelta

class HospitalOfferingReportWizard(models.TransientModel):
    _name = 'hospital.offering.report.wizard'
    _description = 'Offering Report Wizard'

    report_type = fields.Selection([
        ('daily', 'Daily'),
        ('monthly', 'Monthly'),
        ('custom', 'Custom Date Range')
    ], string='Report Type', default='daily', required=True)

    report_scope = fields.Selection([
        ('service', 'Service Sales Only'),
        ('appointment', 'Appointments Only'),
        ('combined', 'Combined Report')
    ], string="Report Scope", default='combined', required=True)
    
    group_by = fields.Selection([
        ('none', 'None'),
        ('department', 'Department'),
        ('consultant', 'Consultant'),
        ('executive', 'Executive'),
        ('provider', 'Service Provider')
    ], string="Group By", default='none')

    excel_file = fields.Binary(string='Excel Report', readonly=True)
    excel_filename = fields.Char(string='Excel Filename')

    date_from = fields.Date(string='Start Date')
    date_to = fields.Date(string='End Date')

    @api.onchange('report_type')
    def _onchange_report_type(self):
        today = fields.Date.today()
        if self.report_type == 'daily':
            self.date_from = today
            self.date_to = today
        elif self.report_type == 'monthly':
            self.date_from = today.replace(day=1)
            self.date_to = today + relativedelta(day=31)
        else:
            self.date_from = today
            self.date_to = today

    def action_print_report(self):
        self.ensure_one()
        if self.date_from > self.date_to:
            raise ValidationError(_("Start Date cannot be greater than End Date."))
            
        data = {
            'date_from': self.date_from,
            'date_to': self.date_to,
            'report_scope': self.report_scope,
            'group_by': self.group_by,
            'report_type': self.report_type, # Pass Report Type
        }
        return self.env.ref('hospital_management_system.action_report_offering').report_action(self, data=data)

    def action_print_excel(self):
        """Generate and download Excel report"""
        self.ensure_one()
        
        # 1. Fetch Data using the Report Logic
        report_model = self.env['report.hospital_management_system.report_offering_document']
        data = {
            'date_from': self.date_from,
            'date_to': self.date_to,
            'report_scope': self.report_scope,
            'group_by': self.group_by,
            'report_type': self.report_type, # Pass Report Type
        }
        report_values = report_model._get_report_values([self.id], data=data)
        
        # 2. Create Excel File
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        worksheet = workbook.add_worksheet('Daily Sales')
        
        # Formats
        header_format = workbook.add_format({'bold': True, 'align': 'center', 'bg_color': '#D9534F', 'font_color': 'white', 'border': 1, 'font_size': 9})
        group_format = workbook.add_format({'bold': True, 'bg_color': '#EEEEEE', 'border': 1, 'font_size': 10})
        subtotal_format = workbook.add_format({'bold': True, 'bg_color': '#F9F9F9', 'border': 1, 'font_size': 9})
        cell_format = workbook.add_format({'border': 1, 'font_size': 9})
        date_format = workbook.add_format({'border': 1, 'num_format': 'dd-mm-yy', 'font_size': 9})
        currency_format = workbook.add_format({'border': 1, 'num_format': '#,##0.00', 'font_size': 9})
        
        # Headers
        headers = ['Date', 'Department', 'Name', 'Contact', 'Procedure', 'Total', 'Paid Total']
        
        if self.report_type == 'daily':
            headers.append('Paid Today')
            
        headers.extend(['Due', 'Mode', 'Consultant', 'Exec.', 'Prov.', 'Total Sess', 'Done Sess', 'Rem. Sess'])
        
        col = 0
        for header in headers:
            worksheet.write(0, col, header, header_format)
            col += 1
            
        # Column Widths
        worksheet.set_column(0, 0, 10) # Date
        worksheet.set_column(1, 1, 15) # Dept
        worksheet.set_column(2, 2, 20) # Name
        worksheet.set_column(4, 4, 25) # Procedure
        worksheet.set_column(5, 8, 12) # Financials
        
        row = 1
        
        # Helper to write a line
        def write_line(row_idx, line):
            c = 0
            worksheet.write(row_idx, c, line['date'], date_format); c+=1
            worksheet.write(row_idx, c, line['department'], cell_format); c+=1
            worksheet.write(row_idx, c, line['name'], cell_format); c+=1
            worksheet.write(row_idx, c, line['contact'], cell_format); c+=1
            worksheet.write(row_idx, c, line['procedure'], cell_format); c+=1
            
            worksheet.write(row_idx, c, line['amount'], currency_format); c+=1
            worksheet.write(row_idx, c, line['paid_total'], currency_format); c+=1
            
            if self.report_type == 'daily':
                worksheet.write(row_idx, c, line['paid_today'], currency_format); c+=1
                
            worksheet.write(row_idx, c, line['due_amount'], currency_format); c+=1
            
            worksheet.write(row_idx, c, line['mode'], cell_format); c+=1
            worksheet.write(row_idx, c, line['consultant'], cell_format); c+=1
            worksheet.write(row_idx, c, line['executive'], cell_format); c+=1
            worksheet.write(row_idx, c, line['provider'], cell_format); c+=1
            
            worksheet.write(row_idx, c, line['sess_total'], cell_format); c+=1
            worksheet.write(row_idx, c, line['sess_done'], cell_format); c+=1
            worksheet.write(row_idx, c, line['sess_rem'], cell_format); c+=1
        
        # 3. Write Data
        if self.group_by == 'none' or not self.group_by:
            # Flat List
            for line in report_values['report_data']:
                write_line(row, line)
                row += 1
        else:
            # Grouped List
            grouped_data = report_values['grouped_data']
            for group, group_data in grouped_data.items():
                # Group Header
                worksheet.merge_range(row, 0, row, 15, f"{group} (Count: {len(group_data['lines'])})", group_format)
                row += 1
                
                for line in group_data['lines']:
                    write_line(row, line)
                    row += 1
                
                # Group Subtotal
                worksheet.merge_range(row, 0, row, 4, f"{group} TOTAL", subtotal_format)
                worksheet.write(row, 5, group_data['total_amount'], subtotal_format)
                worksheet.write(row, 6, group_data['total_paid_total'], subtotal_format)
                
                c = 7
                if self.report_type == 'daily':
                    worksheet.write(row, c, group_data['total_paid_today'], subtotal_format); c+=1
                    
                worksheet.write(row, c, group_data['total_due'], subtotal_format); c+=1
                
                # Merge remaining
                if c <= 15:
                    worksheet.merge_range(row, c, row, 15, "", subtotal_format)
                row += 1
        
        # Grand Total
        row += 1
        grand_fmt = workbook.add_format({'bold': True, 'bg_color': '#333333', 'font_color': 'white', 'border': 1})
        worksheet.merge_range(row, 0, row, 4, "GRAND TOTAL", grand_fmt)
        worksheet.write(row, 5, report_values['total_amount'], grand_fmt)
        worksheet.write(row, 6, report_values['total_paid_total'], grand_fmt)
        
        c = 7
        if self.report_type == 'daily':
            worksheet.write(row, c, report_values['total_paid_today'], grand_fmt); c+=1
            
        worksheet.write(row, c, report_values['total_due'], grand_fmt); c+=1
        
        if c <= 15:
             worksheet.merge_range(row, c, row, 15, "", grand_fmt)
        
        # --- NEW SUMMARY SECTIONS ---
        row += 3
        summary_title_fmt = workbook.add_format({'bold': True, 'align': 'center', 'font_size': 12, 'font_color': '#D9534F'})
        summary_header_fmt = workbook.add_format({'bold': True, 'bg_color': '#F5F5F5', 'border': 1, 'font_size': 9})
        
        # 4. Detailed Summaries
        summaries = report_values.get('summaries', {})
        summary_keys = ['department', 'procedure', 'consultant', 'executive', 'provider']
        
        for key in summary_keys:
            if key not in summaries: continue
            
            worksheet.merge_range(row, 0, row, 8, f"{key.capitalize()} Summary", summary_title_fmt)
            row += 1
            
            # Headers
            h_col = 0
            worksheet.write(row, h_col, "Name", summary_header_fmt); h_col+=1
            worksheet.write(row, h_col, "Count", summary_header_fmt); h_col+=1
            worksheet.write(row, h_col, "Total", summary_header_fmt); h_col+=1
            worksheet.write(row, h_col, "Paid Total", summary_header_fmt); h_col+=1
            
            if self.report_type == 'daily':
                worksheet.write(row, h_col, "Paid Today", summary_header_fmt); h_col+=1
                
            worksheet.write(row, h_col, "Due", summary_header_fmt); h_col+=1
            worksheet.write(row, h_col, "Sess Total", summary_header_fmt); h_col+=1
            worksheet.write(row, h_col, "Sess Done", summary_header_fmt); h_col+=1
            worksheet.write(row, h_col, "Sess Rem", summary_header_fmt); h_col+=1
            row += 1
            
            for item_name, val in summaries[key].items():
                d_col = 0
                worksheet.write(row, d_col, item_name, cell_format); d_col+=1
                worksheet.write(row, d_col, val['count'], cell_format); d_col+=1
                worksheet.write(row, d_col, val['amount'], currency_format); d_col+=1
                worksheet.write(row, d_col, val['paid_total'], currency_format); d_col+=1
                
                if self.report_type == 'daily':
                     worksheet.write(row, d_col, val['paid_today'], currency_format); d_col+=1
                
                worksheet.write(row, d_col, val['due'], currency_format); d_col+=1
                worksheet.write(row, d_col, val['sess_total'], cell_format); d_col+=1
                worksheet.write(row, d_col, val['sess_done'], cell_format); d_col+=1
                worksheet.write(row, d_col, val['sess_rem'], cell_format); d_col+=1
                row += 1
            
            row += 2 # Spacer
            
        # 5. Grand Summary Split
        grand_summary = report_values.get('grand_summary', {})
        worksheet.merge_range(row, 0, row, 5, "Grand Summary (Appointment vs Service)", summary_title_fmt)
        row += 1
        
        g_h_col = 0
        worksheet.write(row, g_h_col, "Category", summary_header_fmt); g_h_col+=1
        worksheet.write(row, g_h_col, "Count", summary_header_fmt); g_h_col+=1
        worksheet.write(row, g_h_col, "Total Amount", summary_header_fmt); g_h_col+=1
        worksheet.write(row, g_h_col, "Paid Total", summary_header_fmt); g_h_col+=1
        
        if self.report_type == 'daily':
            worksheet.write(row, g_h_col, "Paid Today", summary_header_fmt); g_h_col+=1
            
        worksheet.write(row, g_h_col, "Due Amount", summary_header_fmt); g_h_col+=1
        row += 1
        
        for cat in ['appointment', 'service']:
             if cat in grand_summary:
                val = grand_summary[cat]
                g_d_col = 0
                worksheet.write(row, g_d_col, cat.capitalize(), cell_format); g_d_col+=1
                worksheet.write(row, g_d_col, val['count'], cell_format); g_d_col+=1
                worksheet.write(row, g_d_col, val['amount'], currency_format); g_d_col+=1
                worksheet.write(row, g_d_col, val['paid_total'], currency_format); g_d_col+=1
                
                if self.report_type == 'daily':
                     worksheet.write(row, g_d_col, val['paid_today'], currency_format); g_d_col+=1
                
                worksheet.write(row, g_d_col, val['due'], currency_format); g_d_col+=1
                row += 1
        
        # Overall Total Row in Summary
        t_col = 0
        worksheet.write(row, t_col, "OVERALL TOTAL", subtotal_format); t_col+=1
        worksheet.write(row, t_col, grand_summary['appointment']['count'] + grand_summary['service']['count'], subtotal_format); t_col+=1
        worksheet.write(row, t_col, report_values['total_amount'], subtotal_format); t_col+=1
        worksheet.write(row, t_col, report_values['total_paid_total'], subtotal_format); t_col+=1
        
        if self.report_type == 'daily':
             worksheet.write(row, t_col, report_values['total_paid_today'], subtotal_format); t_col+=1
        
        worksheet.write(row, t_col, report_values['total_due'], subtotal_format); t_col+=1

        workbook.close()
        output.seek(0)
        
        self.excel_file = base64.b64encode(output.read())
        self.excel_filename = f"Daily_Sales_Report_{self.date_from}_{self.date_to}.xlsx"
        
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/?model=hospital.offering.report.wizard&id={self.id}&field=excel_file&download=true&filename={self.excel_filename}',
            'target': 'self',
        }
