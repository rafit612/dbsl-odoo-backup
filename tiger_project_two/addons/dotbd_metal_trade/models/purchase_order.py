from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from .metal_access import require_feature
from .product import counts_text


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    mt_lc_id = fields.Many2one(
        'metal.lc', string='Letter of Credit', index='btree_not_null', tracking=True, copy=False,
        domain="[('company_id', 'parent_of', company_id), ('state', 'not in', ('closed', 'cancel'))]",
        help="Goods received for this order get a lot named after the LC number.")
    mt_count_summary = fields.Char('Coils / Pieces', compute='_compute_mt_count_summary')
    mt_packing_count = fields.Integer('Packing Lists', compute='_compute_mt_packing_count')
    mt_packing_no = fields.Char(
        'Packing No.', copy=False, tracking=True,
        help="The supplier's packing number, e.g. T038A. Every coil or crate of this order gets a label made of it: "
             "T038A.01, T038A.02... The packing list is then made for you.")
    mt_quality = fields.Char('Quality', copy=False, tracking=True, help="The quality of the goods, e.g. 7K.")
    mt_packing_id = fields.Many2one('metal.packing.list', 'Packing List', copy=False, readonly=True,
                                    index='btree_not_null', help="Made automatically from the order lines.")
    mt_packing_line_ids = fields.One2many('metal.packing.list.line', 'purchase_order_id', 'Coils & Crates',
                                          readonly=True)

    # ------------------------------------------------------------------ labels and the automatic packing list

    @api.model
    def _mt_last_label_number(self, prefix, company):
        """The highest number already used after '<prefix>.' on order lines, packing lists and lots."""
        like = '%s.' % prefix
        names = set(self.env['purchase.order.line'].sudo().search([
            ('mt_label_no', '=like', like + '%'), ('company_id', '=', company.id)]).mapped('mt_label_no'))
        names |= set(self.env['metal.packing.list.line'].sudo().search([
            ('label_no', '=like', like + '%'), ('company_id', '=', company.id)]).mapped('label_no'))
        names |= set(self.env['stock.lot'].sudo().search([
            ('name', '=like', like + '%'), ('company_id', 'in', (False, company.id))]).mapped('name'))
        top = 0
        for name in names:
            tail = name[len(like):]
            if tail.isdigit():
                top = max(top, int(tail))
        return top

    @api.onchange('mt_packing_no')
    def _onchange_mt_packing_no(self):
        for line in self.order_line:
            line._mt_provisional_label()

    def _mt_assign_labels(self):
        """Give every coil / crate line without a label the next number after the order's packing no."""
        for order in self:
            prefix = (order.mt_packing_no or '').strip()
            if not prefix or order.state == 'cancel':
                continue
            lines = order.order_line.filtered(
                lambda l: not l.display_type and not l.mt_label_no and l._mt_is_single_item())
            if not lines:
                continue
            number = self._mt_last_label_number(prefix, order.company_id)
            for line in lines.sorted(lambda l: (l.sequence, l.id)):
                number += 1
                vals = {'mt_label_no': '%s.%02d' % (prefix, number)}
                if not line.mt_count_qty and line.mt_count_uom_id:
                    vals['mt_count_qty'] = 1.0  # one line is one coil or crate: nobody types a quantity
                line.with_context(mt_skip_line_sync=True).write(vals)

    def _mt_sync_packing_list(self):
        """Keep the order's packing list in step with its lines: one row per coil / crate, made for you.

        Only rows made here are touched, and never a row whose coil is already received.
        """
        Packing = self.env['metal.packing.list'].sudo()
        Row = self.env['metal.packing.list.line'].sudo()
        for order in self:
            prefix = (order.mt_packing_no or '').strip()
            if order.state == 'cancel' or not order.mt_lc_id or not prefix:
                continue
            quality = (order.mt_quality or '').strip() or False
            name = Packing._mt_join_name(prefix, quality)
            packing = order.mt_packing_id.sudo()
            shipments = order.mt_lc_id.shipment_ids
            if not packing:
                packing = Packing.create({
                    'name': name, 'packing_no': prefix, 'quality': quality, 'purchase_id': order.id,
                    'lc_id': order.mt_lc_id.id, 'company_id': order.company_id.id,
                    'shipment_id': shipments.id if len(shipments) == 1 else False})
                order.with_context(mt_skip_line_sync=True).mt_packing_id = packing
            else:
                vals = {}
                if packing.lc_id != order.mt_lc_id:
                    vals['lc_id'] = order.mt_lc_id.id
                if packing.name != name:
                    vals.update(name=name, packing_no=prefix, quality=quality)
                if vals:
                    packing.write(vals)
            wanted = order.order_line.filtered(lambda l: not l.display_type and l.mt_label_no).sorted(
                lambda l: (l.sequence, l.id))
            rows = Row.search([('packing_id', '=', packing.id), ('from_order', '=', True)])
            by_line = {row.purchase_line_id.id: row for row in rows if row.purchase_line_id}
            for index, line in enumerate(wanted, 1):
                vals = {'sequence': index * 10, 'product_id': line.product_id.id, 'net_weight': line.product_qty,
                        'gross_weight': line.mt_gross_weight, 'label_no': line.mt_label_no,
                        'purchase_line_id': line.id}
                row = by_line.pop(line.id, None)
                if row is None:
                    Row.create(dict(vals, packing_id=packing.id, from_order=True))
                elif row.state != 'received':
                    changed = {key: value for key, value in vals.items()
                               if (row[key].id if hasattr(row[key], 'id') else row[key]) != value}
                    if changed:
                        row.write(changed)
            gone = rows.filtered(lambda r: r.state != 'received' and (
                not r.purchase_line_id or r.purchase_line_id.id in by_line))
            gone.unlink()

    def _mt_after_change(self):
        self._mt_assign_labels()
        self._mt_sync_packing_list()

    @api.model_create_multi
    def create(self, vals_list):
        orders = super(PurchaseOrder, self.with_context(mt_skip_line_sync=True)).create(vals_list)
        orders._mt_after_change()
        return orders.with_context(mt_skip_line_sync=False)

    def write(self, vals):
        result = super(PurchaseOrder, self.with_context(mt_skip_line_sync=True)).write(vals)
        if {'mt_packing_no', 'mt_quality', 'mt_lc_id', 'order_line', 'state'} & set(vals):
            self._mt_after_change()
        return result

    def _mt_packing_domain(self):
        """Packing lists entered on this order, and older ones whose coils sit on its purchase lines."""
        return ['|', ('purchase_id', 'in', self.ids), ('line_ids.purchase_order_id', 'in', self.ids)]

    def _compute_mt_packing_count(self):
        Packing = self.env['metal.packing.list'].sudo()  # a buyer may count them without the LC right
        for order in self:
            order.mt_packing_count = Packing.search_count(order._mt_packing_domain()) if order.id else 0

    def action_mt_view_packing_lists(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_metal_trade.action_metal_packing_list')
        action.update({
            'domain': self._mt_packing_domain(),
            'context': {'default_purchase_id': self.id, 'default_lc_id': self.mt_lc_id.id,
                        'default_company_id': self.company_id.id},
        })
        return action

    def action_mt_new_packing_list(self):
        """Enter the supplier's packing list while buying: the new list already knows this order and its LC."""
        self.ensure_one()
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        if not self.mt_lc_id:
            raise UserError(self.env._("Choose the Letter of Credit of this purchase order first; "
                                       "a packing list is kept under its LC."))
        shipments = self.mt_lc_id.shipment_ids
        return {
            'type': 'ir.actions.act_window', 'res_model': 'metal.packing.list', 'view_mode': 'form',
            'target': 'current', 'name': self.env._('New Packing List'),
            'context': {'default_purchase_id': self.id, 'default_lc_id': self.mt_lc_id.id,
                        'default_company_id': self.company_id.id,
                        'default_shipment_id': shipments.id if len(shipments) == 1 else False},
        }

    @api.depends('order_line.mt_count_qty', 'order_line.mt_count_uom_id')
    def _compute_mt_count_summary(self):
        for order in self:
            totals = defaultdict(float)
            for line in order.order_line.filtered(lambda l: l.mt_count_qty and l.mt_count_uom_id):
                totals[line.mt_count_uom_id] += line.mt_count_qty
            order.mt_count_summary = counts_text(totals)


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    mt_allowed_count_uom_ids = fields.Many2many('uom.uom', compute='_compute_mt_allowed_count_uom_ids')
    mt_count_uom_id = fields.Many2one(
        'uom.uom', 'Coil/Piece', compute='_compute_mt_count_uom_id', store=True, readonly=False, precompute=True,
        domain="[('id', 'in', mt_allowed_count_uom_ids)]")
    mt_count_qty = fields.Float('Coil/Piece Qty', digits='Product Unit', help="Coils or pieces ordered.")
    mt_gross_weight = fields.Float('G.W (kg)', digits='Product Unit',
                                   help="Gross weight of this coil or crate, packing included. The net weight "
                                        "(N.W) is the quantity of the line.")
    mt_label_no = fields.Char(
        'Label No.', copy=False,
        help="Made from the Packing No. of the order and a running number: T038A.01, T038A.02... It is the "
             "label on the coil or crate and becomes its lot. Every label is used only once.")

    def _mt_is_single_item(self):
        """On a purchase order every goods line is one mother coil or one crate, weighed in kg (client 2026-10-04).

        Only a line whose chosen form is counted in bulk (pieces) is left out; a product without any form is
        a coil like the others.
        """
        self.ensure_one()
        if not self.product_id or self.display_type or self.product_id.type != 'consu':
            return False
        if not self.mt_count_uom_id:
            return True
        form = self.product_id.product_tmpl_id._mt_form(self.mt_count_uom_id)
        return bool(form.mt_track_single or self.mt_count_uom_id in form._mt_single_item_uoms())

    def _mt_provisional_label(self):
        """Show the next label while the line is typed, before the order is saved."""
        self.ensure_one()
        order = self.order_id
        prefix = (order.mt_packing_no or '').strip()
        if not prefix or self.display_type or self.mt_label_no or not self._mt_is_single_item():
            return
        like = '%s.' % prefix
        top = self.env['purchase.order']._mt_last_label_number(prefix, order.company_id or self.env.company)
        for other in order.order_line:
            tail = (other.mt_label_no or '')[len(like):] if (other.mt_label_no or '').startswith(like) else ''
            if tail.isdigit():
                top = max(top, int(tail))
        self.mt_label_no = '%s.%02d' % (prefix, top + 1)
        if not self.mt_count_qty and self.mt_count_uom_id:
            self.mt_count_qty = 1.0

    @api.onchange('product_id', 'mt_count_uom_id')
    def _onchange_mt_single_item(self):
        for line in self:
            if line.product_id and line._mt_is_single_item():
                if line.mt_count_uom_id:
                    line.mt_count_qty = line.mt_count_qty or 1.0
                line._mt_provisional_label()

    @api.constrains('mt_label_no')
    def _check_mt_label_unique(self):
        for line in self.filtered('mt_label_no'):
            twin = self.sudo().search([('id', '!=', line.id), ('mt_label_no', '=', line.mt_label_no),
                                       ('company_id', '=', line.company_id.id)], limit=1)
            if twin:
                raise ValidationError(self.env._(
                    "Label %(label)s is already on %(order)s. Every coil or crate has its own label.",
                    label=line.mt_label_no, order=twin.order_id.name))

    _MT_SYNC_FIELDS = {'product_id', 'product_qty', 'mt_gross_weight', 'mt_label_no', 'mt_count_qty',
                       'mt_count_uom_id', 'sequence', 'order_id'}

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        if not self.env.context.get('mt_skip_line_sync'):
            lines.order_id._mt_after_change()
        return lines

    def write(self, vals):
        result = super().write(vals)
        if not self.env.context.get('mt_skip_line_sync') and self._MT_SYNC_FIELDS & set(vals):
            self.order_id._mt_after_change()
        return result

    def unlink(self):
        orders = self.order_id
        result = super().unlink()
        if not self.env.context.get('mt_skip_line_sync'):
            orders.exists()._mt_after_change()
        return result

    @api.depends('product_id')
    def _compute_mt_allowed_count_uom_ids(self):
        for line in self:
            line.mt_allowed_count_uom_ids = line.product_id.product_tmpl_id.mt_form_ids.count_uom_id

    @api.depends('product_id')
    def _compute_mt_count_uom_id(self):
        for line in self:
            forms = line.product_id.product_tmpl_id.mt_form_ids.count_uom_id
            if line.mt_count_uom_id not in forms:
                line.mt_count_uom_id = forms[:1]

    @api.onchange('mt_count_qty', 'mt_count_uom_id')
    def _onchange_mt_count_qty(self):
        for line in self:
            nominal = line.product_id.product_tmpl_id._mt_nominal_weight(line.mt_count_uom_id) if line.product_id else 0.0
            if line.mt_count_qty and nominal:
                line.product_qty = line.product_id.uom_id._compute_quantity(
                    line.mt_count_qty * nominal, line.product_uom_id or line.product_id.uom_id, round=False)

    def _prepare_stock_move_vals(self, picking, price_unit, product_uom_qty, product_uom):
        values = super()._prepare_stock_move_vals(picking, price_unit, product_uom_qty, product_uom)
        values['mt_count_uom_id'] = self.mt_count_uom_id.id
        if self.mt_count_qty:
            planned = sum(self.move_ids.filtered(
                lambda m: m.state != 'cancel' and m.location_dest_id.usage != 'supplier').mapped('mt_count_qty'))
            values['mt_count_qty'] = max(self.mt_count_qty - planned, 0.0)
        return values
