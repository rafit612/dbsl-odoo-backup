# -*- coding: utf-8 -*-

from odoo import models, fields, api, tools

class CommissionProductAnalytics(models.Model):
    _name = 'commission.product.analytics'
    _description = 'Commission Product Sales Analytics'
    _auto = False
    _rec_name = 'product_id'
    _order = 'total_quantity desc'

    # Product Information
    product_id = fields.Many2one('product.product', string='Product', readonly=True)
    product_name = fields.Char(string='Product Name', readonly=True)
    product_category_id = fields.Many2one('product.category', string='Category', readonly=True)
    
    # Date Information
    sale_date = fields.Date(string='Sale Date', readonly=True)
    sale_month = fields.Char(string='Sale Month', readonly=True)
    sale_year = fields.Integer(string='Sale Year', readonly=True)
    
    # Sales Metrics
    total_quantity = fields.Float(string='Total Quantity', readonly=True)
    total_sales = fields.Integer(string='Total Sales', readonly=True)
    total_amount = fields.Float(string='Total Sale Amount', readonly=True)
    total_commission = fields.Float(string='Total Commission (Your Profit)', readonly=True)
    total_cost = fields.Float(string='Total Cost (Vendor Payment)', readonly=True)
    profit_amount = fields.Float(string='Profit Amount', readonly=True)
    avg_unit_price = fields.Float(string='Average Unit Price', readonly=True)
    avg_commission_rate = fields.Float(string='Average Commission %', readonly=True)
    
    # Payment Methods
    payment_method = fields.Selection([
        ('cash', 'Cash'),
        ('bank', 'Bank Transfer'),
        ('card', 'Card Payment'),
        ('bkash', 'bKash'),
        ('nagad', 'Nagad'),
        ('upay', 'Upay'),
        ('rocket', 'Rocket'),
        ('online', 'Online Payment'),
        ('others', 'Others')
    ], string='Payment Method', readonly=True)
    
    # Status Information
    state = fields.Selection([
        ('draft', 'Draft'),
        ('confirmed', 'Confirmed'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
        ('refunded', 'Refunded')
    ], string='Status', readonly=True)
    
    # Salesperson
    sale_person = fields.Many2one('res.users', string='Salesperson', readonly=True)
    
    def init(self):
        """Create the view for analytics"""
        tools.drop_view_if_exists(self.env.cr, self._table)
        query = """
            CREATE OR REPLACE VIEW {} AS (
                SELECT
                    row_number() OVER () AS id,
                    l.product_id,
                    CASE 
                        WHEN pt.name::text LIKE '{{%%' THEN 
                            COALESCE((pt.name::jsonb->>'en_US'), pt.name::text)
                        ELSE pt.name::text 
                    END AS product_name,
                    pt.categ_id AS product_category_id,
                    s.sale_date::date AS sale_date,
                    TO_CHAR(s.sale_date, 'YYYY-MM') AS sale_month,
                    EXTRACT(YEAR FROM s.sale_date) AS sale_year,
                    SUM(l.quantity) AS total_quantity,
                    COUNT(*) AS total_sales,
                    SUM(l.subtotal) AS total_amount,
                    SUM(l.commission_amount) AS total_commission,
                    -- Calculate total cost (amount paid to vendor)
                    SUM(l.subtotal - l.commission_amount) AS total_cost,
                    -- Calculate profit (same as commission)
                    SUM(l.commission_amount) AS profit_amount,
                    AVG(l.unit_price) AS avg_unit_price,
                    AVG(l.commission_rate) AS avg_commission_rate,
                    s.payment_method,
                    s.state,
                    s.sale_person
                FROM
                    hospital_commission_product_sale_line l
                    INNER JOIN hospital_commission_product_sale s ON l.sale_id = s.id
                    INNER JOIN product_product p ON l.product_id = p.id
                    INNER JOIN product_template pt ON p.product_tmpl_id = pt.id
                WHERE
                    s.state IN ('confirmed', 'delivered')
                GROUP BY
                    l.product_id,
                    pt.name,
                    pt.categ_id,
                    s.sale_date::date,
                    TO_CHAR(s.sale_date, 'YYYY-MM'),
                    EXTRACT(YEAR FROM s.sale_date),
                    s.payment_method,
                    s.state,
                    s.sale_person
                ORDER BY
                    total_quantity DESC
            )
        """.format(self._table)
        self.env.cr.execute(query)