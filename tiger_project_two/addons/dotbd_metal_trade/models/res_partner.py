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

        due        = unpaid invoices/debits (positive residuals)
        overdue    = part of due whose due date is before today
        advance    = unused payments and credit notes (negative residuals, returned positive), recognised only
        in_payment = money received but still "In Process" (not yet confirmed by accounting): shown, not used
                     until recognised (client 2026-10-14)
        """
        self.ensure_one()
        domain = self._mt_receivable_domain(company) + [('partner_id', 'child_of', self.commercial_partner_id.id)]
        if exclude_move_ids:
            domain.append(('move_id', 'not in', list(exclude_move_ids)))
        lines = self.env['account.move.line'].sudo()
        today = fields.Date.context_today(self)

        def total(extra):
            return lines._read_group(domain + extra, [], ['amount_residual:sum'])[0][0] or 0.0

        in_process = [('payment_id.state', '=', 'in_process')]
        # payments posted without a journal entry (journals with no outstanding account) only exist as payments
        loose = sum(self._mt_in_process_payments(company).filtered(
            lambda p: not p.move_id and not p.invoice_ids).mapped('amount_company_currency_signed'))
        return {
            'due': total([('amount_residual', '>', 0)]),
            'overdue': total([('amount_residual', '>', 0), ('date_maturity', '<', today)]),
            'advance': -total([('amount_residual', '<', 0), '|', ('payment_id', '=', False),
                               ('payment_id.state', '!=', 'in_process')]),
            'in_payment': -total([('amount_residual', '<', 0)] + in_process) + loose,
        }

    def _mt_in_process_payments(self, company):
        """Customer payments received but not confirmed yet (state In Process), oldest first."""
        self.ensure_one()
        return self.env['account.payment'].sudo().search([
            ('partner_id', 'child_of', self.commercial_partner_id.id), ('payment_type', '=', 'inbound'),
            ('partner_type', '=', 'customer'), ('state', '=', 'in_process'),
            ('company_id', 'child_of', company.root_id.id)], order='date, id')

    def _mt_advance_lines(self, company):
        """Recognised advance that can be used on an invoice: open credit lines of the customer, oldest first."""
        self.ensure_one()
        return self.env['account.move.line'].sudo().search(
            self._mt_receivable_domain(company) + [
                ('partner_id', 'child_of', self.commercial_partner_id.id), ('amount_residual', '<', 0),
                '|', ('payment_id', '=', False), ('payment_id.state', '!=', 'in_process')], order='date, id')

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
