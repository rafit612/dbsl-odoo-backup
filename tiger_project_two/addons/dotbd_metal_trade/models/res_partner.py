from odoo import fields, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def _mt_receivable_domain(self, company):
        return [
            ('account_id.account_type', '=', 'asset_receivable'),
            ('parent_state', '=', 'posted'),
            ('reconciled', '=', False),
            ('company_id', 'child_of', company.root_id.id),
        ]

    def _mt_receivable_amounts(self, company, exclude_move_ids=()):
        """Open receivable of the customer's commercial entity (03 AD-6).

        due      = unpaid invoices/debits (positive residuals)
        overdue  = part of due whose due date is before today
        advance  = unused payments and credit notes (negative residuals, returned positive)
        """
        self.ensure_one()
        domain = self._mt_receivable_domain(company) + [('partner_id', 'child_of', self.commercial_partner_id.id)]
        if exclude_move_ids:
            domain.append(('move_id', 'not in', list(exclude_move_ids)))
        lines = self.env['account.move.line'].sudo()
        today = fields.Date.context_today(self)

        def total(extra):
            return lines._read_group(domain + extra, [], ['amount_residual:sum'])[0][0] or 0.0

        return {
            'due': total([('amount_residual', '>', 0)]),
            'overdue': total([('amount_residual', '>', 0), ('date_maturity', '<', today)]),
            'advance': -total([('amount_residual', '<', 0)]),
        }

    def _mt_open_invoices(self, company, exclude_move_ids=()):
        """Posted customer invoices of the commercial entity that are not (fully) paid, oldest first."""
        self.ensure_one()
        domain = [
            ('partner_id', 'child_of', self.commercial_partner_id.id),
            ('move_type', '=', 'out_invoice'),
            ('state', '=', 'posted'),
            ('payment_state', 'in', ('not_paid', 'partial')),
            ('company_id', 'child_of', company.root_id.id),
        ]
        if exclude_move_ids:
            domain.append(('id', 'not in', list(exclude_move_ids)))
        return self.env['account.move'].sudo().search(domain, order='invoice_date, id')

    def _mt_partners_by_due(self, company):
        """{commercial partner id: open due} for every customer with receivable lines."""
        data = self.env['account.move.line'].sudo()._read_group(
            self._mt_receivable_domain(company) + [('partner_id', '!=', False)],
            ['partner_id'], ['amount_residual:sum'])
        result = {}
        for partner, residual in data:
            key = partner.commercial_partner_id.id
            result[key] = result.get(key, 0.0) + residual
        return result
