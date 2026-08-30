# -*- coding: utf-8 -*-

from collections import OrderedDict

from odoo import _, api, models
from odoo.exceptions import AccessError

# The owner's requested hierarchy, in order:
#   project -> product -> status -> commission type -> designation -> employee
DEFAULT_LEVELS = ('project_id', 'product_id', 'state', 'stream_type',
                  'designation_level', 'employee_id')

# Every field that may be used as a grouping level, with the label printed
# above each band so a non-technical reader can see what they are looking at.
GROUP_FIELD_LABELS = OrderedDict([
    ('project_id', 'Project'),
    ('product_id', 'Investment Product'),
    ('state', 'Status'),
    ('stream_type', 'Commission Type'),
    ('commission_type', 'Payment Type'),
    ('designation_level', 'Designation'),
    ('employee_id', 'Employee'),
    ('maturity_year', 'Maturity Year'),
    ('partner_id', 'Customer / Investor'),
])


class CommissionRecordsListReport(models.AbstractModel):
    """Rendering context for the Commission Records PDF.

    Grouping/subtotalling happens here rather than in QWeb because the
    template would otherwise have to sort, bucket and sum inline — unreadable,
    and it would recompute the sums on every row.

    Supports an arbitrary NESTED hierarchy (the owner's ask is
    project -> product -> status -> commission type -> designation ->
    employee), with a subtotal at every level. A single level still works
    exactly as it did before, so the existing one-level Print entry and its
    tests are unaffected.
    """
    _name = 'report.installment_management.report_commission_records_list'
    _description = 'Commission Records List Report'

    _GROUP_FIELDS = tuple(GROUP_FIELD_LABELS)

    # This PDF puts every employee's earnings side by side, so it is gated
    # server-side too, not just hidden from the Print menu by group_ids
    # (which would not stop a direct /report/pdf/... request).
    _ALLOWED_GROUPS = (
        'installment_management.group_installment_manager',
        'installment_management.group_investment_manager',
    )

    def _check_report_access(self):
        if not any(self.env.user.has_group(g) for g in self._ALLOWED_GROUPS):
            raise AccessError(_(
                'The Commission Records report lists every employee\'s earnings and is '
                'restricted to Sales/Investment Managers and Administrators.'
            ))

    # ── labelling ────────────────────────────────────────────────────────
    @api.model
    def _group_label(self, record, field_name):
        field = record._fields.get(field_name)
        value = record[field_name] if field else None
        if field is not None and field.type == 'selection':
            return dict(field._description_selection(self.env)).get(value) or (value or 'Unset')
        if hasattr(value, 'display_name'):
            return value.display_name or 'Unset'
        return value or 'Unset'

    @api.model
    def _selection_order(self, field_name):
        """Print selection buckets in the field's own order, not alphabetically,
        so the PDF reads the same way as the status bar the user is used to."""
        field = self.env['commission.record']._fields.get(field_name)
        if field is not None and field.type == 'selection':
            return [label for _key, label in field._description_selection(self.env)]
        return []

    # ── nesting ──────────────────────────────────────────────────────────
    def _build_nodes(self, records, levels, grand_gross, depth=0):
        """Recursively bucket `records` by `levels`, returning a list of nodes.

        Each node totals its own subtree, so the subtotal printed under a
        Project band is genuinely the sum of every row beneath it and not a
        separately-queried number that could disagree with the rows.
        """
        if not levels:
            return []
        field_name = levels[0]
        buckets = OrderedDict()
        for label in self._selection_order(field_name):
            buckets.setdefault(label, records.browse())
        for record in records:
            label = self._group_label(record, field_name)
            buckets[label] = buckets.get(label, records.browse()) | record

        nodes = []
        for label, recs in buckets.items():
            if not recs:
                continue                      # selection value nobody used
            gross = sum(recs.mapped('commission_amount'))
            nodes.append({
                'label': label,
                'field_label': GROUP_FIELD_LABELS.get(field_name, field_name),
                'depth': depth,
                'count': len(recs),
                'gross': gross,
                'deduction': (sum(recs.mapped('deduction_amount'))
                              + sum(recs.mapped('administration_deduction_amount'))),
                'net': sum(recs.mapped('net_amount')),
                # "how much percentage they get" — this band's share of the
                # whole report. Guarded against a zero grand total.
                'share': (gross / grand_gross * 100.0) if grand_gross else 0.0,
                'children': self._build_nodes(recs, levels[1:], grand_gross, depth + 1),
                'records': recs.sorted(key=lambda r: (r.employee_id.name or '', r.date or ''))
                           if len(levels) == 1 else records.browse(),
            })
        return nodes

    @api.model
    def _resolve_levels(self, data):
        """Accept either the new `group_by_levels` list or the old single
        `group_by`, so nothing that already calls this report breaks."""
        levels = data.get('group_by_levels')
        if not levels:
            single = data.get('group_by')
            levels = [single] if single else list(DEFAULT_LEVELS)
        levels = [f for f in levels if f in GROUP_FIELD_LABELS]
        return levels or ['state']

    @api.model
    def _invoice_numbers(self, records):
        """Invoice number per commission record, read as the CURRENT user.

        No sudo(): an invoice number is an accounting record, so seeing it is
        an accounting permission and stays one. A user without accounting read
        still gets the whole report — the Invoice No. column simply comes back
        blank with a note saying why. Grant them Accounting > Billing and the
        column fills in on the next download, no code change needed.
        """
        if not self.env['account.move'].has_access('read'):
            return {}
        numbers = {}
        for record in records:
            numbers[record.id] = (record.invoice_id.name
                                  or record.withdrawal_id.invoice_id.name or '')
        return numbers

    @api.model
    def _get_report_values(self, docids, data=None):
        self._check_report_access()
        data = data or {}
        records = self.env['commission.record'].browse(docids).filtered(
            lambda r: r.employee_id)  # employee earnings only, never investor royalty

        levels = self._resolve_levels(data)
        grand_gross = sum(records.mapped('commission_amount'))
        grand_net = sum(records.mapped('net_amount'))
        grand_deduction = sum(records.mapped('deduction_amount')) + \
            sum(records.mapped('administration_deduction_amount'))

        nodes = self._build_nodes(records, levels, grand_gross)

        return {
            'doc_ids': records.ids,
            'doc_model': 'commission.record',
            'docs': records,
            'nodes': nodes,
            'invoice_numbers': self._invoice_numbers(records),
            'can_read_accounting': self.env['account.move'].has_access('read'),
            # Kept for the old flat template/tests: the top level as a list.
            'group_rows': nodes,
            'levels': levels,
            'group_by_label': ' → '.join(
                GROUP_FIELD_LABELS.get(f, f) for f in levels),
            'grand_gross': grand_gross,
            'grand_net': grand_net,
            'grand_deduction': grand_deduction,
            'currency': records[:1].currency_id or self.env.company.currency_id,
            'date_from': data.get('date_from'),
            'date_to': data.get('date_to'),
        }
