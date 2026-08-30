# -*- coding: utf-8 -*-

import base64
import io

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

from ..report.commission_records_list_report import DEFAULT_LEVELS, GROUP_FIELD_LABELS


class CommissionRecordsExportWizard(models.TransientModel):
    """Batch download of commission records — PDF or Excel, nested grouping.

    Why a wizard and not just the Print button: the Print button can only ever
    act on the rows the user has ticked, and the owner wants "download ALL
    commission records" filtered by project/date/status, which is thousands of
    rows nobody is going to tick by hand. The wizard searches instead, so one
    click covers everything matching the filter.
    """
    _name = 'commission.records.export.wizard'
    _description = 'Commission Records Export (PDF / Excel)'

    _ALLOWED_GROUPS = (
        'installment_management.group_installment_manager',
        'installment_management.group_investment_manager',
    )

    # Measured on the live database: 2,198 commission records rendered a 152 MB
    # PDF. That is not a document anyone can open, and building it is exactly
    # the wkhtmltopdf memory load that crashed this server in v56. Excel handled
    # the same 2,198 rows in 250 KB, so the cap points there rather than
    # silently truncating — a report that quietly drops rows is worse than one
    # that refuses.
    _PDF_RECORD_LIMIT = 1000

    # The download must ALSO be ticked for this user. Two conditions, not one:
    # the tier says "this kind of staff may see other people's figures at all",
    # the right says "this particular person may pull the whole list".
    _EXPORT_RIGHT = 'installment_management.group_feature_export_commission_records'

    # ── filters ──────────────────────────────────────────────────────────
    date_from = fields.Date(string='From Date')
    date_to = fields.Date(string='To Date')
    source_type = fields.Selection([
        ('all', 'Investment + Installment'),
        ('investment', 'Investment Only'),
        ('installment', 'Installment Only'),
    ], string='Source', default='all', required=True)
    project_ids = fields.Many2many('project.project', string='Projects',
                                   domain="[('is_real_estate', '=', True)]")
    product_ids = fields.Many2many('product.product', string='Investment Products')
    employee_ids = fields.Many2many('hr.employee', string='Employees')
    designation_ids = fields.Many2many('hr.job', string='Designations')
    state_filter = fields.Selection([
        ('all', 'All Statuses'),
        ('pending', 'Pending only'),
        ('approved', 'Approved only'),
        ('paid', 'Paid only'),
        ('unpaid', 'Not yet paid (pending + approved)'),
    ], string='Status', default='all', required=True)
    stream_types = fields.Char(
        string='Commission Types',
        help='Optional comma-separated technical stream types (e.g. '
             'incharge,special_bonus). Leave empty for every type.')

    # ── grouping ─────────────────────────────────────────────────────────
    # One Boolean per level rather than a single ordered list: checkboxes are
    # what the owner asked for elsewhere in this module and they read far
    # better than an ordered-many2many for a non-technical user. The ORDER is
    # fixed (project -> product -> status -> type -> designation -> employee),
    # which is the order they asked for; ticking fewer boxes just collapses
    # levels out of the middle.
    group_project = fields.Boolean(string='Group by Project', default=True)
    group_product = fields.Boolean(string='then Product', default=True)
    group_state = fields.Boolean(string='then Status', default=True)
    group_stream = fields.Boolean(string='then Commission Type', default=True)
    group_designation = fields.Boolean(string='then Designation', default=True)
    group_employee = fields.Boolean(string='then Employee', default=True)

    report_format = fields.Selection([
        ('pdf', 'PDF'),
        ('xlsx', 'Excel'),
    ], string='Format', default='pdf', required=True)

    xlsx_file = fields.Binary(string='Excel File', readonly=True)
    xlsx_filename = fields.Char(readonly=True)

    # ── access ───────────────────────────────────────────────────────────
    def _check_export_access(self):
        """Same gate as the PDF itself. Checked here as well as in the report
        so a user cannot reach the Excel path — which does not go through
        ir.actions.report at all — around the report's own check."""
        if not self.env.user.has_group(self._EXPORT_RIGHT):
            raise AccessError(_(
                'The "%s" right has been removed from your user. Ask an '
                'administrator to tick it again under Settings > Users > '
                'Extra Rights.'
            ) % self.env.ref(self._EXPORT_RIGHT).name)
        if not any(self.env.user.has_group(g) for g in self._ALLOWED_GROUPS):
            raise AccessError(_(
                'Downloading commission records lists every employee\'s earnings '
                'and is restricted to Sales/Investment Managers and Administrators.'
            ))

    # ── selection ────────────────────────────────────────────────────────
    def _levels(self):
        self.ensure_one()
        flags = {
            'project_id': self.group_project,
            'product_id': self.group_product,
            'state': self.group_state,
            'stream_type': self.group_stream,
            'designation_level': self.group_designation,
            'employee_id': self.group_employee,
        }
        levels = [f for f in DEFAULT_LEVELS if flags.get(f)]
        if not levels:
            raise UserError(_('Tick at least one grouping level.'))
        return levels

    def _domain(self):
        self.ensure_one()
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise UserError(_('From Date cannot be after To Date.'))
        # employee_id set = an employee's earnings. Investor royalty has no
        # employee and belongs on the royalty page, never in this report.
        domain = [('employee_id', '!=', False)]
        if self.date_from:
            domain.append(('date', '>=', self.date_from))
        if self.date_to:
            domain.append(('date', '<=', self.date_to))
        if self.source_type == 'investment':
            domain.append(('investment_record_id', '!=', False))
        elif self.source_type == 'installment':
            domain.append(('installment_plan_id', '!=', False))
        if self.project_ids:
            domain.append(('project_id', 'in', self.project_ids.ids))
        if self.product_ids:
            domain.append(('product_id', 'in', self.product_ids.ids))
        if self.employee_ids:
            domain.append(('employee_id', 'in', self.employee_ids.ids))
        if self.designation_ids:
            domain.append(('designation_level', 'in', self.designation_ids.ids))
        if self.state_filter == 'unpaid':
            domain.append(('state', 'in', ('pending', 'approved')))
        elif self.state_filter != 'all':
            domain.append(('state', '=', self.state_filter))
        if self.stream_types:
            wanted = [s.strip() for s in self.stream_types.split(',') if s.strip()]
            if wanted:
                domain.append(('stream_type', 'in', wanted))
        return domain

    def _records(self):
        self.ensure_one()
        records = self.env['commission.record'].search(self._domain(), order='date, id')
        if not records:
            raise UserError(_('No commission records match these filters.'))
        return records

    # ── entry point ──────────────────────────────────────────────────────
    def action_export(self):
        self.ensure_one()
        self._check_export_access()
        records = self._records()
        if self.report_format == 'pdf' and len(records) > self._PDF_RECORD_LIMIT:
            raise UserError(_(
                'This selection has %(count)s commission records, which would build a '
                'PDF too large to open (roughly %(mb)s MB).\n\n'
                'Either choose Excel — it handles the whole list in well under a '
                'megabyte and can be filtered and pivoted — or narrow the selection '
                'with the date range, project or status filters above. PDF is capped '
                'at %(limit)s records.'
            ) % {'count': len(records), 'mb': max(1, len(records) * 70 // 1024),
                 'limit': self._PDF_RECORD_LIMIT})
        if self.report_format == 'pdf':
            return self.env.ref(
                'installment_management.action_report_commission_records_list'
            ).report_action(records, data={
                'group_by_levels': self._levels(),
                'date_from': str(self.date_from or ''),
                'date_to': str(self.date_to or ''),
            })
        return self._generate_xlsx(records)

    # ── Excel ────────────────────────────────────────────────────────────
    def _generate_xlsx(self, records):
        """Two sheets: a grouped view that mirrors the PDF band-for-band, and
        a flat one-row-per-record sheet. The flat sheet exists because a
        grouped sheet is for reading and a flat sheet is for pivoting — the
        accountant asking for Excel wants the second one."""
        import xlsxwriter

        Report = self.env['report.installment_management.report_commission_records_list']
        levels = self._levels()
        values = Report._get_report_values(records.ids, {'group_by_levels': levels})
        # Invoice numbers come from the report, which resolves them with sudo():
        # a Sales Manager legitimately cannot read account.move.
        invoice_numbers = values['invoice_numbers']

        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer, {'in_memory': True})

        title_fmt = book.add_format({'bold': True, 'font_size': 14})
        sub_fmt = book.add_format({'font_size': 10, 'italic': True, 'font_color': '#555555'})
        head_fmt = book.add_format({'bold': True, 'bg_color': '#1F4E79',
                                    'font_color': 'white', 'border': 1})
        cell_fmt = book.add_format({'border': 1})
        money_fmt = book.add_format({'num_format': '#,##0.00', 'border': 1})
        pct_fmt = book.add_format({'num_format': '0.00"%"', 'border': 1})
        date_fmt = book.add_format({'num_format': 'yyyy-mm-dd', 'border': 1})
        grand_fmt = book.add_format({'bold': True, 'num_format': '#,##0.00',
                                     'border': 1, 'bg_color': '#EAEAEA'})
        grand_lbl = book.add_format({'bold': True, 'border': 1, 'bg_color': '#EAEAEA'})
        # One shade per depth so nesting is visible in a spreadsheet, which
        # has no indentation of its own.
        band_fmts = [book.add_format({'bold': True, 'border': 1, 'bg_color': c})
                     for c in ('#BDD7EE', '#DDEBF7', '#EDF3FA', '#F5F8FC', '#FAFCFE', '#FFFFFF')]
        band_money = [book.add_format({'bold': True, 'num_format': '#,##0.00',
                                       'border': 1, 'bg_color': c})
                      for c in ('#BDD7EE', '#DDEBF7', '#EDF3FA', '#F5F8FC', '#FAFCFE', '#FFFFFF')]

        COLS = ['Reference', 'Date', 'Project', 'Product', 'Employee', 'Designation',
                'Commission Type', 'Source', 'Invoice No.', 'Rate %', 'Base Amount',
                'Gross', 'Deducted', 'Net Payable', 'Status']

        def _row_values(r):
            return [
                r.name or '',
                r.date,
                r.project_id.display_name or '',
                r.product_id.display_name or '',
                r.employee_id.display_name or '',
                r.designation_level.name or '',
                dict(r._fields['stream_type']._description_selection(self.env)).get(
                    r.stream_type) or (r.stream_type or ''),
                (r.investment_record_id.display_name
                 or r.installment_plan_id.display_name or ''),
                invoice_numbers.get(r.id) or '',
                r.commission_rate,
                r.base_amount,
                r.commission_amount,
                r.deduction_amount + r.administration_deduction_amount,
                r.net_amount,
                dict(r._fields['state']._description_selection(self.env)).get(
                    r.state) or (r.state or ''),
            ]

        def _write_row(sheet, row, r):
            vals = _row_values(r)
            for col, val in enumerate(vals):
                if col == 1 and val:
                    sheet.write_datetime(row, col, fields.Datetime.to_datetime(val), date_fmt)
                elif col == 9:
                    sheet.write_number(row, col, val or 0.0, pct_fmt)
                elif col in (10, 11, 12, 13):
                    sheet.write_number(row, col, val or 0.0, money_fmt)
                else:
                    sheet.write(row, col, val, cell_fmt)

        # ── sheet 1: grouped, mirroring the PDF ──
        grouped = book.add_worksheet('Grouped')
        grouped.write(0, 0, 'Commission Records', title_fmt)
        grouped.write(1, 0, 'Grouped by %s%s' % (
            values['group_by_label'],
            ('  |  %s to %s' % (self.date_from or 'start', self.date_to or 'today'))
            if (self.date_from or self.date_to) else ''), sub_fmt)
        if not values['can_read_accounting']:
            grouped.write(2, 0, 'Invoice No. is blank: your user has no Accounting access. '
                                'Ask an administrator for Accounting > Billing.', sub_fmt)
        row = 3
        for col, name in enumerate(COLS):
            grouped.write(row, col, name, head_fmt)
        row += 1

        def _emit(nodes):
            nonlocal row
            for node in nodes:
                fmt = band_fmts[min(node['depth'], len(band_fmts) - 1)]
                mfmt = band_money[min(node['depth'], len(band_money) - 1)]
                grouped.write(row, 0, '%s%s: %s' % ('    ' * node['depth'],
                                                    node['field_label'], node['label']), fmt)
                for col in range(1, 11):
                    grouped.write(row, col, '', fmt)
                grouped.write_number(row, 11, node['gross'], mfmt)
                grouped.write_number(row, 12, node['deduction'], mfmt)
                grouped.write_number(row, 13, node['net'], mfmt)
                grouped.write(row, 14, '%d rec · %.1f%%' % (node['count'], node['share']), fmt)
                row += 1
                if node['children']:
                    _emit(node['children'])
                else:
                    for r in node['records']:
                        _write_row(grouped, row, r)
                        row += 1

        _emit(values['nodes'])

        row += 1
        grouped.write(row, 0, 'GRAND TOTAL (%d records)' % len(records), grand_lbl)
        for col in range(1, 11):
            grouped.write(row, col, '', grand_lbl)
        grouped.write_number(row, 11, values['grand_gross'], grand_fmt)
        grouped.write_number(row, 12, values['grand_deduction'], grand_fmt)
        grouped.write_number(row, 13, values['grand_net'], grand_fmt)
        grouped.write(row, 14, '', grand_lbl)
        grouped.set_column(0, 0, 34)
        grouped.set_column(1, 1, 12)
        grouped.set_column(2, 8, 24)
        grouped.set_column(9, 14, 15)
        grouped.freeze_panes(4, 0)

        # ── sheet 2: flat, for pivoting ──
        flat = book.add_worksheet('All Records')
        for col, name in enumerate(COLS):
            flat.write(0, col, name, head_fmt)
        frow = 1
        for r in records:
            _write_row(flat, frow, r)
            frow += 1
        flat.set_column(0, 0, 16)
        flat.set_column(1, 1, 12)
        flat.set_column(2, 8, 24)
        flat.set_column(9, 14, 15)
        flat.freeze_panes(1, 0)
        flat.autofilter(0, 0, max(frow - 1, 1), len(COLS) - 1)

        book.close()
        filename = 'commission_records_%s.xlsx' % fields.Date.context_today(self)
        self.write({'xlsx_file': base64.b64encode(buffer.getvalue()),
                    'xlsx_filename': filename})
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/xlsx_file/%s?download=true' % (
                self._name, self.id, filename),
            'target': 'self',
        }
