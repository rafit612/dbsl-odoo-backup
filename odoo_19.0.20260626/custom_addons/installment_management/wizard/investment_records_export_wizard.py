# -*- coding: utf-8 -*-

import base64
import io

from odoo import _, fields, models
from odoo.exceptions import AccessError, UserError

from ..report.investment_records_list_report import GROUP_FIELD_LABELS


class InvestmentRecordsExportWizard(models.TransientModel):
    """Batch download of investment plans — PDF or Excel.

    Reachable two ways, both of which the owner asked for:
      * the Investment > Reporting menu, where the filters select the records
        (this is the only way to get "ALL plans" without ticking thousands of
        rows by hand), and
      * the list view's Action menu on a ticked selection, which pre-loads
        those records instead of searching.
    """
    _name = 'investment.records.export.wizard'
    _description = 'Investment Plans Export (PDF / Excel)'

    _ALLOWED_GROUPS = (
        'installment_management.group_investment_manager',
        'installment_management.group_installment_manager',
    )

    # Same reasoning as the commission export: measured at roughly 120 KB of PDF
    # per plan on the live database, so a few hundred plans is already an
    # unopenable file. Excel has no such problem.
    _PDF_RECORD_LIMIT = 500

    # The download must ALSO be ticked for this user. Two conditions, not one:
    # the tier says "this kind of staff may see other people's figures at all",
    # the right says "this particular person may pull the whole list".
    _EXPORT_RIGHT = 'installment_management.group_feature_export_investment_records'

    use_selection = fields.Boolean(
        string='Only the plans I selected', default=False,
        help='Ticked: export exactly the rows selected in the list. '
             'Unticked: export everything matching the filters below.')
    selected_ids = fields.Many2many('investment.record', string='Selected Plans')

    date_from = fields.Date(string='From Date', help='On the plan start date.')
    date_to = fields.Date(string='To Date')
    project_ids = fields.Many2many('project.project', string='Projects',
                                   domain="[('is_real_estate', '=', True)]")
    product_ids = fields.Many2many('product.product', string='Investment Products')
    partner_ids = fields.Many2many('res.partner', string='Investors')
    referrer_ids = fields.Many2many('hr.employee', string='Referred By')
    state_filter = fields.Selection([
        ('all', 'All Statuses'),
        ('draft', 'Draft only'),
        ('confirmed', 'Confirmed only'),
        ('active', 'Active only'),
        ('matured', 'Matured only'),
        ('live', 'Live (confirmed + active)'),
    ], string='Status', default='all', required=True)
    funding_filter = fields.Selection([
        ('all', 'Any'),
        ('posted', 'Funding posted'),
        ('not_posted', 'Funding not posted'),
    ], string='Funding', default='all', required=True)

    group_by = fields.Selection(
        [(key, label) for key, label in GROUP_FIELD_LABELS.items()],
        string='Group By', default='project_id', required=True)
    show_funding = fields.Boolean(
        string='Include journal & bank/MFS details', default=True,
        help='Untick for a copy that can be shared more widely — it then '
             'carries no account numbers or transaction IDs.')

    report_format = fields.Selection([
        ('pdf', 'PDF'),
        ('xlsx', 'Excel'),
    ], string='Format', default='xlsx', required=True)

    xlsx_file = fields.Binary(string='Excel File', readonly=True)
    xlsx_filename = fields.Char(readonly=True)

    def _check_export_access(self):
        """Checked here as well as in the report, because the Excel path never
        goes through ir.actions.report and would otherwise skip that gate."""
        if not self.env.user.has_group(self._EXPORT_RIGHT):
            raise AccessError(_(
                'The "%s" right has been removed from your user. Ask an '
                'administrator to tick it again under Settings > Users > '
                'Extra Rights.'
            ) % self.env.ref(self._EXPORT_RIGHT).name)
        if not any(self.env.user.has_group(g) for g in self._ALLOWED_GROUPS):
            raise AccessError(_(
                'Downloading investment plans exposes every investor\'s amount, '
                'funding journal and bank/MFS details, and is restricted to '
                'Sales/Investment Managers and Administrators.'
            ))

    def _domain(self):
        self.ensure_one()
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise UserError(_('From Date cannot be after To Date.'))
        domain = []
        if self.date_from:
            domain.append(('start_date', '>=', self.date_from))
        if self.date_to:
            domain.append(('start_date', '<=', self.date_to))
        if self.project_ids:
            domain.append(('project_id', 'in', self.project_ids.ids))
        if self.product_ids:
            domain.append(('product_id', 'in', self.product_ids.ids))
        if self.partner_ids:
            domain.append(('partner_id', 'in', self.partner_ids.ids))
        if self.referrer_ids:
            domain.append(('referrer_employee_id', 'in', self.referrer_ids.ids))
        if self.state_filter == 'live':
            domain.append(('state', 'in', ('confirmed', 'active')))
        elif self.state_filter != 'all':
            domain.append(('state', '=', self.state_filter))
        if self.funding_filter == 'posted':
            domain.append(('funding_status', '=', 'posted'))
        elif self.funding_filter == 'not_posted':
            domain.append(('funding_status', '!=', 'posted'))
        return domain

    def _records(self):
        self.ensure_one()
        if self.use_selection:
            records = self.selected_ids
            if not records:
                raise UserError(_(
                    'You chose "only the plans I selected" but nothing was '
                    'selected. Untick that box to export by filter instead.'))
        else:
            records = self.env['investment.record'].search(self._domain(), order='id')
            if not records:
                raise UserError(_('No investment plans match these filters.'))
        return records

    def action_export(self):
        self.ensure_one()
        self._check_export_access()
        records = self._records()
        data = {
            'group_by': self.group_by,
            'show_funding': self.show_funding,
            'date_from': str(self.date_from or ''),
            'date_to': str(self.date_to or ''),
        }
        if self.report_format == 'pdf' and len(records) > self._PDF_RECORD_LIMIT:
            raise UserError(_(
                'This selection has %(count)s investment plans, which would build a '
                'PDF too large to open (roughly %(mb)s MB).\n\n'
                'Choose Excel instead — it handles the whole list in a few hundred '
                'kilobytes — or narrow the selection with the filters above. PDF is '
                'capped at %(limit)s plans.'
            ) % {'count': len(records), 'mb': max(1, len(records) * 120 // 1024),
                 'limit': self._PDF_RECORD_LIMIT})
        if self.report_format == 'pdf':
            return self.env.ref(
                'installment_management.action_report_investment_records_list'
            ).report_action(records, data=data)
        return self._generate_xlsx(records, data)

    # ── Excel ────────────────────────────────────────────────────────────
    def _generate_xlsx(self, records, data):
        import xlsxwriter

        Report = self.env['report.installment_management.report_investment_records_list']
        values = Report._get_report_values(records.ids, data)
        # Accounting display names, resolved with sudo() in the report — a
        # Sales Manager has no account.journal / account.move read access.
        funding_info = values['funding_info']

        buffer = io.BytesIO()
        book = xlsxwriter.Workbook(buffer, {'in_memory': True})

        title_fmt = book.add_format({'bold': True, 'font_size': 14})
        sub_fmt = book.add_format({'font_size': 10, 'italic': True, 'font_color': '#555555'})
        head_fmt = book.add_format({'bold': True, 'bg_color': '#1F4E79',
                                    'font_color': 'white', 'border': 1})
        cell_fmt = book.add_format({'border': 1})
        money_fmt = book.add_format({'num_format': '#,##0.00', 'border': 1})
        pct_fmt = book.add_format({'num_format': '0.00"%"', 'border': 1})
        int_fmt = book.add_format({'num_format': '0', 'border': 1})
        date_fmt = book.add_format({'num_format': 'yyyy-mm-dd', 'border': 1})
        band_fmt = book.add_format({'bold': True, 'border': 1, 'bg_color': '#BDD7EE'})
        band_money = book.add_format({'bold': True, 'num_format': '#,##0.00',
                                      'border': 1, 'bg_color': '#BDD7EE'})
        grand_lbl = book.add_format({'bold': True, 'border': 1, 'bg_color': '#EAEAEA'})
        grand_fmt = book.add_format({'bold': True, 'num_format': '#,##0.00',
                                     'border': 1, 'bg_color': '#EAEAEA'})

        COLS = ['Reference', 'Investor', 'Customer ID', 'Investor Phone', 'Project', 'Product',
                'Referred By', 'Referrer Designation', 'Amount', 'Tenure (Years)',
                'Royalty %', 'First-Year Royalty %', 'Start Date', 'End Date',
                'Schedules', 'Royalty Paid', 'Royalty Due', 'Status', 'Funding Status']
        FUNDING_COLS = ['Receipt Journal', 'Transfer Method', 'Account Number',
                        'Account Holder', 'Branch', 'MFS Txn ID', 'MFS Sender']
        show_funding = values['show_funding']
        all_cols = COLS + (FUNDING_COLS if show_funding else [])

        # Indices shifted by one: 'Customer ID' was inserted at position 2.
        MONEY_COLS = {8, 15, 16}
        PCT_COLS = {10, 11}
        INT_COLS = {9, 14}
        DATE_COLS = {12, 13}

        def _row_values(r):
            live = r.royalty_line_ids.filtered(lambda l: l.state != 'cancelled')
            vals = [
                r.name or '',
                r.partner_id.display_name or '',
                r.partner_id.maryland_customer_id or '',
                r.partner_id.phone or '',
                r.project_id.display_name or '',
                r.product_id.display_name or '',
                r.referrer_employee_id.display_name or '',
                # sudo ONLY here, and only because of an Odoo 19 plumbing quirk:
                # hr.employee.job_id now resolves through version_id, which
                # requires HR Officer — so even a Sales Manager who sees this
                # designation all over the commission screens cannot read it
                # off the employee. Same fix as mlm_commission_engine's
                # _get_upline(). Nothing accounting-related is sudo'd anywhere.
                r.referrer_employee_id.sudo().job_id.name or '',
                r.amount,
                r.duration_years,
                r.royalty_percentage,
                (r.first_year_royalty_percentage
                 if r.first_year_royalty_enabled else 0.0),
                r.start_date,
                r.end_date,
                len(live),
                r.total_royalty_paid,
                r.total_royalty_pending,
                dict(r._fields['state']._description_selection(self.env)).get(
                    r.state) or (r.state or ''),
                dict(r._fields['funding_status']._description_selection(self.env)).get(
                    r.funding_status) or (r.funding_status or ''),
            ]
            if show_funding:
                fi = funding_info.get(r.id, {})
                vals += [
                    fi.get('journal') or '',
                    fi.get('method') or '',
                    r.funding_account_number or '',
                    r.funding_account_holder or '',
                    r.funding_branch_name or '',
                    r.funding_mfs_txn_id or '',
                    r.funding_mfs_sender_number or '',
                ]
            return vals

        def _write_row(sheet, row, r):
            for col, val in enumerate(_row_values(r)):
                if col in DATE_COLS:
                    if val:
                        sheet.write_datetime(row, col, fields.Datetime.to_datetime(val), date_fmt)
                    else:
                        sheet.write(row, col, '', date_fmt)
                elif col in MONEY_COLS:
                    sheet.write_number(row, col, val or 0.0, money_fmt)
                elif col in PCT_COLS:
                    sheet.write_number(row, col, val or 0.0, pct_fmt)
                elif col in INT_COLS:
                    sheet.write_number(row, col, val or 0, int_fmt)
                else:
                    sheet.write(row, col, val, cell_fmt)

        # ── sheet 1: grouped ──
        sheet = book.add_worksheet('Investment Plans')
        sheet.write(0, 0, 'Investment Plans', title_fmt)
        sheet.write(1, 0, 'Grouped by %s%s%s' % (
            values['group_by_label'],
            ('  |  %s to %s' % (self.date_from or 'start', self.date_to or 'today'))
            if (self.date_from or self.date_to) else '',
            '' if show_funding else '  |  journal & bank/MFS details excluded'), sub_fmt)
        if show_funding and not values['can_read_accounting']:
            sheet.write(2, 0, 'Receipt Journal / Receipt columns are blank: your user has no '
                              'Accounting access. Ask an administrator for Accounting > Billing.',
                        sub_fmt)
        row = 3
        for col, name in enumerate(all_cols):
            sheet.write(row, col, name, head_fmt)
        row += 1

        for grp in values['group_rows']:
            sheet.write(row, 0, grp['label'], band_fmt)
            for col in range(1, len(all_cols)):
                sheet.write(row, col, '', band_fmt)
            sheet.write_number(row, 8, grp['amount'], band_money)
            sheet.write_number(row, 15, grp['royalty_paid'], band_money)
            sheet.write_number(row, 16, grp['royalty_pending'], band_money)
            sheet.write(row, 18, '%d plan(s) · %.1f%%' % (grp['count'], grp['share']), band_fmt)
            row += 1
            for r in grp['records']:
                _write_row(sheet, row, r)
                row += 1

        row += 1
        sheet.write(row, 0, 'GRAND TOTAL (%d plans)' % len(records), grand_lbl)
        for col in range(1, len(all_cols)):
            sheet.write(row, col, '', grand_lbl)
        sheet.write_number(row, 8, values['grand_amount'], grand_fmt)
        sheet.write_number(row, 15, values['grand_royalty_paid'], grand_fmt)
        sheet.write_number(row, 16, values['grand_royalty_pending'], grand_fmt)

        sheet.set_column(0, 0, 18)
        sheet.set_column(1, 6, 24)
        sheet.set_column(7, len(all_cols) - 1, 16)
        sheet.freeze_panes(4, 1)

        # ── sheet 2: every royalty schedule line, for the accountant ──
        sched = book.add_worksheet('Royalty Schedules')
        SCOLS = ['Plan', 'Investor', 'Project', 'Year', 'Due Date', 'Rate %',
                 'Expected Amount', 'Paid Amount', 'Paid Date', 'Status']
        for col, name in enumerate(SCOLS):
            sched.write(0, col, name, head_fmt)
        srow = 1
        for r in records:
            for line in r.royalty_line_ids.sorted(key=lambda l: (l.year_number, l.due_date)):
                sched.write(srow, 0, r.name or '', cell_fmt)
                sched.write(srow, 1, r.partner_id.display_name or '', cell_fmt)
                sched.write(srow, 2, r.project_id.display_name or '', cell_fmt)
                sched.write_number(srow, 3, line.year_number or 0, int_fmt)
                if line.due_date:
                    sched.write_datetime(srow, 4, fields.Datetime.to_datetime(line.due_date), date_fmt)
                else:
                    sched.write(srow, 4, '', date_fmt)
                sched.write_number(srow, 5, line.royalty_rate or 0.0, pct_fmt)
                sched.write_number(srow, 6, line.expected_amount or 0.0, money_fmt)
                sched.write_number(srow, 7, line.paid_amount or 0.0, money_fmt)
                if line.paid_date:
                    sched.write_datetime(srow, 8, fields.Datetime.to_datetime(line.paid_date), date_fmt)
                else:
                    sched.write(srow, 8, '', date_fmt)
                sched.write(srow, 9, dict(
                    line._fields['state']._description_selection(self.env)).get(
                        line.state) or (line.state or ''), cell_fmt)
                srow += 1
        sched.set_column(0, 2, 24)
        sched.set_column(3, 9, 15)
        sched.freeze_panes(1, 0)
        if srow > 1:
            sched.autofilter(0, 0, srow - 1, len(SCOLS) - 1)

        book.close()
        filename = 'investment_plans_%s.xlsx' % fields.Date.context_today(self)
        self.write({'xlsx_file': base64.b64encode(buffer.getvalue()),
                    'xlsx_filename': filename})
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s/%s/xlsx_file/%s?download=true' % (
                self._name, self.id, filename),
            'target': 'self',
        }
