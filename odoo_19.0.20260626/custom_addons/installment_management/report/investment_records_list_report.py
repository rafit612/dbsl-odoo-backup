# -*- coding: utf-8 -*-

from collections import OrderedDict

from odoo import _, api, models
from odoo.exceptions import AccessError

GROUP_FIELD_LABELS = OrderedDict([
    ('none', 'No grouping'),
    ('project_id', 'Project'),
    ('product_id', 'Investment Product'),
    ('state', 'Status'),
    ('funding_status', 'Funding Status'),
    ('referrer_employee_id', 'Referred By'),
    ('partner_id', 'Investor'),
])


class InvestmentRecordsListReport(models.AbstractModel):
    """Batch list PDF for investment plans — one ROW per plan, not one page.

    The owner's ask was "in list view or a wizard I can download all
    investment plan records with details". One page per plan would be hundreds
    of pages and, on this server, was exactly the kind of workload that made
    wkhtmltopdf run out of memory. A single table with one row per plan prints
    the same information in a few pages and is what a manager actually reads.

    Gated server-side, not only by group_ids on the action: this sheet carries
    the funding journal, the bank/MFS paperwork and the referrer for every
    investor at once.
    """
    _name = 'report.installment_management.report_investment_records_list'
    _description = 'Investment Plans List Report'

    _ALLOWED_GROUPS = (
        'installment_management.group_investment_manager',
        'installment_management.group_installment_manager',
    )

    def _check_report_access(self):
        if not any(self.env.user.has_group(g) for g in self._ALLOWED_GROUPS):
            raise AccessError(_(
                'The Investment Plans list carries every investor\'s amount, '
                'funding journal and bank/MFS details, and is restricted to '
                'Sales/Investment Managers and Administrators.'
            ))

    @api.model
    def _can_read_accounting(self):
        """Does THIS user have accounting read access?

        No sudo() anywhere in this report: the journal and the receipt invoice
        are accounting records, so seeing them is an accounting permission and
        stays one. A Sales Manager without it still gets the whole export — the
        journal / receipt columns simply come back blank with a note saying
        why, instead of the export crashing. Grant Accounting > Billing to that
        user and the columns fill in on the next download, no code change.
        """
        return (self.env['account.journal'].has_access('read')
                and self.env['account.move'].has_access('read'))

    @api.model
    def _funding_info(self, records):
        """Journal / receipt / bank-method labels for each plan.

        Read as the CURRENT user. The bank-method label is a plain selection on
        the investment itself, so it is always available; only the two
        accounting names depend on accounting rights.
        """
        can_account = self._can_read_accounting()
        info = {}
        for record in records:
            method_sel = dict(record._fields['funding_bank_method']
                              ._description_selection(self.env))
            info[record.id] = {
                'journal': (record.receipt_journal_id.display_name or ''
                            ) if can_account else '',
                'method': method_sel.get(record.funding_bank_method) or '',
                'receipt': ((record.funding_receipt_invoice_id.name
                             or record.receipt_move_id.name or '')
                            if can_account else ''),
                'is_mfs': bool(record.receipt_journal_is_mfs),
            }
        return info

    @api.model
    def _get_report_values(self, docids, data=None):
        self._check_report_access()
        data = data or {}
        records = self.env['investment.record'].browse(docids).sorted(
            key=lambda r: (r.project_id.display_name or '', r.start_date or r.create_date))

        group_by = data.get('group_by') or 'none'
        if group_by not in GROUP_FIELD_LABELS:
            group_by = 'none'

        def _label(record):
            field = record._fields.get(group_by)
            value = record[group_by] if field else None
            if field is not None and field.type == 'selection':
                return dict(field._description_selection(self.env)).get(value) or (value or 'Unset')
            if hasattr(value, 'display_name'):
                return value.display_name or 'Unset'
            return value or 'Unset'

        groups = OrderedDict()
        if group_by == 'none':
            groups['All Investment Plans'] = records
        else:
            for record in records:
                key = _label(record)
                groups[key] = groups.get(key, records.browse()) | record

        grand_amount = sum(records.mapped('amount'))
        rows = []
        for label, recs in groups.items():
            if not recs:
                continue
            amount = sum(recs.mapped('amount'))
            rows.append({
                'label': label,
                'records': recs,
                'count': len(recs),
                'amount': amount,
                'royalty_paid': sum(recs.mapped('total_royalty_paid')),
                'royalty_pending': sum(recs.mapped('total_royalty_pending')),
                'share': (amount / grand_amount * 100.0) if grand_amount else 0.0,
            })

        return {
            'doc_ids': records.ids,
            'doc_model': 'investment.record',
            'docs': records,
            'group_rows': rows,
            'group_by_label': GROUP_FIELD_LABELS.get(group_by, 'No grouping'),
            'show_funding': bool(data.get('show_funding', True)),
            'funding_info': self._funding_info(records),
            'can_read_accounting': self._can_read_accounting(),
            'grand_amount': grand_amount,
            'grand_royalty_paid': sum(records.mapped('total_royalty_paid')),
            'grand_royalty_pending': sum(records.mapped('total_royalty_pending')),
            'currency': records[:1].currency_id or self.env.company.currency_id,
            'date_from': data.get('date_from'),
            'date_to': data.get('date_to'),
        }
