# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Plan 1: Roster / shift schedule
#
################################################################################
import datetime
import pytz
from odoo import api, fields, models, _
from odoo.exceptions import ValidationError

WEEKDAYS = [('0', 'Monday'), ('1', 'Tuesday'), ('2', 'Wednesday'),
            ('3', 'Thursday'), ('4', 'Friday'), ('5', 'Saturday'), ('6', 'Sunday')]

# Short weekday labels (Mon..Sun) indexed by Python weekday() (0 = Monday)
WD_SHORT = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
# Boolean field names on dotbd.shift.template, one per weekday (Mon..Sun)
WD_FIELDS = ['work_mon', 'work_tue', 'work_wed', 'work_thu',
             'work_fri', 'work_sat', 'work_sun']


def _float_to_hm(value):
    """0.0..24.0 float hour -> (h, m) tuple, safe."""
    value = max(0.0, min(float(value or 0.0), 47.99))
    h = int(value)
    m = int(round((value - h) * 60))
    if m == 60:
        h, m = h + 1, 0
    return h, m


class DotbdShiftTemplate(models.Model):
    """A reusable named shift time block (e.g. Morning 09:00–17:00, Night 22:00–06:00)."""
    _name = 'dotbd.shift.template'
    _description = 'Roster Shift Template'
    _order = 'hour_from, name'

    name = fields.Char(required=True)
    hour_from = fields.Float(string='Start (HH.MM 24h)', required=True, default=9.0,
                             help='Shift start hour in 24h float form: 9.5 = 09:30.')
    hour_to = fields.Float(string='End (HH.MM 24h)', required=True, default=17.0,
                           help='Shift end hour. If End <= Start the shift crosses midnight '
                                '(e.g. 22.0 -> 6.0 is a night shift ending next day).')
    crosses_midnight = fields.Boolean(compute='_compute_crosses_midnight', store=True)
    duration_hours = fields.Float(compute='_compute_crosses_midnight', store=True,
                                  string='Length (h)')
    color = fields.Integer(default=0)
    company_id = fields.Many2one('res.company', default=lambda s: s.env.company)
    active = fields.Boolean(default=True)

    # A flexible shift still runs on given WEEKDAYS and targets a TOTAL number
    # of hours per day, but has no fixed clock-in / clock-out time — the
    # employee may come and go freely (paid hourly / on-demand).
    is_flexible = fields.Boolean(
        string='Flexible (no fixed start/end time)',
        help='Tick for on-demand / hourly staff. Keep the Days of Week and set a '
             'Total Hours target, but no fixed start/end time. Auto-close for these '
             'employees uses their last real punch, and the Working Schedule (where '
             'supported) becomes a flexible calendar with these hours.')
    flex_hours = fields.Float(
        string='Total Hours / Day', default=8.0,
        help='Expected working hours per day for a flexible shift (no fixed '
             'start/end). Used for the Working Schedule and shown on the roster.')

    # Which weekdays this shift applies to (both static and flexible). Used by
    # the "By Shift Template Days" generator mode and shown for clarity.
    work_mon = fields.Boolean(string='Mon', default=True)
    work_tue = fields.Boolean(string='Tue', default=True)
    work_wed = fields.Boolean(string='Wed', default=True)
    work_thu = fields.Boolean(string='Thu', default=True)
    work_fri = fields.Boolean(string='Fri', default=True)
    work_sat = fields.Boolean(string='Sat', default=False)
    work_sun = fields.Boolean(string='Sun', default=False)
    weekday_label = fields.Char(compute='_compute_weekday_label', string='Days')

    @api.depends('is_flexible', 'flex_hours', 'work_mon', 'work_tue', 'work_wed',
                 'work_thu', 'work_fri', 'work_sat', 'work_sun')
    def _compute_weekday_label(self):
        for rec in self:
            days = [WD_SHORT[i] for i, f in enumerate(WD_FIELDS) if rec[f]]
            label = ', '.join(days) if days else _('(no days)')
            if rec.is_flexible:
                label += _(' · flexible %gh') % (rec.flex_hours or 0.0)
            rec.weekday_label = label

    def _active_weekdays(self):
        """Return the set of Python weekday ints (0=Mon) this template covers
        (applies to both static and flexible shifts)."""
        self.ensure_one()
        return {i for i, f in enumerate(WD_FIELDS) if self[f]}

    @api.depends('hour_from', 'hour_to')
    def _compute_crosses_midnight(self):
        for rec in self:
            rec.crosses_midnight = rec.hour_to <= rec.hour_from
            span = (rec.hour_to + 24.0 - rec.hour_from) if rec.hour_to <= rec.hour_from \
                else (rec.hour_to - rec.hour_from)
            rec.duration_hours = round(span, 2)

    @api.constrains('hour_from', 'hour_to', 'is_flexible')
    def _check_hours(self):
        for rec in self:
            if rec.is_flexible:
                continue
            if not (0.0 <= rec.hour_from < 24.0) or not (0.0 <= rec.hour_to < 24.0):
                raise ValidationError(_('Shift hours must be between 0.00 and 23.59.'))

    def name_get(self):
        res = []
        for r in self:
            if r.is_flexible:
                res.append((r.id, '%s [%s %gh]' % (r.name, _('Flexible'), r.flex_hours or 0.0)))
                continue
            fh, fm = _float_to_hm(r.hour_from)
            th, tm = _float_to_hm(r.hour_to)
            tag = ' (+1)' if r.crosses_midnight else ''
            res.append((r.id, '%s [%02d:%02d–%02d:%02d%s]' % (r.name, fh, fm, th, tm, tag)))
        return res


