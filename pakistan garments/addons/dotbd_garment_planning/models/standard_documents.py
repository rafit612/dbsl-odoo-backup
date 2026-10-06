from odoo import _, api, fields, models
from odoo.exceptions import UserError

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


    @api.depends('product_qty', 'qty_received')
    def _compute_garment_qty_balance(self):
        for line in self:
            line.garment_qty_balance = max(line.product_qty - line.qty_received, 0.0)


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    garment_plan_id = fields.Many2one('garment.plan', 'Garment Plan', index='btree_not_null', copy=False)
    garment_packing_plan_ids = fields.One2many('garment.packing.plan', 'picking_id', 'Packing Lists')

    def button_validate(self):
        self._garment_check_failed_quality()
        if not self.env.user.has_group('dotbd_garment_planning.group_garment_delivery_override'):
            self._garment_check_delivery_against_production()
        return super().button_validate()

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

    def _action_done(self, cancel_backorder=False):
        moves = super()._action_done(cancel_backorder=cancel_backorder)
        moves._garment_refresh_stage_states()
        return moves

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
