# -*- coding: utf-8 -*-

from odoo import _, api, fields, models


class InstallmentCompanyEarning(models.Model):
    """Log of the company's earning each time a real-estate product is sold.

    One row is created when a sales order is confirmed or an installment plan
    is confirmed for a product that has a 'Company Earning / Unit' set.
    Earning = quantity (size sold, e.g. Katha) × earn-per-unit.
    """
    _name = 'installment.company.earning'
    _description = 'Company Earning Record'
    _order = 'date desc, id desc'

    product_tmpl_id = fields.Many2one(
        'product.template', string='Product', required=True,
        ondelete='cascade', index=True,
    )
    date = fields.Datetime(string='Date', default=fields.Datetime.now, index=True)
    source = fields.Selection([
        ('sale', 'Sales Order'),
        ('installment', 'Installment Plan'),
    ], string='Source', required=True, default='sale')
    sale_order_id = fields.Many2one('sale.order', string='Sales Order', ondelete='set null')
    installment_plan_id = fields.Many2one('installment.plan', string='Installment Plan', ondelete='set null')
    partner_id = fields.Many2one('res.partner', string='Customer')

    quantity = fields.Float(string='Units Sold', help='Size sold (e.g. number of Katha).')
    earn_per_unit = fields.Monetary(string='Earning / Unit', currency_field='currency_id')
    total_earn = fields.Monetary(
        string='Total Earning', currency_field='currency_id',
        compute='_compute_total_earn', store=True,
    )

    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id,
    )

    @api.depends('quantity', 'earn_per_unit')
    def _compute_total_earn(self):
        for rec in self:
            rec.total_earn = (rec.quantity or 0.0) * (rec.earn_per_unit or 0.0)

    @api.model
    def _log_earning(self, product_tmpl, quantity, partner=False,
                     sale_order=False, plan=False, source='sale'):
        """Create an earning row for a product sale (idempotent per source doc)."""
        if not product_tmpl or not product_tmpl.company_earn_per_unit:
            return self.browse()
        domain = [('product_tmpl_id', '=', product_tmpl.id)]
        if plan:
            domain.append(('installment_plan_id', '=', plan.id))
        elif sale_order:
            domain.append(('sale_order_id', '=', sale_order.id))
        if self.sudo().search_count(domain):
            return self.browse()
        return self.sudo().create({
            'product_tmpl_id': product_tmpl.id,
            'source': source,
            'sale_order_id': sale_order.id if sale_order else False,
            'installment_plan_id': plan.id if plan else False,
            'partner_id': partner.id if partner else False,
            'quantity': quantity or 0.0,
            'earn_per_unit': product_tmpl.company_earn_per_unit,
        })