class DotbdRosterLine(models.Model):
    """One employee's expected shift on one calendar date. Source of truth for
    the roster; Plan 3 reads it to bound auto-close and pairing. History is kept
    (past lines are not deleted)."""
    _name = 'dotbd.roster.line'
    _description = 'Roster Line'
    _order = 'date desc, employee_id'

    employee_id = fields.Many2one('hr.employee', required=True, ondelete='cascade', index=True)
    date = fields.Date(required=True, index=True, default=fields.Date.context_today)
    shift_template_id = fields.Many2one('dotbd.shift.template', string='Shift')
    hour_from = fields.Float(string='Start', required=True, default=9.0)
    hour_to = fields.Float(string='End', required=True, default=17.0)
    is_flexible = fields.Boolean(help='Flexible day — no fixed start/end; auto-close '
                                 'uses the last real punch.')
    flex_hours = fields.Float(string='Total Hours', help='Expected hours for a flexible day.')
    crosses_midnight = fields.Boolean(compute='_compute_flags', store=True)
    weekday = fields.Selection(WEEKDAYS, compute='_compute_flags', store=True)
    company_id = fields.Many2one('res.company', related='employee_id.company_id',
                                 store=True, index=True)
    note = fields.Char()
    color = fields.Integer(related='shift_template_id.color')

    _sql_constraints = [
        ('uniq_emp_date', 'unique(employee_id, date)',
         'This employee already has a roster shift on that date.'),
    ]

    @api.depends('date', 'hour_from', 'hour_to', 'is_flexible')
    def _compute_flags(self):
        for rec in self:
            rec.crosses_midnight = (not rec.is_flexible) and rec.hour_to <= rec.hour_from
            rec.weekday = str(rec.date.weekday()) if rec.date else False

    @api.onchange('shift_template_id')
    def _onchange_shift_template(self):
        tpl = self.shift_template_id
        if tpl:
            self.is_flexible = tpl.is_flexible
            if tpl.is_flexible:
                self.flex_hours = tpl.flex_hours
                self.hour_from = 0.0
                self.hour_to = 0.0
            else:
                self.hour_from = tpl.hour_from
                self.hour_to = tpl.hour_to

    @api.constrains('hour_from', 'hour_to')
    def _check_hours(self):
        for rec in self:
            if not (0.0 <= rec.hour_from < 24.0) or not (0.0 <= rec.hour_to < 24.0):
                raise ValidationError(_('Roster hours must be between 0.00 and 23.59.'))

    def name_get(self):
        res = []
        for r in self:
            if r.is_flexible:
                res.append((r.id, '%s %s %s'
                            % (r.employee_id.name or '', r.date or '',
                               _('Flexible %gh') % (r.flex_hours or 0.0))))
                continue
            fh, fm = _float_to_hm(r.hour_from)
            th, tm = _float_to_hm(r.hour_to)
            res.append((r.id, '%s %s %02d:%02d–%02d:%02d'
                        % (r.employee_id.name or '', r.date or '', fh, fm, th, tm)))
        return res

    # ---- Plan 3 helper: shift window in naive UTC for a given tz ----
    def _window_utc(self, tz):
        """Return (start_utc, end_utc) naive UTC for this roster line, using
        timezone ``tz`` (pytz). Handles shifts crossing midnight."""
        self.ensure_one()
        fh, fm = _float_to_hm(self.hour_from)
        th, tm = _float_to_hm(self.hour_to)
        start_local = tz.localize(datetime.datetime.combine(
            self.date, datetime.time(fh, fm)))
        end_date = self.date + datetime.timedelta(days=1) if self.crosses_midnight else self.date
        end_local = tz.localize(datetime.datetime.combine(end_date, datetime.time(th, tm)))
        start_utc = start_local.astimezone(pytz.UTC).replace(tzinfo=None)
        end_utc = end_local.astimezone(pytz.UTC).replace(tzinfo=None)
        return start_utc, end_utc

    # ---- Grid matrix helpers (shared by XLSX + PDF) --------------------------
    @staticmethod
    def _cell_text(line):
        """Short shift label for a grid cell, e.g. 'Day\\n10:00–18:00' or
        'Flex\\n8h' for a flexible day."""
        name = line.shift_template_id.name or ''
        if line.is_flexible:
            body = _('Flexible %gh') % (line.flex_hours or 0.0)
        else:
            fh, fm = _float_to_hm(line.hour_from)
            th, tm = _float_to_hm(line.hour_to)
            tag = ' (+1)' if line.crosses_midnight else ''
            body = '%02d:%02d–%02d:%02d%s' % (fh, fm, th, tm, tag)
        return (name + '\n' + body) if name else body

    def _roster_matrix(self):
        """Build the duty-roster grid from these lines (or all lines).
        Returns (employees_recordset_sorted, dates_sorted, cell_map) where
        cell_map is {(employee_id, date): roster_line}."""
        records = self or self.search([])
        employees = records.mapped('employee_id').sorted(lambda e: e.name or '')
        dates = sorted(set(records.mapped('date')))
        cell_map = {}
        for ln in records:
            cell_map[(ln.employee_id.id, ln.date)] = ln
        return employees, dates, cell_map

    def _roster_matrix_data(self):
        """Structured grid for the QWeb PDF template (JSON-friendly)."""
        employees, dates, cell_map = self._roster_matrix()
        columns = [{'weekday': WD_SHORT[d.weekday()],
                    'date': d.strftime('%d %b')} for d in dates]
        rows = []
        for emp in employees:
            cells = []
            for d in dates:
                ln = cell_map.get((emp.id, d))
                if ln:
                    cells.append({'text': self._cell_text(ln),
                                  'name': ln.shift_template_id.name or '',
                                  'off': False})
                else:
                    cells.append({'text': '—', 'name': '', 'off': True})
            rows.append({'employee': emp.name or '', 'cells': cells})
        span = ''
        if dates:
            span = '%s → %s' % (dates[0].strftime('%d %b %Y'),
                                dates[-1].strftime('%d %b %Y'))
        return {
            'title': _('Staff Duty Roster'),
            'company_name': self.env.company.name,
            'span': span,
            'columns': columns,
            'rows': rows,
        }

    def action_export_xlsx(self):
        """Export the selected/filtered roster as a duty-roster GRID (employees
        as rows, dates as columns) — the classic staff-duty-roster layout.
        xlsx handles large datasets far better than batch PDF (wkhtmltopdf)."""
        import io
        import base64
        try:
            import xlsxwriter
        except ImportError:
            from odoo.exceptions import UserError
            raise UserError(_('Python package "xlsxwriter" is required for XLSX export.'))

        employees, dates, cell_map = self._roster_matrix()
        output = io.BytesIO()
        wb = xlsxwriter.Workbook(output, {'in_memory': True, 'remove_timezone': True})
        ws = wb.add_worksheet('Roster')
        title_fmt = wb.add_format({'bold': True, 'font_size': 15, 'align': 'center'})
        sub_fmt = wb.add_format({'align': 'center', 'font_color': '#666666'})
        head = wb.add_format({'bold': True, 'bg_color': '#6b4f9e', 'font_color': 'white',
                              'border': 1, 'align': 'center', 'valign': 'vcenter',
                              'text_wrap': True})
        emp_fmt = wb.add_format({'bold': True, 'border': 1, 'valign': 'vcenter'})
        cell = wb.add_format({'border': 1, 'align': 'center', 'valign': 'vcenter',
                              'text_wrap': True})
        off_fmt = wb.add_format({'border': 1, 'align': 'center', 'valign': 'vcenter',
                                 'font_color': '#bbbbbb'})

        ncols = 1 + len(dates)
        last_col = max(1, ncols - 1)
        ws.merge_range(0, 0, 0, last_col, self.env.company.name or 'Staff Duty Roster', title_fmt)
        if dates:
            span = '%s  —  %s' % (dates[0].strftime('%d %b %Y'), dates[-1].strftime('%d %b %Y'))
            ws.merge_range(1, 0, 1, last_col, _('Staff Duty Roster   (%s)') % span, sub_fmt)
        hdr_row = 3
        ws.write(hdr_row, 0, _('Employee'), head)
        ws.set_column(0, 0, 26)
        for c, d in enumerate(dates, start=1):
            ws.write(hdr_row, c, '%s\n%s' % (WD_SHORT[d.weekday()], d.strftime('%d %b')), head)
            ws.set_column(c, c, 14)
        ws.set_row(hdr_row, 30)
        for r, emp in enumerate(employees, start=hdr_row + 1):
            ws.set_row(r, 26)
            ws.write(r, 0, emp.name or '', emp_fmt)
            for c, d in enumerate(dates, start=1):
                ln = cell_map.get((emp.id, d))
                if ln:
                    ws.write(r, c, self._cell_text(ln).replace('\n', ' '), cell)
                else:
                    ws.write(r, c, '—', off_fmt)
        ws.freeze_panes(hdr_row + 1, 1)
        wb.close()
        output.seek(0)
        data = base64.b64encode(output.read())
        att = self.env['ir.attachment'].create({
            'name': 'Roster_%s.xlsx' % fields.Date.context_today(self),
            'type': 'binary', 'datas': data,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % att.id,
            'target': 'self',
        }

    def action_print_pdf(self):
        """Print the roster grid as a PDF (duty-roster layout)."""
        records = self or self.search([])
        return self.env.ref(
            'dotbd_hr_zk_attendance_suite.action_report_dotbd_roster'
        ).report_action(records)

    @api.model
    def _find_for_checkin(self, employee, check_in_utc, tz):
        """Return (start_utc, end_utc) of the roster shift that contains
        ``check_in_utc`` (naive UTC) for ``employee``, or None. Checks the
        check-in's local date and the previous day (night shift roll-over)."""
        if check_in_utc.tzinfo is not None:
            check_in_utc = check_in_utc.astimezone(pytz.UTC).replace(tzinfo=None)
        local_date = pytz.UTC.localize(check_in_utc).astimezone(tz).date()
        lines = self.sudo().search([
            ('employee_id', '=', employee.id),
            ('date', 'in', [local_date, local_date - datetime.timedelta(days=1)]),
        ])
        # Prefer the line whose window actually contains the check-in; else the
        # same-day line.
        same_day = None
        for line in lines:
            if line.is_flexible:
                continue  # flexible day has no fixed window → close on last punch
            s, e = line._window_utc(tz)
            if s <= check_in_utc <= e:
                return s, e
            if line.date == local_date:
                same_day = (s, e)
        return same_day


class ReportRosterGrid(models.AbstractModel):
    """QWeb PDF backend for the duty-roster grid report."""
    _name = 'report.dotbd_hr_zk_attendance_suite.report_roster_grid'
    _description = 'Roster Grid Report'

    @api.model
    def _get_report_values(self, docids, data=None):
        lines = self.env['dotbd.roster.line'].browse(docids or [])
        matrix = lines._roster_matrix_data()
        return {
            'doc_ids': docids,
            'doc_model': 'dotbd.roster.line',
            'docs': lines,
            **matrix,
        }
