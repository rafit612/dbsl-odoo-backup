# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    @api.onchange('product_id')
    def _onchange_product_id_set_re_size_qty(self):
        """Real-estate products are sold by their Size (e.g. 5 Katha) priced
        per unit, so default the ordered quantity to the product's Size and the
        unit price to the per-unit price (Total Sales Price ÷ Size). That keeps
        the line total = Size × Price/Unit = the property's total price instead
        of Size × Total, which double-counted the size."""
        for line in self:
            tmpl = line.product_id.product_tmpl_id if line.product_id else False
            if tmpl and tmpl.re_size and tmpl.re_size > 0:
                line.product_uom_qty = tmpl.re_size
                line.price_unit = tmpl.re_price_per_unit


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    # Phase A: Project pivot — link sales orders to real-estate projects
    real_estate_project_id = fields.Many2one(
        'project.project',
        string='Real Estate Project',
        domain="[('is_real_estate', '=', True)]",
        help='Real-estate / investment project this sale relates to.',
    )

    installment_plan_id = fields.Many2one(
        'installment.plan',
        string='Installment Plan',
        readonly=True,
        copy=False,
        help='Linked installment plan'
    )
    is_installment_sale = fields.Boolean(
        string='Installment Sale',
        compute='_compute_is_installment_sale',
        store=True
    )
    installment_count = fields.Integer(
        string='Installments',
        compute='_compute_installment_count'
    )
    down_payment_invoice_id = fields.Many2one(
        'account.move',
        string='Down Payment Invoice',
        compute='_compute_down_payment_invoice',
        store=True,
        help='Down payment invoice linked to this sale order'
    )
    installment_invoice_count = fields.Integer(
        string='Installment Invoice Count',
        compute='_compute_installment_invoice_count',
        help='Number of installment invoices (excluding down payment)'
    )
    all_invoice_count = fields.Integer(
        string='All Invoice Count',
        compute='_compute_all_invoice_count',
        help='Total number of all invoices (down payment + installments)'
    )
    payment_structure_invoice_count = fields.Integer(
        string='Payment Structure Invoice Count',
        compute='_compute_payment_structure_invoice_count',
        help='Number of payment structure invoices (Booking, Down Payment, etc.)'
    )
    use_payment_structure = fields.Boolean(
        related='installment_plan_id.use_payment_structure',
        string='Uses Payment Structure',
        store=True
    )
    has_installment_product = fields.Boolean(
        string='Has Installment Product',
        compute='_compute_has_installment_product',
        store=True
    )
    commission_count = fields.Integer(
        string='Commission Count',
        compute='_compute_commission_count',
        help='Number of commission records linked to this sales order'
    )

    def action_confirm(self):
        """Confirm the quotation.

        For orders that contain an installment product, automatically create
        the linked installment plan on confirmation. Also log company earnings
        for each sold product — skipping orders linked to an installment plan,
        whose earnings are logged by installment.plan.action_confirm to avoid
        double counting.
        """
        res = super().action_confirm()
        Earn = self.env['installment.company.earning']
        for order in self:
            # Auto-create the installment plan on confirmation (if not already linked)
            installment_lines = order.order_line.filtered(
                lambda l: l.product_id.is_installment_product or l.product_id.type == 'installment'
            )
            if installment_lines and not order.installment_plan_id:
                order.action_create_installment_plan()

            if order.installment_plan_id:
                continue
            for line in order.order_line:
                tmpl = line.product_id.product_tmpl_id
                if tmpl and tmpl.company_earn_per_unit:
                    Earn._log_earning(
                        tmpl, line.product_uom_qty, partner=order.partner_id,
                        sale_order=order, source='sale',
                    )

        # When a single order was confirmed and it has an installment plan,
        # take the user straight to the installment plan page.
        if len(self) == 1 and self.installment_plan_id:
            return self.action_view_installment_plan()
        return res

    @api.depends('order_line.product_id', 'order_line.product_id.is_installment_product')
    def _compute_has_installment_product(self):
        for order in self:
            order.has_installment_product = any(
                line.product_id.is_installment_product or line.product_id.type == 'installment'
                for line in order.order_line
            )

    @api.depends('installment_plan_id')
    def _compute_is_installment_sale(self):
        for order in self:
            order.is_installment_sale = bool(order.installment_plan_id)

    def _compute_installment_count(self):
        for order in self:
            if order.installment_plan_id:
                order.installment_count = len(order.installment_plan_id.installment_schedule_ids)
            else:
                order.installment_count = 0

    @api.depends('installment_plan_id', 'installment_plan_id.down_payment_invoice_id')
    def _compute_down_payment_invoice(self):
        for order in self:
            if order.installment_plan_id and order.installment_plan_id.down_payment_invoice_id:
                order.down_payment_invoice_id = order.installment_plan_id.down_payment_invoice_id.id
            else:
                order.down_payment_invoice_id = False

    def _compute_installment_invoice_count(self):
        for order in self:
            if order.installment_plan_id:
                order.installment_invoice_count = order.env['account.move'].search_count([
                    ('installment_plan_id', '=', order.installment_plan_id.id),
                    ('is_down_payment_invoice', '=', False),
                    ('state', '!=', 'cancel')
                ])
            else:
                order.installment_invoice_count = 0

    def _compute_all_invoice_count(self):
        for order in self:
            if order.installment_plan_id:
                order.all_invoice_count = order.env['account.move'].search_count([
                    ('installment_plan_id', '=', order.installment_plan_id.id),
                    ('state', '!=', 'cancel')
                ])
            else:
                order.all_invoice_count = 0

    def _compute_payment_structure_invoice_count(self):
        for order in self:
            if order.installment_plan_id and order.installment_plan_id.use_payment_structure:
                # Count invoices linked to payment structure lines
                order.payment_structure_invoice_count = len(
                    order.installment_plan_id.payment_structure_ids.filtered(lambda p: p.invoice_id and p.invoice_id.state != 'cancel')
                )
            else:
                order.payment_structure_invoice_count = 0

    def _compute_commission_count(self):
        # v19.0.2.1.37 FIX: this field has no `groups=` wrapper in the view
        # (it's referenced standalone, not only inside the group-gated
        # smart button), so it's fetched for EVERY user opening a sale
        # order — including plain Sales/Invoicing users with no
        # Installment/Investment group at all, who have zero ACL on
        # commission.record and would otherwise hit AccessError just
        # opening a quotation.
        Commission = self.env['commission.record'].sudo()
        for order in self:
            order.commission_count = Commission.search_count([
                ('sale_order_id', '=', order.id)
            ])

    def action_view_commissions(self):
        """View all commission records for this sales order"""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Commissions'),
            'res_model': 'commission.record',
            'domain': [('sale_order_id', '=', self.id)],
            'view_mode': 'list,form',
            'target': 'current',
            'context': {
                'default_sale_order_id': self.id,
                'search_default_group_by_employee': 1,
            },
        }

    def action_view_installment_plan(self):
        """View linked installment plan"""
        self.ensure_one()

        if not self.installment_plan_id:
            return False

        return {
            'type': 'ir.actions.act_window',
            'name': _('Installment Plan'),
            'res_model': 'installment.plan',
            'res_id': self.installment_plan_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_create_installment_plan(self):
        """Create installment plan from confirmed Sale Order"""
        self.ensure_one()
        if self.installment_plan_id:
            return self.action_view_installment_plan()

        # Find installment lines
        installment_lines = self.order_line.filtered(
            lambda l: l.product_id.is_installment_product or l.product_id.type == 'installment'
        )
        if not installment_lines:
            raise UserError(_("No installment product found in this quotation."))

        plan_vals = {
            'partner_id': self.partner_id.id,
            'sale_order_id': self.id,
            'employee_id': self.user_id.employee_id.id if self.user_id.employee_id else False,
            'product_line_ids': [(0, 0, {
                'product_id': line.product_id.id,
                'name': line.name,
                'quantity': line.product_uom_qty,
                'price_unit': line.price_unit,
                'tax_ids': [(6, 0, line.tax_id.ids if hasattr(line, 'tax_id') else line.tax_ids.ids)],
            }) for line in installment_lines],
        }
        
        # Inherit project if set on the sale order
        if self.real_estate_project_id:
            plan_vals['project_id'] = self.real_estate_project_id.id

        new_plan = self.env['installment.plan'].create(plan_vals)
        self.installment_plan_id = new_plan.id

        return self.action_view_installment_plan()

    def action_view_installment_schedule(self):
        """View installment schedule"""
        self.ensure_one()

        if not self.installment_plan_id:
            return False

        return {
            'type': 'ir.actions.act_window',
            'name': _('Installment Schedule'),
            'res_model': 'installment.schedule',
            'domain': [('plan_id', '=', self.installment_plan_id.id)],
            'view_mode': 'list,form,calendar',
            'target': 'current',
        }

    def action_create_installment_invoices(self):
        """Create invoices for all installments"""
        self.ensure_one()

        if not self.installment_plan_id:
            return False

        # Call the installment plan's method to create invoices
        return self.installment_plan_id.action_create_all_installment_invoices()

    def action_create_down_payment_invoice(self):
        """Create down payment invoice"""
        self.ensure_one()

        if not self.installment_plan_id:
            return False

        # Call the installment plan's method to create down payment invoice
        return self.installment_plan_id.action_create_down_payment_invoice()

    def action_create_payment_structure_invoices(self):
        """Create invoices for all payment structure (Booking, Down Payment, Construction, etc.)"""
        self.ensure_one()

        if not self.installment_plan_id:
            return False

        # Call the installment plan's method to create all payment invoices
        return self.installment_plan_id.action_create_all_payment_invoices()

    def action_view_down_payment_invoice(self):
        """View down payment invoice"""
        self.ensure_one()

        if not self.installment_plan_id or not self.down_payment_invoice_id:
            return False

        return {
            'type': 'ir.actions.act_window',
            'name': _('Down Payment Invoice'),
            'res_model': 'account.move',
            'res_id': self.down_payment_invoice_id.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def action_view_installment_invoices(self):
        """View installment invoices (excluding down payment)"""
        self.ensure_one()

        if not self.installment_plan_id:
            return False

        invoices = self.env['account.move'].search([
            ('installment_plan_id', '=', self.installment_plan_id.id),
            ('is_down_payment_invoice', '=', False),
            ('state', '!=', 'cancel')
        ])

        return {
            'type': 'ir.actions.act_window',
            'name': _('Installment Invoices'),
            'res_model': 'account.move',
            'domain': [('id', 'in', invoices.ids)],
            'view_mode': 'list,form',
            'target': 'current',
        }

    def action_view_all_invoices(self):
        """View all invoices (down payment + installments)"""
        self.ensure_one()

        if not self.installment_plan_id:
            return False

        invoices = self.env['account.move'].search([
            ('installment_plan_id', '=', self.installment_plan_id.id),
            ('state', '!=', 'cancel')
        ])

        return {
            'type': 'ir.actions.act_window',
            'name': _('All Invoices'),
            'res_model': 'account.move',
            'domain': [('id', 'in', invoices.ids)],
            'view_mode': 'list,form',
            'target': 'current',
        }

    def action_view_payment_structure_invoices(self):
        """View payment structure invoices (Booking, Down Payment, etc.)"""
        self.ensure_one()

        if not self.installment_plan_id or not self.installment_plan_id.use_payment_structure:
            return False

        # Get all invoices from payment structure lines
        invoice_ids = self.installment_plan_id.payment_structure_ids.filtered(
            lambda p: p.invoice_id and p.invoice_id.state != 'cancel'
        ).mapped('invoice_id').ids

        return {
            'type': 'ir.actions.act_window',
            'name': _('Payment Structure Invoices'),
            'res_model': 'account.move',
            'domain': [('id', 'in', invoice_ids)],
            'view_mode': 'list,form',
            'target': 'current',
        }