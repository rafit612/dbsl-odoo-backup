from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from . import garment_calc

GARMENT_STAGES = [
    ('yarn', 'Yarn'),
    ('knitting', 'Knitting'),
    ('dyeing', 'Dyeing'),
    ('accessory', 'Accessories'),
    ('other', 'Other'),
]


class StockRule(models.Model):
    _inherit = 'stock.rule'

    def _should_auto_confirm_procurement_mo(self, p):
        """Garment production orders from sales orders stay draft until the final BOM is
        released (AD-4a). The MTO link (move_dest_ids, sale_line_id) is kept."""
        if p.product_id.garment_item_type == 'garment' and not p.orderpoint_id:
            return False
        return super()._should_auto_confirm_procurement_mo(p)


class MrpBom(models.Model):
    _inherit = 'mrp.bom'

    garment_plan_id = fields.Many2one('garment.plan', 'Garment Plan', index='btree_not_null', copy=False)
    garment_bom_role = fields.Selection([
        ('skeleton', 'Skeleton (waiting for final BOM)'),
        ('fabric', 'Grey Fabric (knitting)'),
        ('dyeing', 'Dyed Fabric (dyeing)'),
        ('final', 'Final Garment BOM'),
    ], 'Garment BOM Role', copy=False)


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    garment_plan_id = fields.Many2one('garment.plan', 'Garment Plan', index='btree_not_null', copy=False)
    garment_plan_line_id = fields.Many2one('garment.plan.line', 'Garment Plan Line', copy=False)

    def action_garment_quality_checks(self):
        """The inspections of this order as a list with checkboxes, instead of one dialog after another."""
        self.ensure_one()
        checks = self.env['quality.check'].search([('production_id', '=', self.id)])
        return {
            'type': 'ir.actions.act_window',
            'name': _("Inspections of %s", self.name),
            'res_model': 'quality.check',
            'view_mode': 'list,form',
            'views': [(self.env.ref('dotbd_garment_planning.quality_check_view_list_garment').id, 'list'),
                      (False, 'form')],
            'domain': [('id', 'in', checks.ids)],
            'context': {'create': False},
        }

    def action_view_garment_plan(self):
        self.ensure_one()
        return self.garment_plan_id._garment_open_form()

    def write(self, vals):
        if 'bom_id' in vals and not self.env.context.get('garment_release'):
            locked = self.filtered(
                lambda p: p.garment_plan_id and p.product_id.garment_item_type == 'garment' and p.state == 'draft'
                and p.bom_id.garment_bom_role == 'skeleton')
            if locked and not self.env.user.has_group('dotbd_garment_planning.group_garment_manager'):
                raise UserError(_(
                    "Garment production orders get their bill of materials when the final BOM is released."))
        return super().write(vals)

    def unlink(self):
        """A garment production order is made once, from the sales order: deleted by mistake, the order
        is stuck (client, 20 October). Only a Garment Planning Manager deletes one; the plan notes it, and
        Recreate Production Orders on the garment plan builds it again."""
        garment = self.filtered(lambda p: p.garment_plan_id or p.garment_plan_line_id)
        if garment and not self.env.su and not self.env.user.has_group('dotbd_garment_planning.group_garment_manager'):
            raise UserError(_(
                "%(orders)s belong to a garment plan and only a Garments Planning Manager can delete them. "
                "To stop one, cancel it instead.", orders=", ".join(garment.mapped('name'))))
        notes = [(p.garment_plan_id, p.name, p.product_id.display_name) for p in garment if p.garment_plan_id]
        res = super().unlink()
        for plan, name, product in notes:
            plan.message_post(body=_(
                "Production order %(name)s (%(product)s) was deleted by %(user)s. Press Recreate Production "
                "Orders to make it again.", name=name, product=product, user=self.env.user.name))
        return res

    def action_confirm(self):
        """A garment order still on its skeleton BOM has no components: release the final BOM first."""
        if not self.env.context.get('garment_release'):
            waiting = self.filtered(
                lambda p: p.garment_plan_id and p.bom_id.garment_bom_role == 'skeleton')
            if waiting:
                raise UserError(_(
                    "%(orders)s wait for their final BOM. Approve and release the final BOM on the garment plan.",
                    orders=', '.join(waiting.mapped('name'))))
        return super().action_confirm()


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    garment_plan_id = fields.Many2one('garment.plan', 'Garment Plan', index='btree_not_null', copy=False)
    garment_stage = fields.Selection(GARMENT_STAGES, 'Garment Stage', copy=False)
    garment_fabric_plan_id = fields.Many2one('garment.fabric.plan', 'Yarn & Fabric Plan', copy=False)
    garment_dyeing_plan_id = fields.Many2one('garment.dyeing.plan', 'Dyeing Plan', copy=False)
    garment_embroidery_plan_id = fields.Many2one('garment.embroidery.plan', 'Embroidery / Printing Plan', copy=False)

    @api.model_create_multi
    def create(self, vals_list):
        orders = super().create(vals_list)
        orders._garment_plan_from_project()
        return orders

    def write(self, vals):
        res = super().write(vals)
        if vals.get('project_id'):
            self._garment_plan_from_project()
        return res

    def _garment_plan_from_project(self):
        """A purchase typed by hand (trims, packing) with the order project belongs to that garment plan:
        it then shows under the plan's Purchases and its receipts get the plan too."""
        for order in self.filtered(lambda o: o.project_id.garment_plan_id and o.garment_plan_id != o.project_id.garment_plan_id):
            order.garment_plan_id = order.project_id.garment_plan_id

    def button_confirm(self):
        # This body had lost its own method and ran inside _garment_plan_from_project, so every purchase
        # order was confirmed the moment it was created: the RFQ stage was skipped, and editing an RFQ
        # (half the yarn to a second spinner) changed a confirmed order instead.
        res = super().button_confirm()
        self._garment_link_generated_documents()
        return res

    def _garment_link_generated_documents(self):
        """Receipts, subcontract MOs and resupply transfers created on confirmation get the plan
        and the order project (the hub, 10_ERP_INTEGRATION_MAP.md)."""
        for order in self.filtered('garment_plan_id'):
            plan = order.garment_plan_id
            productions = order._garment_subcontract_productions()
            resupply = productions.move_raw_ids.move_orig_ids.picking_id
            plan._garment_link_records(order.picking_ids, productions, resupply)

    def _garment_subcontract_productions(self):
        return self.order_line.move_ids.move_orig_ids.production_id


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    garment_plan_id = fields.Many2one(related='order_id.garment_plan_id', store=True, string='Garment Plan')
    garment_yarn_line_id = fields.Many2one('garment.fabric.plan.yarn', 'Yarn Plan Line', copy=False, index='btree_not_null')
    garment_procurement_deadline = fields.Date(related='garment_yarn_line_id.deadline', string='Procurement Deadline')
    garment_qty_balance = fields.Float('Balance', compute='_compute_garment_qty_balance', digits='Product Unit')
    garment_dyeing_line_id = fields.Many2one('garment.dyeing.plan.line', 'Dyeing Plan Line', copy=False, index='btree_not_null')
    garment_embroidery_line_id = fields.Many2one('garment.embroidery.plan.line', 'Embroidery Line', copy=False, index='btree_not_null')
    # Point 20: a fabric development order states what the mill has to make, not only the quantity
    garment_fabric_quality_id = fields.Many2one(
        'garment.fabric.quality', 'Fabric Quality', compute='_compute_garment_fabric_quality',
        store=True, readonly=False, index='btree_not_null')
    garment_construction = fields.Char('Construction', related='garment_fabric_quality_id.construction', readonly=False)
    garment_gsm = fields.Float('GSM', related='garment_fabric_quality_id.gsm', readonly=False)
    garment_width_inch = fields.Float('Width (inch)', related='garment_fabric_quality_id.width_inch', readonly=False)
    garment_yarn_count = fields.Char('Yarn Count', compute='_compute_garment_fabric_quality', store=True, readonly=False)

    @api.depends('product_id')
    def _compute_garment_fabric_quality(self):
        for line in self:
            template = line.product_id.product_tmpl_id
            line.garment_fabric_quality_id = template.garment_fabric_quality_id
            line.garment_yarn_count = template.yarn_count or template.garment_fabric_quality_id.yarn_count


    # client, 27 October: a yarn order states the bags it is for, from the kg ordered
    garment_bag_size = fields.Float('Bag Size (kg)', compute='_compute_garment_bags', digits=(12, 3))
    garment_bags = fields.Integer('No. of Bags', compute='_compute_garment_bags')
    garment_qty_kg = fields.Float('Total KG', compute='_compute_garment_bags', digits=(12, 3))

    @api.depends('product_qty', 'product_uom_id', 'product_id', 'garment_yarn_line_id.bag_capacity')
    def _compute_garment_bags(self):
        kg = self.env.ref('uom.product_uom_kgm', raise_if_not_found=False)
        for line in self:
            size = (line.garment_yarn_line_id.bag_capacity if line.product_id.garment_item_type == 'yarn' else 0.0)
            if line.product_id.garment_item_type == 'yarn' and not size:
                size = line.product_id.bag_capacity or line.company_id.garment_bag_capacity_kg
            qty_kg = 0.0
            if size and kg and line.product_uom_id and line.product_uom_id._has_common_reference(kg):
                qty_kg = line.product_uom_id._compute_quantity(line.product_qty, kg, round=False)
            else:
                size = 0.0      # a unit that is not a weight: no bags
            line.garment_bag_size = size
            line.garment_qty_kg = qty_kg
            line.garment_bags = garment_calc.units_needed(qty_kg, size) if size else 0

    @api.depends('product_qty', 'qty_received')
    def _compute_garment_qty_balance(self):
        for line in self:
            line.garment_qty_balance = max(line.product_qty - line.qty_received, 0.0)


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    garment_plan_id = fields.Many2one('garment.plan', 'Garment Plan', index='btree_not_null', copy=False)
    garment_packing_plan_ids = fields.One2many('garment.packing.plan', 'picking_id', 'Packing Lists')

    # One challan accompanies one physical movement, and one movement is one transfer, so the number
    # lives here rather than on a document of its own. copy=False is what keeps a backorder blank:
    # _create_backorder_picking copies the transfer (stock/models/stock_picking.py:1569), and the rest
    # of a part-delivery arrives on a different paper.
    #
    # The number is a trace key. When yarn that came in on challan 58450 goes on to the knitter, it
    # goes on challan 58450 - the same number, not a new one - so one number finds the yarn at every
    # step (client, 10 October 2026: "eikhane challan number ek thakbe, no new challan number"). That is
    # also what their register shows: "Direct Knitting House", the spinner's challan travelling on to
    # the knitter. So an onward transfer names the ONE receipt it carries, and takes its number.
    garment_challan_no = fields.Char(
        'Challan No.', copy=False, index='btree_not_null', tracking=True,
        compute='_compute_garment_challan_no', store=True, readonly=False, recursive=True,
        help="The challan number these goods travel on. On a receipt, type the supplier's number. On a "
             "transfer sending those goods onward, pick the receipt under From Receipt and the same "
             "number is used.")
    garment_challan_date = fields.Date(
        'Challan Date', copy=False, tracking=True,
        help="The date written on the challan, which can differ from the date the transfer was validated.")
    garment_lot_no = fields.Char(
        'Lot No.', copy=False, tracking=True,
        help="The supplier's lot number for this delivery. A knitter sends each delivery as one lot, so it "
             "is typed once here and put on every lot-tracked line of the receipt that has no lot yet.")
    garment_needs_lot = fields.Boolean(compute='_compute_garment_needs_lot')
    garment_challan_locked = fields.Boolean(compute='_compute_garment_challan_locked')
    garment_challan_date_locked = fields.Boolean(compute='_compute_garment_challan_locked')

    @api.depends('state')
    @api.depends_context('uid')
    def _compute_garment_challan_locked(self):
        """Locked once the transfer is done AND the value is saved - so a forgotten challan can still be typed."""
        # a Garment Planning Manager may still correct a recorded challan; the change is tracked in the chatter
        manager = self.env.user.has_group('dotbd_garment_planning.group_garment_manager')
        for picking in self:
            saved = picking._origin
            done = picking.state == 'done' and not manager
            picking.garment_challan_locked = done and bool(saved.garment_challan_no)
            picking.garment_challan_date_locked = done and bool(saved.garment_challan_date)
    garment_source_picking_id = fields.Many2one(
        'stock.picking', 'From Receipt', copy=False, index='btree_not_null',
        domain="[('garment_challan_no', '!=', False), ('id', '!=', id), "
               "('garment_source_picking_id', '=', False)]",
        help="The receipt these goods came in on. This transfer then carries that receipt's challan "
             "number - the same number follows the goods, so they can be traced by it.")

    # An incoming challan number belongs to the supplier, not to us, and two suppliers legitimately
    # use the same one - the client's own register has a spinner numbering challans "2", "51", "16"
    # beside another numbering them "1356485". Uniqueness is therefore scoped to the partner: it still
    # catches the same challan keyed in twice, which is the mistake that double-counts a delivery.
    # A transfer that carries a receipt's challan onward is left out: it repeats the number on purpose,
    # and the same receipt may go to the knitter in more than one trip.
    _garment_challan_uniq = models.UniqueIndex(
        "(company_id, partner_id, garment_challan_no)"
        " WHERE garment_challan_no IS NOT NULL AND state != 'cancel'"
        " AND garment_source_picking_id IS NULL",
        "This challan number is already recorded against this partner. "
        "Check whether the delivery has been entered twice.",
    )

    @api.depends('garment_source_picking_id.garment_challan_no')
    def _compute_garment_challan_no(self):
        """Carry the receipt's challan number onward; leave a typed number alone."""
        for picking in self:
            source = picking.garment_source_picking_id
            # a transfer with no source keeps whatever was typed - a stored compute has to assign
            picking.garment_challan_no = source.garment_challan_no if source else picking.garment_challan_no

    _garment_challan_fields = ('garment_challan_no', 'garment_challan_date', 'garment_source_picking_id')

    def write(self, vals):
        # Point 2 (12 October): once goods have moved, the paper they moved on is history. A challan
        # typed wrongly is corrected before Validate; after it, the number is what the register and
        # the onward transfers were traced by.
        if (set(vals) & set(self._garment_challan_fields) and not self.env.context.get('garment_challan_edit')
                and not self.env.user.has_group('dotbd_garment_planning.group_garment_manager')):
            done = self.filtered(lambda p: p.state == 'done')
            # a value that is still empty may be filled in (a receipt validated before its challan was
            # typed); what has been recorded cannot be changed
            changed = done.filtered(lambda p: any(
                p[f] and (p[f].id if f == 'garment_source_picking_id' else p[f]) != (
                    fields.Date.to_date(vals[f]) if f == 'garment_challan_date' else vals[f] or False)
                for f in self._garment_challan_fields if f in vals))
            if changed:
                raise UserError(_(
                    "%s is done: its Challan No. and Challan Date can no longer be changed. A Garment Planning "
                    "Manager can correct them.",
                    ", ".join(changed.mapped('name'))))
        return super().write(vals)

    def _create_backorder_picking(self):
        """The rest of a part-delivery still belongs to the same order.

        garment_plan_id is copy=False so that duplicating a transfer by hand does not drag the plan
        along - but a backorder is made by that same copy, and it lost the plan too. Every delivery
        after the first then dropped out of the plan's Transfers. The challan is the opposite case: it
        must stay blank here, because the remainder arrives on a different paper.
        """
        backorder = super()._create_backorder_picking()
        if self.garment_plan_id and not backorder.garment_plan_id:
            backorder.garment_plan_id = self.garment_plan_id
        return backorder

    garment_bag_count = fields.Integer('Yarn Bags', compute='_compute_garment_challan_counts')
    garment_roll_count = fields.Integer('Fabric Rolls', compute='_compute_garment_challan_counts')
    garment_allocation_count = fields.Integer('Allocations', compute='_compute_garment_challan_counts')
    garment_next_challan_count = fields.Integer('Onward Challans', compute='_compute_garment_challan_counts')

    @api.depends('garment_challan_no')
    def _compute_garment_challan_counts(self):
        """What this challan is connected to, for the smart buttons on the transfer."""
        bags = self.env['garment.yarn.bag']._read_group(
            [('picking_id', 'in', self.ids)], ['picking_id'], ['__count'])
        rolls = self.env['garment.fabric.roll']._read_group(
            [('picking_id', 'in', self.ids)], ['picking_id'], ['__count'])
        allocations = self.env['garment.yarn.allocation']._read_group(
            [('picking_id', 'in', self.ids)], ['picking_id'], ['__count'])
        onward = self.env['stock.picking']._read_group(
            [('garment_source_picking_id', 'in', self.ids)], ['garment_source_picking_id'], ['__count'])
        bag_count = {picking.id: count for picking, count in bags}
        roll_count = {picking.id: count for picking, count in rolls}
        allocation_count = {picking.id: count for picking, count in allocations}
        onward_count = {picking.id: count for picking, count in onward}
        for picking in self:
            picking.garment_bag_count = bag_count.get(picking.id, 0)
            picking.garment_roll_count = roll_count.get(picking.id, 0)
            picking.garment_allocation_count = allocation_count.get(picking.id, 0)
            picking.garment_next_challan_count = onward_count.get(picking.id, 0)

    def _garment_challan_action(self, model, name, xmlid=None):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': name,
            'res_model': model,
            'view_mode': 'list,form',
            'domain': [('picking_id', '=', self.id)],
            'context': {'default_picking_id': self.id},
        }

    def action_garment_bags(self):
        return self._garment_challan_action('garment.yarn.bag', _("Yarn Bags on %s", self.name))

    def action_garment_rolls(self):
        return self._garment_challan_action('garment.fabric.roll', _("Fabric Rolls on %s", self.name))

    def action_garment_allocations(self):
        return self._garment_challan_action('garment.yarn.allocation', _("Allocations on %s", self.name))

    def action_garment_next_challans(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Transfers drawing on %s", self.garment_challan_no or self.name),
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('garment_source_picking_id', '=', self.id)],
        }

    @api.constrains('garment_source_picking_id')
    def _check_garment_source_picking(self):
        for picking in self.filtered('garment_source_picking_id'):
            if picking.garment_source_picking_id == picking:
                raise ValidationError(_("A transfer cannot be its own source challan."))

    # ------------------------------------------------------------------
    # Registering what actually arrived on this challan (requirements 4, 5, 6)
    # ------------------------------------------------------------------
    def _garment_received_lines(self, item_types):
        """(yarn line, product, quantity, lot) per done move of the given garment item types.

        The quantity is what this transfer actually moved, not what the plan expected — that is the
        whole point of requirements 4 and 5. A partial delivery therefore registers only its own part,
        and the backorder registers the rest under its own challan.
        """
        self.ensure_one()
        rows = []
        for move in self.move_ids.filtered(
                lambda m: m.state == 'done' and m.product_id.garment_item_type in item_types):
            yarn_line = move.purchase_line_id.garment_yarn_line_id
            lots = move.move_line_ids.filtered('lot_id')
            if lots:
                for move_line in lots:
                    quantity = move_line.product_uom_id._compute_quantity(
                        move_line.quantity, move.product_id.uom_id, round=False)
                    rows.append((yarn_line, move.product_id, quantity, move_line.lot_id))
            else:
                quantity = move.product_uom._compute_quantity(
                    move.quantity, move.product_id.uom_id, round=False)
                rows.append((yarn_line, move.product_id, quantity, self.env['stock.lot']))
        return rows

    def action_garment_register_bags(self):
        """Register the yarn bags that arrived on this challan (requirement 4).

        Bag numbers continue per plan and yarn, never restart per challan, so a bag number identifies
        one physical bag for the life of the order.
        """
        self.ensure_one()
        if self.state != 'done':
            raise UserError(_("Validate %s first — bags are registered for what actually arrived.", self.name))
        if self.env['garment.yarn.bag'].search_count([('picking_id', '=', self.id)]):
            # the button hides once bags exist, but the action must not double them if it is reached anyway
            raise UserError(_(
                "The bags of %s are already registered. Open them with the Yarn Bags button; add a row "
                "there if a bag was missed.", self.name))
        Bag = self.env['garment.yarn.bag']
        created = Bag
        for yarn_line, product, quantity, lot in self._garment_received_lines(('yarn',)):
            if not yarn_line:
                raise UserError(_(
                    "%(product)s on %(picking)s is not linked to a yarn & fabric plan, so there is no "
                    "register to add it to. Buy it through the plan's Create RFQs button, or add the "
                    "bags by hand on the plan.",
                    product=product.display_name, picking=self.name))
            fabric_plan = yarn_line.fabric_plan_id
            fabric_plan._garment_check_yarn_quality()
            capacity = yarn_line.bag_capacity or product.product_tmpl_id.bag_capacity or 0.0
            if not capacity:
                raise UserError(_(
                    "%s has no bag size, so the number of bags cannot be worked out. Set the packaging "
                    "on the yarn line or the bag size on the product.", product.display_name))
            remaining = quantity
            number = Bag._garment_next_bag_number(fabric_plan, product)
            while remaining > 0.0001:
                standard = min(capacity, remaining)
                created |= Bag.create({
                    'fabric_plan_id': fabric_plan.id,
                    'yarn_line_id': yarn_line.id,
                    'product_id': product.id,
                    'packaging_id': yarn_line.packaging_id.id,
                    'vendor_id': self.partner_id.id or yarn_line.vendor_id.id,
                    'bag_no': str(number).zfill(3),
                    'lot_id': lot.id,
                    'picking_id': self.id,
                    'receipt_date': self.garment_challan_date or (self.date_done and self.date_done.date()),
                    'standard_kg': round(standard, 3),
                })
                remaining -= capacity
                number += 1
        if not created:
            return self._garment_notify_challan(
                _("Nothing to register"),
                _("No yarn was received on %s.", self.name), 'info')
        return self._garment_notify_challan(_("Bags registered"), _(
            "%(count)s bags added for challan %(challan)s. Open Yarn Bags and type the actual weight of "
            "each one; the difference is what you claim from the spinner.",
            count=len(created), challan=self.garment_challan_no or self.name))

    def action_garment_register_rolls(self):
        """Register the fabric rolls that arrived on this challan, lot-wise (requirements 5, 6)."""
        self.ensure_one()
        if self.state != 'done':
            raise UserError(_("Validate %s first — rolls are registered for what actually arrived.", self.name))
        if self.env['garment.fabric.roll'].search_count([('picking_id', '=', self.id)]):
            raise UserError(_(
                "The rolls of %s are already registered. Open them with the Fabric Rolls button; add a "
                "row there if a roll was missed.", self.name))
        Roll = self.env['garment.fabric.roll']
        created = Roll
        for _yarn_line, product, quantity, lot in self._garment_received_lines(
                ('grey_fabric', 'dyed_fabric')):
            created |= Roll._garment_register_receipt(self, product, quantity, lot)
        if not created:
            return self._garment_notify_challan(
                _("Nothing to register"),
                _("No fabric was received on %s.", self.name), 'info')
        return self._garment_notify_challan(_("Rolls registered"), _(
            "%(count)s rolls added for challan %(challan)s. Open Fabric Rolls and record the weight, "
            "GSM, width and shade of each one.",
            count=len(created), challan=self.garment_challan_no or self.name))

    def _garment_notify_challan(self, title, message, notification_type='success'):
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': notification_type, 'title': title, 'message': message,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    @api.depends('picking_type_code', 'move_ids.product_id.tracking')
    def _compute_garment_needs_lot(self):
        for picking in self:
            picking.garment_needs_lot = picking.picking_type_code == 'incoming' and any(
                move.product_id.tracking == 'lot' for move in picking.move_ids)

    def _garment_apply_lot_no(self):
        """Put the delivery's lot number on its lot-tracked lines, so nobody opens each line to type it."""
        for picking in self.filtered(lambda p: p.garment_lot_no and p.picking_type_code == 'incoming'
                                     and p.state not in ('done', 'cancel')):
            name = picking.garment_lot_no.strip()
            for line in picking.move_line_ids.filtered(
                    lambda l: l.product_id.tracking == 'lot' and not l.lot_id and not l.lot_name):
                lot = self.env['stock.lot'].search([
                    ('product_id', '=', line.product_id.id), ('name', '=', name),
                    ('company_id', 'in', (picking.company_id.id, False))], limit=1)
                line.write({'lot_id': lot.id} if lot else {'lot_name': name})

    def button_validate(self):
        self._garment_apply_lot_no()
        self._garment_check_failed_quality()
        if not self.env.user.has_group('dotbd_garment_planning.group_garment_delivery_override'):
            self._garment_check_delivery_against_production()
        # a delivery that is short only by garments rejected at inspection has nothing left to back-order
        rejected_only = self._garment_short_by_rejects_only()
        if rejected_only:
            self = self.with_context(picking_ids_not_to_backorder=list(
                set(self.env.context.get('picking_ids_not_to_backorder') or []) | set(rejected_only.ids)))
        sale_lines = self.move_ids.sale_line_id
        res = super().button_validate()
        if res is True and sale_lines:
            sale_lines.sudo()._garment_cap_open_deliveries()
        return res

    def _check_backorder(self):
        return super()._check_backorder() - self._garment_short_by_rejects_only()

    def _garment_short_by_rejects_only(self):
        """Outgoing transfers whose missing quantity is all garments rejected at inspection."""
        result = self.browse()
        for picking in self.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel')):
            short = picking.move_ids.filtered(
                lambda m: m.state != 'cancel' and m.product_uom.compare(m._get_picked_quantity(), m.product_uom_qty) < 0)
            if not short or any(not m.sale_line_id or not m.sale_line_id.garment_rejected_qty for m in short):
                continue
            covered = True
            for line in short.sale_line_id:
                uom = line.product_id.uom_id
                picked = sum(m.product_uom._compute_quantity(m._get_picked_quantity(), uom, round=False)
                             for m in picking.move_ids.filtered(lambda m: m.sale_line_id == line and m.state != 'cancel'))
                other_open = sum(m.product_uom._compute_quantity(m.product_uom_qty, uom, round=False)
                                 for m in line.move_ids.filtered(
                                     lambda m: m.picking_code == 'outgoing' and m.picking_id != picking
                                     and m.state not in ('done', 'cancel')))
                if uom.compare(picked + other_open, line._garment_open_allowed()) < 0:
                    covered = False
                    break
            if covered:
                result |= picking
        return result

    def _garment_check_failed_quality(self):
        """A receipt with a failed garment inspection cannot be put away (questionnaire points 2 and 4).

        Validating it would move failed yarn or fabric into stock, where it is available to a plan and
        hard to pull back. The check has to be settled first: pass it after a re-test, or decide what
        happens to the goods on a Rejected Goods record (rework, downgrade, scrap, return to supplier).
        A Quality Manager can validate anyway, for the cases a rule cannot foresee.
        """
        if self.env.user.has_group('dotbd_garment_planning.group_garment_quality_manager'):
            return
        for picking in self.filtered(lambda p: p.picking_type_code == 'incoming'
                                     and p.state not in ('done', 'cancel')):
            failed = picking.check_ids.filtered(lambda c: c.quality_state == 'fail')
            garment = failed.filtered(lambda c: c.product_id.garment_item_type in
                                      ('yarn', 'grey_fabric', 'dyed_fabric'))
            if garment:
                raise UserError(_(
                    "%(picking)s cannot be validated: %(what)s failed inspection.\n\n"
                    "Settle the inspection first - pass it after a re-test, or open Garments > Quality > "
                    "Rejected Goods and record the decision (rework, downgrade, scrap, or return to the "
                    "supplier). A Quality Manager can validate anyway.",
                    picking=picking.name,
                    what=', '.join(check.product_id.display_name for check in garment)))

    def _garment_check_delivery_against_production(self):
        """DEL-02: a garment sales line cannot ship more than its production orders produced."""
        moves = self.filtered(
            lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel')
            and p.company_id.garment_delivery_control == 'block'
        ).move_ids.filtered(
            lambda m: m.sale_line_id and m.product_id.garment_item_type == 'garment' and m.state != 'cancel')
        errors = []
        for sale_line in moves.sale_line_id:
            productions = self.env['mrp.production'].sudo().search([
                ('sale_line_id', '=', sale_line.id), ('state', '!=', 'cancel')])
            if not productions:
                continue
            uom = sale_line.product_id.uom_id
            produced = sum(productions.mapped('qty_produced'))
            this_delivery = sum(
                m.product_uom._compute_quantity(m.quantity, uom, round=False) for m in moves.filtered(lambda m: m.sale_line_id == sale_line))
            already = sum(
                m.product_uom._compute_quantity(m.quantity, uom, round=False)
                for m in sale_line.move_ids.filtered(
                    lambda m: m.state == 'done' and m.picking_code == 'outgoing'))
            if uom.compare(already + this_delivery, produced) > 0:
                errors.append(_(
                    "%(product)s: delivering %(qty)s (already delivered %(done)s) but only %(produced)s produced.",
                    product=sale_line.product_id.display_name, qty=this_delivery, done=already, produced=produced))
        if errors:
            raise UserError(_(
                "Garments can only be delivered against produced quantities. "
                "A Delivery Override user can validate this transfer.\n\n%s", "\n".join(errors)))


