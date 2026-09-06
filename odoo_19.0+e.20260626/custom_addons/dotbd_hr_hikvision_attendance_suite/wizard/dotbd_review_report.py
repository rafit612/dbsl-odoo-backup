# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Attendance Review — history report (XLSX + PDF)
#
#    HR can export what was flagged / approved / corrected over a period,
#    employee- or department-wise, to show the admin team. Read-only over
#    hr.attendance review fields; payroll untouched.
#
################################################################################
import datetime
from odoo import api, fields, models, _
from odoo.exceptions import UserError


class DotbdReviewReport(models.TransientModel):
    _name = 'dotbd.review.report'
    _description = 'Attendance Review History Report'

    date_from = fields.Date(
        required=True,
        default=lambda s: fields.Date.context_today(s).replace(day=1))
    date_to = fields.Date(
        required=True, default=fields.Date.context_today)
    employee_ids = fields.Many2many(
        'hr.employee', string='Employees',
        help='Leave empty for all employees.')
    department_ids = fields.Many2many(
        'hr.department', string='Departments',
        help='Leave empty for all departments.')
    state_filter = fields.Selection([
        ('all', 'All (Pending + Approved + Corrected)'),
        ('pending', 'Pending Review'),
        ('approved', 'Approved'),
        ('corrected', 'Corrected'),
    ], required=True, default='all', string='Status')
    group_by = fields.Selection([
        ('employee', 'Employee'),
        ('department', 'Department'),
        ('date', 'Date'),
    ], required=True, default='employee', string='Group By')

    # ── data collection ──────────────────────────────────────────────────────
    def _get_records(self):
        self.ensure_one()
        if self.date_to < self.date_from:
            raise UserError(_('End date must be on or after start date.'))
        Att = self.env['hr.attendance'].sudo()
        start = datetime.datetime.combine(self.date_from, datetime.time.min)
        end = datetime.datetime.combine(
            self.date_to + datetime.timedelta(days=1), datetime.time.min)
        dom = [('check_in', '>=', start), ('check_in', '<', end)]
        if self.state_filter == 'pending':
            dom.append(('dotbd_needs_review', '=', True))
        elif self.state_filter in ('approved', 'corrected'):
            dom.append(('dotbd_review_state', '=', self.state_filter))
        else:
            dom += ['|', ('dotbd_needs_review', '=', True),
                    ('dotbd_review_state', '!=', False)]
        if self.employee_ids:
            dom.append(('employee_id', 'in', self.employee_ids.ids))
        if self.department_ids:
            dom.append(('employee_id.department_id', 'in', self.department_ids.ids))
        return Att.search(dom, order='check_in')

    def _fmt_dt(self, dt):
        if not dt:
            return ''
        return fields.Datetime.context_timestamp(self, dt).strftime('%Y-%m-%d %H:%M')

    def _line_vals(self, rec):
        sel = dict(rec._fields['dotbd_flag_reason'].selection)
        csel = dict(rec._fields['dotbd_close_type'].selection) \
            if 'dotbd_close_type' in rec._fields else {}
        state = 'Pending' if rec.dotbd_needs_review else (
            dict(rec._fields['dotbd_review_state'].selection).get(
                rec.dotbd_review_state, rec.dotbd_review_state or ''))
        return {
            'date': self._fmt_dt(rec.check_in)[:10],
            'employee': rec.employee_id.name or '',
            'department': rec.employee_id.department_id.name or _('No Department'),
            'check_in': self._fmt_dt(rec.check_in),
            'check_out': self._fmt_dt(rec.check_out),
            'worked': '%.2f' % (rec.worked_hours or 0.0),
            'reason': sel.get(rec.dotbd_flag_reason, rec.dotbd_flag_reason or ''),
            'close_type': csel.get(rec.dotbd_close_type, rec.dotbd_close_type or ''),
            'state': state,
            'reviewed_by': rec.dotbd_reviewed_by.name or '',
            'reviewed_on': self._fmt_dt(rec.dotbd_reviewed_on),
            'orig_in': self._fmt_dt(rec.dotbd_original_check_in),
            'orig_out': self._fmt_dt(rec.dotbd_original_check_out),
            'note': rec.dotbd_flag_note or '',
        }

    def _group_key(self, rec):
        if self.group_by == 'employee':
            return rec.employee_id.name or ''
        if self.group_by == 'department':
            return rec.employee_id.department_id.name or _('No Department')
        return str(fields.Datetime.context_timestamp(self, rec.check_in).date())

    def _prepare_data(self):
        """Grouped lines + per-group and overall summaries for XLSX/PDF."""
        self.ensure_one()
        records = self._get_records()
        groups = {}
        overall = {'total': 0, 'pending': 0, 'approved': 0, 'corrected': 0}
        for rec in records:
            key = self._group_key(rec)
            grp = groups.setdefault(key, {
                'label': key, 'lines': [],
                'pending': 0, 'approved': 0, 'corrected': 0})
            vals = self._line_vals(rec)
            grp['lines'].append(vals)
            overall['total'] += 1
            state_key = ('pending' if rec.dotbd_needs_review
                         else (rec.dotbd_review_state or 'pending'))
            if state_key in grp:
                grp[state_key] += 1
                overall[state_key] += 1
        glist = [groups[k] for k in sorted(groups)]
        sf = dict(self._fields['state_filter'].selection)[self.state_filter]
        gb = dict(self._fields['group_by'].selection)[self.group_by]
        return {
            'title': _('Attendance Review History'),
            'company_name': self.env.company.name,
            'span': '%s → %s' % (self.date_from, self.date_to),
            'state_label': sf,
            'group_label': gb,
            'groups': glist,
            'overall': overall,
        }

    # ── XLSX ─────────────────────────────────────────────────────────────────
    def action_export_xlsx(self):
        import io
        import base64
        try:
            import xlsxwriter
        except ImportError:
            raise UserError(_('Python package "xlsxwriter" is required.'))
        data = self._prepare_data()
        output = io.BytesIO()
        wb = xlsxwriter.Workbook(output, {'in_memory': True})
        ws = wb.add_worksheet('Review History')
        title_fmt = wb.add_format({'bold': True, 'font_size': 14})
        sub_fmt = wb.add_format({'font_color': '#666666'})
        grp_fmt = wb.add_format({'bold': True, 'bg_color': '#6b4f9e',
                                 'font_color': 'white', 'border': 1})
        head = wb.add_format({'bold': True, 'bg_color': '#f0f0f0', 'border': 1,
                              'text_wrap': True})
        cell = wb.add_format({'border': 1})
        wrap = wb.add_format({'border': 1, 'text_wrap': True})
        cols = [(_('Date'), 11), (_('Employee'), 22), (_('Department'), 16),
                (_('Check In'), 16), (_('Check Out'), 16), (_('Worked (h)'), 9),
                (_('Reason'), 24), (_('Close Type'), 22), (_('Status'), 10),
                (_('Reviewed By'), 16), (_('Reviewed On'), 16),
                (_('Original In'), 16), (_('Original Out'), 16), (_('Note'), 40)]
        keys = ['date', 'employee', 'department', 'check_in', 'check_out',
                'worked', 'reason', 'close_type', 'state', 'reviewed_by',
                'reviewed_on', 'orig_in', 'orig_out', 'note']
        ws.write(0, 0, '%s — %s' % (data['company_name'], data['title']), title_fmt)
        ws.write(1, 0, _('Period: %s   |   Status: %s   |   Grouped by: %s') % (
            data['span'], data['state_label'], data['group_label']), sub_fmt)
        ov = data['overall']
        ws.write(2, 0, _('Total: %s   Pending: %s   Approved: %s   Corrected: %s') % (
            ov['total'], ov['pending'], ov['approved'], ov['corrected']), sub_fmt)
        r = 4
        for c, (label, width) in enumerate(cols):
            ws.write(r, c, label, head)
            ws.set_column(c, c, width)
        ws.freeze_panes(r + 1, 0)
        r += 1
        for grp in data['groups']:
            ws.merge_range(r, 0, r, len(cols) - 1,
                           '%s   (%s pending / %s approved / %s corrected)' % (
                               grp['label'], grp['pending'], grp['approved'],
                               grp['corrected']), grp_fmt)
            r += 1
            for ln in grp['lines']:
                for c, k in enumerate(keys):
                    ws.write(r, c, ln[k], wrap if k == 'note' else cell)
                r += 1
        wb.close()
        output.seek(0)
        att = self.env['ir.attachment'].create({
            'name': 'Review_History_%s_%s.xlsx' % (self.date_from, self.date_to),
            'type': 'binary',
            'datas': base64.b64encode(output.read()),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {'type': 'ir.actions.act_url',
                'url': '/web/content/%s?download=true' % att.id,
                'target': 'self'}

    # ── PDF ──────────────────────────────────────────────────────────────────
    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref(
            'dotbd_hr_hikvision_attendance_suite.action_report_dotbd_review_history'
        ).report_action(self)


class ReportReviewHistory(models.AbstractModel):
    _name = 'report.dotbd_hr_hikvision_attendance_suite.review_history'
    _description = 'Attendance Review History PDF'

    @api.model
    def _get_report_values(self, docids, data=None):
        wiz = self.env['dotbd.review.report'].browse(docids)[:1]
        vals = wiz._prepare_data()
        return {'doc_ids': docids, 'doc_model': 'dotbd.review.report',
                'docs': wiz, **vals}
