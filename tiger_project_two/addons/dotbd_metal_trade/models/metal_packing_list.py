from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

from .metal_access import require_feature
from .product import _fmt


class MetalPackingList(models.Model):
    """The supplier's packing list, received coil by coil against the LC (client 2026-09-21).

    The day before delivery the supplier sends the list of coils with their label numbers. At the gate the store
    finds the LC, picks the product by its short code, types the label and the B/L and receives that one coil.
    When every coil of a purchase order is in, the receipt is validated.
    """
    _name = 'metal.packing.list'
    _description = 'Packing List'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char('Packing List No.', required=True, tracking=True,
                       help="Packing No. and Quality joined by a dash, e.g. T038A-7K.")
    packing_no = fields.Char('Packing No.', tracking=True, help="The supplier's number, e.g. T038A in T038A-7K.")
    quality = fields.Char('Quality', tracking=True, help="The quality of the goods, e.g. 7K in T038A-7K.")
    purchase_id = fields.Many2one(
        'purchase.order', 'Purchase Order', check_company=True, index='btree_not_null', tracking=True,
        domain="[('mt_lc_id', '!=', False), ('mt_lc_id', '=?', lc_id)]",
        help="The purchase order this packing list belongs to. It is entered when the goods are bought.")
    date = fields.Date(default=fields.Date.context_today, required=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    lc_id = fields.Many2one('metal.lc', 'Letter of Credit', required=True, check_company=True, tracking=True)
    shipment_id = fields.Many2one('metal.lc.shipment', 'Shipment', domain="[('lc_id', '=', lc_id)]",
                                  check_company=True)
    partner_id = fields.Many2one(related='lc_id.partner_id', string='Supplier')
    bl_number = fields.Char('B/L No.', help="Copied to every coil received from this list unless a line has its own.")
    line_ids = fields.One2many('metal.packing.list.line', 'packing_id', 'Coils', copy=True)
    state = fields.Selection([('draft', 'To Receive'), ('partial', 'Partly Received'), ('done', 'Received')],
                             compute='_compute_state', store=True)
    received_count = fields.Integer(compute='_compute_totals')
    total_count = fields.Integer(compute='_compute_totals')
    net_weight = fields.Float('Net Weight', digits='Product Unit', compute='_compute_totals')
    received_weight = fields.Float('Received Weight', digits='Product Unit', compute='_compute_totals')

    _name_company_uniq = models.Constraint('unique(name, company_id)', 'This packing list number already exists.')

    # ------------------------------------------------------------------ name = packing no. + quality

    @staticmethod
    def _mt_join_name(packing_no, quality):
        return '-'.join(part.strip() for part in (packing_no, quality) if part and part.strip())

    @staticmethod
    def _mt_split_name(name):
        """'T038A-7K' -> ('T038A', '7K'); the quality is what follows the last dash."""
        name = (name or '').strip()
        if '-' not in name:
            return name or False, False
        packing_no, quality = name.rsplit('-', 1)
        return packing_no.strip() or False, quality.strip() or False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name') and (vals.get('packing_no') or vals.get('quality')):
                vals['name'] = self._mt_join_name(vals.get('packing_no'), vals.get('quality'))
            elif vals.get('name') and 'packing_no' not in vals and 'quality' not in vals:
                vals['packing_no'], vals['quality'] = self._mt_split_name(vals['name'])
        return super().create(vals_list)

    def write(self, vals):
        if 'name' in vals and 'packing_no' not in vals and 'quality' not in vals:
            vals = dict(vals)
            vals['packing_no'], vals['quality'] = self._mt_split_name(vals['name'])
        elif ('packing_no' in vals or 'quality' in vals) and 'name' not in vals:
            for packing in self:
                super(MetalPackingList, packing).write(dict(vals, name=self._mt_join_name(
                    vals.get('packing_no', packing.packing_no), vals.get('quality', packing.quality))))
            return True
        return super().write(vals)

    @api.onchange('packing_no', 'quality')
    def _onchange_packing_no_quality(self):
        if self.packing_no or self.quality:
            self.name = self._mt_join_name(self.packing_no, self.quality)

    @api.onchange('name')
    def _onchange_name(self):
        self.packing_no, self.quality = self._mt_split_name(self.name)

    @api.onchange('purchase_id')
    def _onchange_purchase_id(self):
        if self.purchase_id:
            self.lc_id = self.purchase_id.mt_lc_id
            self.shipment_id = self.lc_id.shipment_ids if len(self.lc_id.shipment_ids) == 1 else False

    @api.constrains('purchase_id', 'lc_id')
    def _check_mt_purchase_lc(self):
        for packing in self.filtered('purchase_id'):
            if packing.purchase_id.mt_lc_id != packing.lc_id:
                raise ValidationError(self.env._(
                    "Purchase order %(order)s belongs to Letter of Credit %(order_lc)s, not to %(lc)s.",
                    order=packing.purchase_id.name, order_lc=packing.purchase_id.mt_lc_id.display_name or '-',
                    lc=packing.lc_id.display_name))

    @api.depends('line_ids.state')
    def _compute_state(self):
        for packing in self:
            states = set(packing.line_ids.mapped('state'))
            packing.state = 'done' if states == {'received'} else ('partial' if 'received' in states else 'draft')

    @api.depends('line_ids.state', 'line_ids.net_weight')
    def _compute_totals(self):
        for packing in self:
            received = packing.line_ids.filtered(lambda l: l.state == 'received')
            packing.total_count = len(packing.line_ids)
            packing.received_count = len(received)
            packing.net_weight = sum(packing.line_ids.mapped('net_weight'))
            packing.received_weight = sum(received.mapped('net_weight'))

    @api.onchange('lc_id')
    def _onchange_lc_id(self):
        if self.lc_id and not self.shipment_id and len(self.lc_id.shipment_ids) == 1:
            self.shipment_id = self.lc_id.shipment_ids


class MetalPackingListLine(models.Model):
    """One coil of the packing list, exactly the columns the supplier sends."""
    _name = 'metal.packing.list.line'
    _description = 'Packing List Coil'
    _order = 'packing_id, sequence, id'
    _check_company_auto = True

    packing_id = fields.Many2one('metal.packing.list', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='packing_id.company_id', store=True)
    lc_id = fields.Many2one(related='packing_id.lc_id', store=True)
    sequence = fields.Integer('No.', default=10)
    product_id = fields.Many2one('product.product', 'Product', check_company=True,
                                 domain="[('is_storable', '=', True)]",
                                 help="Search by name or short code.")
    product_code = fields.Char(related='product_id.default_code', string='Short Code')
    packing_purchase_id = fields.Many2one(related='packing_id.purchase_id', string='Order of the Packing List')
    purchase_line_id = fields.Many2one(
        'purchase.order.line', 'Purchase Line', check_company=True,
        domain="[('order_id.mt_lc_id', '=', lc_id), ('product_id', '=', product_id), "
               "('order_id', '=?', packing_purchase_id)]")
    purchase_order_id = fields.Many2one(related='purchase_line_id.order_id', store=True, string='Purchase Order')
    surface = fields.Char('Surface')
    size = fields.Char('Size', help="As printed on the list, e.g. 3.30*1245*COIL.")
    thickness_width = fields.Char('T×W')
    approx_kg = fields.Float('≈ kg', digits='Product Unit')
    net_weight = fields.Float('N.W (kg)', digits='Product Unit', required=True)
    gross_weight = fields.Float('G.W (kg)', digits='Product Unit')
    bl_net_weight = fields.Float('B/L N.W', digits='Product Unit')
    bl_gross_weight = fields.Float('B/L G.W', digits='Product Unit')
    container = fields.Char('Container')
    label_no = fields.Char('Label No.', help="The label stuck on the coil; it becomes the coil's own lot.")
    from_order = fields.Boolean(
        'Made from the Order', copy=False, readonly=True,
        help="Made and kept in step automatically from a purchase order line.")
    item_ref = fields.Char('Coil / Crate No.', compute='_compute_item_ref',
                           help="Coil 1, Coil 2... or Crate 1, Crate 2...: numbered per product on the order.")
    pieces = fields.Integer('Pieces', compute='_compute_item_ref', help="Pieces in this crate.")
    bl_number = fields.Char('B/L No.')
    state = fields.Selection([('pending', 'To Receive'), ('received', 'Received')], default='pending', required=True)
    move_line_id = fields.Many2one('stock.move.line', 'Receipt Line', readonly=True, copy=False)
    lot_id = fields.Many2one('stock.lot', 'Coil Lot', readonly=True, copy=False)

    def _mt_form(self):
        """The form of this coil: the one chosen on its purchase line, else the product's single-item form."""
        self.ensure_one()
        template = self.product_id.product_tmpl_id
        form = template._mt_form(self.purchase_line_id.mt_count_uom_id) if self.purchase_line_id else template.mt_form_ids[:0]
        return form or template.mt_form_ids.filtered(
            lambda f: f.mt_track_single or f.count_uom_id in f._mt_single_item_uoms())[:1]

    @api.depends('product_id', 'sequence', 'packing_id', 'purchase_line_id.mt_count_uom_id',
                 'packing_id.line_ids.product_id', 'packing_id.line_ids.sequence')
    def _compute_item_ref(self):
        crate = self.env.ref('dotbd_metal_trade.uom_crate', raise_if_not_found=False)
        for line in self:
            form = line._mt_form() if line.product_id else False
            kind = self.env._('Crate') if form and crate and form.count_uom_id == crate else self.env._('Coil')
            line.pieces = form.piece_count if form and crate and form.count_uom_id == crate else 0
            siblings = (line.packing_id.line_ids).filtered(lambda l: l.product_id == line.product_id)
            ordered = siblings.sorted(lambda l: (l.sequence, l.id if isinstance(l.id, int) else (l._origin.id or 0)))
            position = (list(ordered).index(line) + 1) if line in ordered else len(ordered) + 1
            line.item_ref = '%s %s' % (kind, position) if line.product_id else False

    @api.constrains('label_no')
    def _check_mt_label_unique(self):
        for line in self.filtered('label_no'):
            twin = self.search([('id', '!=', line.id), ('label_no', '=', line.label_no),
                                ('company_id', '=', line.company_id.id)], limit=1)
            if twin:
                raise ValidationError(self.env._(
                    "Label %(label)s is already on packing list %(packing)s. A coil label can be used only once.",
                    label=line.label_no, packing=twin.packing_id.name))

    @api.constrains('purchase_line_id', 'packing_id')
    def _check_mt_purchase_line_order(self):
        for line in self.filtered('purchase_line_id'):
            order = line.packing_id.purchase_id
            if order and line.purchase_line_id.order_id != order:
                raise ValidationError(self.env._(
                    "Coil No. %(no)s is on purchase line of %(other)s, but packing list %(packing)s belongs to %(order)s.",
                    no=line.sequence, other=line.purchase_line_id.order_id.name, packing=line.packing_id.name,
                    order=order.name))

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id and self.packing_id.lc_id:
            domain = [('order_id.mt_lc_id', '=', self.packing_id.lc_id.id), ('product_id', '=', self.product_id.id)]
            if self.packing_id.purchase_id:  # entered at purchase time: the order may still be a quotation
                domain.append(('order_id', '=', self.packing_id.purchase_id.id))
            else:
                domain.append(('order_id.state', 'in', ('purchase', 'done')))
            self.purchase_line_id = self.env['purchase.order.line'].search(domain, limit=1)

    def _mt_receipt_move(self):
        """The still-open receipt move of this coil's purchase line."""
        self.ensure_one()
        return self.purchase_line_id.move_ids.filtered(
            lambda m: m.state not in ('done', 'cancel') and m.picking_id.picking_type_code == 'incoming')[:1]

    def action_receive(self):
        """Receive this one coil: its label becomes its lot, its net weight the received quantity."""
        require_feature(self.env, 'group_lc_user', self.env._('Letters of Credit'))
        for line in self:
            if line.state == 'received':
                continue
            if not line.product_id or not line.purchase_line_id:
                raise UserError(self.env._("Choose the product of coil No. %s first.", line.sequence))
            if not line.label_no:
                raise UserError(self.env._("Type the label number of coil No. %s.", line.sequence))
            move = line._mt_receipt_move()
            if not move:
                raise UserError(self.env._(
                    "No open receipt for %(product)s on %(order)s — it may be received already.",
                    product=line.product_id.display_name, order=line.purchase_order_id.name))
            # the label may already be a lot, or waiting on a receipt that is not validated yet
            # a coil label is unique for ever, across every product and every LC (client 2026-09-24)
            existing = self.env['stock.lot'].sudo().search([
                ('name', '=', line.label_no), ('company_id', 'in', (False, line.company_id.id))], limit=1)
            pending = self.env['stock.move.line'].sudo().search([
                ('lot_name', '=', line.label_no), ('state', 'not in', ('done', 'cancel')),
                ('mt_packing_line_id', '!=', line.id), ('move_id', '!=', move.id)], limit=1)
            if existing or pending:
                raise UserError(self.env._(
                    "Label %(label)s is already used by another coil (%(product)s). Every coil keeps its own label, "
                    "for ever.", label=line.label_no,
                    product=(existing.product_id or pending.product_id).display_name))
            # the receipt was prepared with one line for the whole quantity; the first coil replaces it
            placeholders = move.move_line_ids.filtered(lambda ml: not ml.mt_packing_line_id and ml.state != 'done')
            placeholders.unlink()
            picking = move.picking_id
            form = line.product_id.product_tmpl_id.mt_form_ids.filtered('mt_track_single')[:1] \
                or line.product_id.product_tmpl_id.mt_form_ids[:1]
            move_line = self.env['stock.move.line'].create({
                'move_id': move.id, 'picking_id': picking.id, 'product_id': line.product_id.id,
                'product_uom_id': move.product_uom.id, 'quantity': line.net_weight,
                'location_id': move.location_id.id, 'location_dest_id': move.location_dest_id.id,
                'lot_name': line.label_no, 'mt_count_qty': 1, 'mt_count_uom_id': form.count_uom_id.id,
                'mt_packing_line_id': line.id, 'picked': True,
            })
            if line.packing_id.shipment_id and not picking.mt_shipment_id:
                picking.mt_shipment_id = line.packing_id.shipment_id
            line.write({'state': 'received', 'move_line_id': move_line.id,
                        'bl_number': line.bl_number or line.packing_id.bl_number})
            picking.message_post(body=self.env._(
                'Coil %(label)s received from packing list %(packing)s: %(weight)s %(unit)s (B/L %(bl)s).',
                label=line.label_no, packing=line.packing_id.name, weight=_fmt(line.net_weight),
                unit=line.product_id.uom_id.name, bl=line.bl_number or '-'))
            line._mt_validate_when_complete(picking)
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False, 'title': self.env._('Coil received'),
                       'message': ', '.join(self.mapped('label_no')),
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    def _mt_validate_when_complete(self, picking):
        """Every coil of the purchase order is in: validate the receipt."""
        coils = self.search([('purchase_order_id', '=', self.purchase_order_id.id)])
        if coils.filtered(lambda l: l.state != 'received'):
            return
        result = picking.with_context(skip_backorder=True, mt_lot_asked=True, skip_sms=True).button_validate()
        if isinstance(result, dict) and result.get('res_model') == 'stock.backorder.confirmation':
            self.env['stock.backorder.confirmation'].with_context(result['context']).create({}).process()
        picking.message_post(body=self.env._('Every coil of %s is received: receipt validated.',
                                             self.purchase_order_id.name))
        for line in coils:
            line.lot_id = line.move_line_id.lot_id
            if line.lot_id and line.packing_id.shipment_id and not line.lot_id.mt_shipment_id:
                line.lot_id.mt_shipment_id = line.packing_id.shipment_id


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    mt_packing_line_id = fields.Many2one('metal.packing.list.line', 'Packing List Coil', index='btree_not_null',
                                         copy=False)