class StockMove(models.Model):
    _inherit = 'stock.move'

    @api.depends('is_subcontract', 'has_tracking', 'picking_id.garment_plan_id')
    def _compute_is_quantity_done_editable(self):
        """Let the storekeeper type the quantity of a part delivery of lot-tracked fabric.

        Odoo locks the quantity of a tracked subcontracted product and sends the user to the Details
        window to enter it per lot. A knitter's delivery is one lot, typed once in Lot No. on the
        receipt, so the quantity is typed on the line like any other receipt.
        """
        res = super()._compute_is_quantity_done_editable()
        for move in self:
            if (move.is_subcontract and move.has_tracking == 'lot' and move.picking_id.garment_plan_id
                    and move.state not in ('done', 'cancel')):
                move.is_quantity_done_editable = True
        return res

    def _action_done(self, cancel_backorder=False):
        moves = super()._action_done(cancel_backorder=cancel_backorder)
        moves.sudo()._garment_restore_subcontract_resupply()
        moves._garment_refresh_stage_states()
        return moves

    def _garment_restore_subcontract_resupply(self):
        """Keep a transfer open for the yarn (or grey fabric) a subcontractor has still to be sent.

        Yarn goes to the knitter in parts while fabric is already coming back in parts - the client's
        requirement 6. Odoo does not cope with that on its own: when part of the fabric is received it
        splits the subcontract order, takes the unsent components off the old part (a negative
        procurement that wipes out the pending resupply transfer), and never orders them for the new,
        still-open part. The storekeeper is left with yarn to send and no transfer to send it on.

        So after such a receipt: work out what each still-open subcontract order needs, subtract what is
        already at the subcontractor and what is already on its way for this plan, and procure the rest
        through the standard resupply rule. The transfer it creates is put on the garment plan.
        """
        Procurement = self.env['stock.rule'].Procurement
        orders = self.filtered(lambda m: m.state == 'done').purchase_line_id.order_id.filtered('garment_plan_id')
        for order in orders:
            plan = order.garment_plan_id
            open_orders = order._garment_subcontract_productions().filtered(
                lambda p: p.state not in ('done', 'cancel'))
            needs = open_orders.move_raw_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
            procurements, origin = [], open_orders[:1].name
            for product in needs.product_id:
                lines = needs.filtered(lambda m: m.product_id == product)
                location = lines[:1].location_id
                on_the_way = self.search([
                    ('product_id', '=', product.id), ('location_dest_id', '=', location.id),
                    ('state', 'not in', ('done', 'cancel')), ('picking_id.garment_plan_id', '=', plan.id)])
                # what is already coming now serves the order that is still open
                on_the_way.write({'move_dest_ids': [fields.Command.set(lines.ids)]})
                short = (sum(lines.mapped('product_qty'))
                         - sum(m.product_uom._compute_quantity(m.quantity, product.uom_id) for m in lines)
                         - sum(on_the_way.mapped('product_qty')))
                # Splitting the order rounds each part's components up on its own, so the parts can ask
                # for a few hundredths more than the whole did. That is not yarn anybody has to send.
                if product.uom_id.compare(short, 5 * product.uom_id.rounding) <= 0:
                    continue
                head = lines[:1]
                procurements.append(Procurement(
                    product, short, product.uom_id, location, head.reference or origin, origin,
                    head.company_id, head._prepare_procurement_values()))
            if not procurements:
                continue
            self.env['stock.rule'].run(procurements)
            created = self.search([
                ('product_id', 'in', needs.product_id.ids), ('location_dest_id', 'in', needs.location_id.ids),
                ('state', 'not in', ('done', 'cancel')), ('picking_id.garment_plan_id', '=', False),
                ('picking_id.origin', '=', origin)])
            for move in created:
                move.move_dest_ids = [fields.Command.set(
                    needs.filtered(lambda m: m.product_id == move.product_id).ids)]
            plan._garment_link_records(created.picking_id)

    def _garment_refresh_stage_states(self):
        """Receipts and resupplies move yarn, knitting and dyeing plans forward automatically."""
        purchase_lines = self.purchase_line_id | self.move_dest_ids.purchase_line_id
        # resupply transfers feed the subcontract MO's components (move_dest_ids)
        productions = self.production_id | self.raw_material_production_id | self.move_dest_ids.raw_material_production_id
        purchase_lines |= productions.move_finished_ids.move_dest_ids.purchase_line_id
        fabric_plans = purchase_lines.order_id.garment_fabric_plan_id
        if productions:
            fabric_plans |= self.env['garment.fabric.plan'].sudo().search([('production_id', 'in', productions.ids)])
        fabric_plans.sudo()._garment_update_progress_state()
        dyeing_plans = purchase_lines.order_id.garment_dyeing_plan_id.sudo()
        dyeing_plans.line_ids._garment_record_sent()
        dyeing_plans._garment_update_progress_state()


class ProjectProject(models.Model):
    _inherit = 'project.project'

    garment_plan_id = fields.Many2one('garment.plan', 'Garment Plan', index='btree_not_null', copy=False)


class QualityCheck(models.Model):
    _inherit = 'quality.check'

    # client, 27 October: the inspector's findings, defects and observations are called Remarks
    additional_note = fields.Text('Remarks')
