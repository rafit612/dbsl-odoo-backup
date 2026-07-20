# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class InstallmentPlanLine(models.Model):
    _name = 'installment.plan.line'
    _description = 'Installment Plan Line'
    _order = 'sequence, id'

    plan_id = fields.Many2one(
        'installment.plan',
        string='Installment Plan',
        required=True,
        ondelete='cascade',
        index=True
    )
    sequence = fields.Integer(
        string='Sequence',
        default=10
    )

    # Product from Inventory/Stock Module
    product_id = fields.Many2one(
        'product.product',
        string='Product',
        required=True,
        domain=[('sale_ok', '=', True), ('is_installment_product', '=', True)],
        help='Only products flagged as Installment Product can be added to a plan'
    )
    product_template_id = fields.Many2one(
        'product.template',
        string='Product Template',
        related='product_id.product_tmpl_id',
        readonly=True
    )
    name = fields.Text(
        string='Description',
        required=True
    )

    # Quantity and UOM
    quantity = fields.Float(
        string='Quantity',
        required=True,
        default=1.0,
        digits='Product Unit of Measure'
    )
    product_uom = fields.Many2one(
        'uom.uom',
        string='Unit of Measure',
        related='product_id.uom_id',
        readonly=True
    )

    # Pricing
    price_unit = fields.Float(
        string='Unit Price',
        required=True,
        digits='Product Price',
        default=0.0
    )
    tax_ids = fields.Many2many(
        'account.tax',
        string='Taxes',
        domain=[('type_tax_use', '=', 'sale')]
    )
    price_subtotal = fields.Monetary(
        string='Subtotal',
        compute='_compute_price_subtotal',
        store=True,
        readonly=True
    )
    price_total = fields.Monetary(
        string='Total',
        compute='_compute_price_total',
        store=True,
        readonly=True
    )

    # Currency
    currency_id = fields.Many2one(
        related='plan_id.currency_id',
        string='Currency',
        readonly=True
    )
    company_id = fields.Many2one(
        related='plan_id.company_id',
        string='Company',
        readonly=True
    )

    # Product Information
    product_type = fields.Char(
        string='Product Type',
        compute='_compute_product_type',
        readonly=True
    )

    # ==================== COMPUTE METHODS ====================

    @api.depends('product_id')
    def _compute_product_type(self):
        for line in self:
            if line.product_id:
                # Check if detailed_type exists, otherwise use type
                if hasattr(line.product_id, 'detailed_type'):
                    line.product_type = line.product_id.detailed_type
                elif hasattr(line.product_id, 'type'):
                    line.product_type = line.product_id.type
                else:
                    line.product_type = 'product'
            else:
                line.product_type = ''

    @api.depends('quantity', 'price_unit')
    def _compute_price_subtotal(self):
        for line in self:
            line.price_subtotal = line.quantity * line.price_unit

    @api.depends('price_subtotal', 'tax_ids', 'quantity', 'price_unit')
    def _compute_price_total(self):
        for line in self:
            if line.tax_ids:
                taxes = line.tax_ids.compute_all(
                    line.price_unit,
                    line.currency_id,
                    line.quantity,
                    product=line.product_id,
                    partner=line.plan_id.partner_id
                )
                line.price_total = taxes['total_included']
            else:
                line.price_total = line.price_subtotal

    # ==================== CRUD METHODS ====================

    @api.model_create_multi
    def create(self, vals_list):
        # `name` is required, but in the UI it is filled by the product
        # onchange. Onchange does not run on direct ORM create (API calls,
        # imports, programmatic creation), so derive it from the product here
        # to avoid a NOT NULL constraint violation.
        for vals in vals_list:
            if not vals.get('name') and vals.get('product_id'):
                product = self.env['product.product'].browse(vals['product_id'])
                vals['name'] = product.display_name
        return super().create(vals_list)

    # ==================== ONCHANGE METHODS ====================

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            self.name = self.product_id.display_name
            if self.product_id.taxes_id:
                self.tax_ids = [(6, 0, self.product_id.taxes_id.ids)]
            # Real-estate products are sold by their Size (e.g. 5 Katha), priced
            # per unit. Default the quantity to the product's Size and the unit
            # price to the per-unit price (Total Sales Price ÷ Size) so the line
            # total = Size × Price/Unit = the property's total price — not
            # Size × Total (which double-counted the size). For non-real-estate
            # products keep quantity 1 at the standard Sales Price.
            tmpl = self.product_id.product_tmpl_id
            re_size = tmpl.re_size
            if re_size and re_size > 0:
                self.quantity = re_size
                self.price_unit = tmpl.re_price_per_unit
            else:
                self.quantity = 1.0
                self.price_unit = self.product_id.list_price

            # Copy RE specs snapshot from product to plan (first product with RE type wins).
            # We use _re_specs_vals_from_product (returns dict) instead of _copy_re_specs_from_product
            # (which calls .write()) because .write() inside @api.onchange causes crashes.
            if self.plan_id and not self.plan_id.plan_re_type:
                tmpl = self.product_id.product_tmpl_id
                if tmpl and tmpl.real_estate_type:
                    vals = self.plan_id._re_specs_vals_from_product(tmpl)
                    for fname, fval in vals.items():
                        setattr(self.plan_id, fname, fval)


    @api.onchange('quantity', 'price_unit')
    def _onchange_quantity_price(self):
        # Trigger recomputation
        pass

    # ==================== CONSTRAINT METHODS ====================

    @api.constrains('quantity')
    def _check_quantity(self):
        for line in self:
            if line.quantity <= 0:
                raise ValidationError(_('Quantity must be greater than 0.'))

    @api.constrains('price_unit')
    def _check_price_unit(self):
        for line in self:
            if line.price_unit < 0:
                raise ValidationError(_('Unit price cannot be negative.'))

    @api.constrains('product_id')
    def _check_product_is_installment_eligible(self):
        """The product_id domain is a UI filter only — it doesn't stop a
        non-installment product being set via import, API, or direct write.
        Enforce it server-side too (issue #4: data integrity, not just UX)."""
        for line in self:
            product = line.product_id
            if product and not (product.is_installment_product or product.type == 'installment'):
                raise ValidationError(_(
                    'Product "%s" is not configured as an Installment Product. '
                    'Enable "Installment Product" (or set Product Type = Installment) '
                    'on it before adding it to an installment plan.'
                ) % product.display_name)