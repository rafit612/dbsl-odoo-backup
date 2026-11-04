import re

from markupsafe import Markup

from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from . import garment_calc


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    is_export = fields.Boolean('Export Order')
    export_country_id = fields.Many2one('res.country', 'Export Country')
    export_reference = fields.Char('PO #', help="The buyer's purchase order number.")
    export_cost_center = fields.Char('Cost Centre')
    shipment_ref = fields.Char('Shipment / Container Ref.')
    lc_contract_ref = fields.Char('LC / Contract Ref.')
    garment_plan_ids = fields.One2many('garment.plan', 'sale_order_id', 'Garment Plans', copy=False)
    garment_plan_id = fields.Many2one(
        'garment.plan', 'Garment Plan', compute='_compute_garment_plan_id', store=True)
    is_garment_order = fields.Boolean(compute='_compute_is_garment_order')
    garment_qty_dozen = fields.Float('Dozens', compute='_compute_garment_qty_dozen')
    # client, 27 October: the order's total garment quantity under the order lines
    garment_qty_pcs = fields.Float('Total Garment Quantity', compute='_compute_garment_qty_dozen', digits=(12, 0),
                                   help="Pieces of all the garments on this order.")
    # The order and its plan drift apart the moment a quantity is edited. Not stored on purpose: it is
    # recomputed while the line is being typed, so the button shows before the order is even saved.
    garment_revision_needed = fields.Boolean(
        'Plan Out of Date', compute='_compute_garment_revision_needed',
        help="The order no longer matches its garment plan; a new revision is needed.")
    garment_revision_note = fields.Text('What Changed', compute='_compute_garment_revision_needed')

    @api.depends('state', 'order_line.product_uom_qty', 'order_line.product_id', 'order_line.product_uom_id',
                 'garment_plan_id.state', 'garment_plan_id.line_ids.qty_pcs')
    def _compute_garment_revision_needed(self):
        for order in self:
            plan = order.garment_plan_id
            changes = []
            if plan and plan.state in ('draft', 'running') and order.state == 'sale':
                changes = order._garment_order_changes(plan)
            order.garment_revision_needed = bool(changes)
            order.garment_revision_note = "\n".join(changes) if changes else False

    def _garment_order_changes(self, plan):
        """Where the order's pieces differ from what `plan` was made for, one readable line each."""
        self.ensure_one()
        ordered, planned = {}, {}
        for sol in self._garment_lines():
            pcs = sol.product_uom_id._compute_quantity(sol.product_uom_qty, sol.product_id.uom_id, round=False)
            ordered[sol.product_id] = ordered.get(sol.product_id, 0.0) + pcs
        for line in plan.line_ids:
            planned[line.product_id] = planned.get(line.product_id, 0.0) + line.qty_pcs
        rows = []
        for product in sorted(set(ordered) | set(planned), key=lambda p: p.display_name):
            was, now = planned.get(product, 0.0), ordered.get(product, 0.0)
            if abs(was - now) < 0.001:
                continue
            name = product.with_context(display_default_code=False).display_name
            if not was:
                rows.append(_("%(item)s: new, %(now).0f pcs", item=name, now=now))
            elif not now:
                rows.append(_("%(item)s: %(was).0f → 0 pcs (dropped)", item=name, was=was))
            else:
                rows.append(_("%(item)s: %(was).0f → %(now).0f pcs", item=name, was=was, now=now))
        if rows:
            rows.append(_("Total: %(was).0f → %(now).0f pcs",
                          was=sum(planned.values()), now=sum(ordered.values())))
        return rows

    def action_garment_create_revision(self):
        """Create New Revision from the order itself, where the change was made."""
        self.ensure_one()
        if not self.garment_plan_id:
            raise UserError(_("%s has no garment plan to revise yet.", self.name))
        return self.garment_plan_id.action_replan()

    @api.depends('garment_plan_ids.state')
    def _compute_garment_plan_id(self):
        for order in self:
            order.garment_plan_id = order.garment_plan_ids.filtered(
                lambda p: p.state not in ('cancel', 'superseded'))[:1]

    @api.depends('order_line.product_id.garment_item_type')
    def _compute_is_garment_order(self):
        for order in self:
            order.is_garment_order = bool(order._garment_lines())

    @api.depends('order_line.garment_qty_dozen', 'order_line.product_uom_qty', 'order_line.product_uom_id')
    def _compute_garment_qty_dozen(self):
        for order in self:
            lines = order._garment_lines()
            order.garment_qty_dozen = sum(lines.mapped('garment_qty_dozen'))
            order.garment_qty_pcs = sum(
                l.product_uom_id._compute_quantity(l.product_uom_qty, l.product_id.uom_id, round=False)
                if l.product_uom_id else l.product_uom_qty for l in lines)

    def _garment_lines(self):
        return self.order_line.filtered(
            lambda l: not l.display_type and l.product_id.garment_item_type == 'garment')

    # ------------------------------------------------------------------
    # Confirmation (SO-05, SO-06, SO-07)
    # ------------------------------------------------------------------
    def action_confirm(self):
        garment_orders = self.filtered(lambda o: o._garment_lines())
        garment_orders._garment_check_configuration()
        garment_orders._garment_ensure_skeleton_boms()
        res = super().action_confirm()
        for order in garment_orders.filtered(lambda o: o.state == 'sale' and not o.garment_plan_id):
            order._garment_create_plan()
        return res

    def _garment_check_configuration(self):
        for order in self:
            if order.garment_plan_id:
                raise UserError(_(
                    "Sales order %(order)s already has the active garment plan %(plan)s. "
                    "Ask a planning manager to re-plan instead.",
                    order=order.name, plan=order.garment_plan_id.name))
            company = order.company_id
            if not company.garment_colour_attribute_id or not company.garment_size_attribute_id:
                raise UserError(_("Set the colour and size attributes in Settings > Garments first."))

    def _garment_ensure_skeleton_boms(self):
        """MTO skips production orders for products without a BOM (mrp/models/stock_rule.py:95),
        so a garment gets an empty skeleton BOM until its final BOM is approved (AD-4c)."""
        Bom = self.env['mrp.bom'].sudo()
        for order in self:
            for product in order._garment_lines().product_id:
                if Bom._bom_find(product, company_id=order.company_id.id, bom_type='normal').get(product):
                    continue
                Bom.create({
                    'product_tmpl_id': product.product_tmpl_id.id,
                    'product_qty': 1.0,
                    'product_uom_id': product.uom_id.id,
                    'type': 'normal',
                    'company_id': order.company_id.id,
                    'garment_bom_role': 'skeleton',
                })

    def _garment_create_plan(self, revision=0, project=None):
        """Garment plan, order project from the T&A template, links on MOs and deliveries."""
        self.ensure_one()
        project = project or self.project_id or self._garment_create_project()
        Production = self.env['mrp.production'].sudo()
        plan = self.env['garment.plan'].sudo().create({
            'sale_order_id': self.id,
            'company_id': self.company_id.id,
            'revision': revision,
            'project_id': project.id if project else False,
        })
        productions = Production.search([('sale_line_id', 'in', self._garment_lines().ids)])
        line_vals = []
        for sol in self._garment_lines():
            line_vals.append(fields.Command.create({
                'sale_line_id': sol.id,
                'product_id': sol.product_id.id,
                'qty_pcs': sol.product_uom_id._compute_quantity(sol.product_uom_qty, sol.product_id.uom_id, round=False),
                'production_id': productions.filtered(lambda p: p.sale_line_id == sol)[:1].id,
            }))
        plan.line_ids = line_vals
        productions.write(plan._garment_link_document({}))
        for production in productions:
            line = plan.line_ids.filtered(lambda l: l.sale_line_id == production.sale_line_id)[:1]
            production.garment_plan_line_id = line
        plan._garment_link_records(self.picking_ids.filtered(lambda p: p.state != 'cancel'))
        if project:
            project.sudo().garment_plan_id = plan
            project.task_ids._garment_schedule_tna(plan)
        plan.message_post_with_source(
            'mail.message_origin_link',
            render_values={'self': plan, 'origin': self},
            subtype_xmlid='mail.mt_note',
        )
        missing = self._garment_configuration_warnings()
        if missing:
            plan.message_post(
                body=Markup("<p>%s</p><ul>%s</ul>") % (
                    _("Garment configuration to complete before generating stage plans:"),
                    Markup().join(Markup("<li>%s</li>") % item for item in missing)),
                subtype_xmlid='mail.mt_note')
            plan.activity_schedule(
                'mail.mail_activity_data_todo', summary=_("Complete garment configuration"),
                note=Markup("<br/>").join(missing), user_id=self.user_id.id or self.env.uid)
        return plan

    def _garment_configuration_warnings(self):
        """Spec section 4 "check garment manufacturing configuration": what is missing, not blocking."""
        self.ensure_one()
        warnings = []
        for template in self._garment_lines().product_id.product_tmpl_id.sudo():
            consumptions = template.garment_size_consumption_ids
            if not consumptions:
                warnings.append(_("%s: no size-wise fabric consumption.", template.display_name))
            if not template.garment_accessory_rule_ids:
                warnings.append(_("%s: no accessory or packing rules.", template.display_name))
            for fabric in consumptions.fabric_tmpl_id:
                grey = fabric.garment_grey_fabric_id
                if not grey:
                    warnings.append(_("%s: no grey fabric set.", fabric.display_name))
                elif not grey.product_tmpl_id.garment_yarn_composition_ids:
                    warnings.append(_("%s: no yarn composition.", grey.display_name))
        return warnings

    def _garment_create_project(self):
        self.ensure_one()
        template = self.company_id.garment_tna_template_id
        if not template:
            return self.env['project.project']
        first_line = self._garment_lines()[:1]
        account = self.env['account.analytic.account'].sudo().create(self._prepare_analytic_account_data())
        start = fields.Date.context_today(self)
        # the order project runs from confirmation to the delivery date. An order whose delivery date has already
        # passed (a late order, or one entered after the fact) would otherwise be refused by project's own
        # constraint `date >= date_start`, and the whole confirmation would fail.
        deadline = (self.commitment_date or self.expected_date or fields.Datetime.now()).date()
        values = {
            'name': "%s - %s" % (self.name, self.partner_id.commercial_partner_id.name),
            'account_id': account.id,
            'partner_id': self.partner_id.id,
            'company_id': self.company_id.id,
            'allow_billable': True,
            'sale_line_id': first_line.id,
            'reinvoiced_sale_order_id': self.id,
            'date_start': start,
            'date': max(deadline, start),
            'active': True,
        }
        project = template.sudo().action_create_from_template(values)
        project.task_ids.write({'partner_id': self.partner_id.id})
        self._garment_chain_tasks(project)
        self.sudo().project_id = project
        return project

    def _garment_chain_tasks(self, project):
        """Each T&A activity waits for the one before it (client spec point 56).

        Odoo's own task dependency is used, so the Gantt shows the chain and a late activity
        visibly pushes the ones behind it.
        """
        tasks = project.task_ids.filtered('is_tna_activity').sorted(lambda t: (t.sequence, t.id))
        previous = False
        for task in tasks:
            if previous and previous not in task.depend_on_ids:
                task.sudo().depend_on_ids = [fields.Command.link(previous.id)]
            previous = task
        return tasks

    def _prepare_analytic_account_data(self, prefix=None):
        """Order analytic account named e.g. EXPORT/ABC-USA/S00058 for export garment orders (SO-05)."""
        values = super()._prepare_analytic_account_data(prefix=prefix)
        if self.is_export and not prefix and self._garment_lines():
            partner = re.sub(r'[^A-Za-z0-9]+', '-', self.partner_id.commercial_partner_id.name or '').strip('-').upper()
            parts = [self.company_id.garment_export_analytic_prefix or 'EXPORT', partner, self.name]
            values['name'] = '/'.join(part for part in parts if part)
            values['code'] = self.export_cost_center or values.get('code')
        return values

    def _action_cancel(self):
        res = super()._action_cancel()
        self.garment_plan_ids.filtered(lambda p: p.state in ('draft', 'running')).sudo().action_cancel()
        return res

    def action_view_garment_plan(self):
        self.ensure_one()
        return self.garment_plan_id._garment_open_form()


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    garment_qty_dozen = fields.Float('Dozens', compute='_compute_garment_qty_dozen', store=True)
    garment_gsm = fields.Float(
        'GSM', digits=(12, 2),
        help="Fabric weight the buyer ordered, in grams per square metre. Shown on the garment plan and the reports.")

    @api.depends('product_uom_qty', 'product_uom_id', 'product_id')
    def _compute_garment_qty_dozen(self):
        for line in self:
            if line.product_id and line.product_uom_id:
                pcs = line.product_uom_id._compute_quantity(line.product_uom_qty, line.product_id.uom_id, round=False)
            else:
                pcs = line.product_uom_qty
            line.garment_qty_dozen = garment_calc.to_dozen(pcs)

    # client, 27 October: ordered 2,000, 200 rejected at final inspection, 1,800 delivered - the order keeps
    # its 2,000 while the rejected pieces are not waiting to be delivered
    garment_rejected_qty = fields.Float(
        'Rejected', compute='_compute_garment_rejected_qty', digits='Product Unit',
        help="Garments of this line rejected (and not sent for rework) on a Rejected Goods decision.")
    garment_deliverable_qty = fields.Float(
        'Deliverable', compute='_compute_garment_rejected_qty', digits='Product Unit',
        help="Ordered less rejected: what can still reach the customer.")

    def _compute_garment_rejected_qty(self):
        rejections = self.env['garment.rejection'].sudo().search([
            ('plan_id.sale_order_id', 'in', self.order_id.ids), ('product_id', 'in', self.product_id.ids),
            ('state', 'in', ('decided', 'done')), ('decision', '!=', 'rework')])
        left = {}
        for rejection in rejections:
            key = (rejection.plan_id.sale_order_id, rejection.product_id)
            left[key] = left.get(key, 0.0) + rejection.qty
        # several lines of the same garment: the first lines take the rejected pieces first
        for line in self.sorted(lambda l: (l.order_id.id, l.sequence, l.id)):
            ordered = line.product_uom_id._compute_quantity(line.product_uom_qty, line.product_id.uom_id, round=False) \
                if line.product_uom_id and line.product_id else line.product_uom_qty
            key = (line.order_id, line.product_id)
            rejected = min(left.get(key, 0.0), ordered) if line.product_id.garment_item_type == 'garment' else 0.0
            left[key] = left.get(key, 0.0) - rejected
            line.garment_rejected_qty = rejected
            line.garment_deliverable_qty = ordered - rejected

    def _garment_open_allowed(self):
        """Pieces this line may still have waiting on deliveries: deliverable less delivered."""
        self.ensure_one()
        uom = self.product_id.uom_id
        delivered = sum(m.product_uom._compute_quantity(m.quantity, uom, round=False) for m in self.move_ids.filtered(
            lambda m: m.state == 'done' and m.picking_code == 'outgoing'))
        returned = sum(m.product_uom._compute_quantity(m.quantity, uom, round=False) for m in self.move_ids.filtered(
            lambda m: m.state == 'done' and m.picking_code == 'incoming'))
        return max(self.garment_deliverable_qty - delivered + returned, 0.0)

    def _garment_cap_open_deliveries(self):
        """Rejected garments are not waiting to be delivered: open delivery moves above what is still
        deliverable are reduced (the latest first) and cancelled when nothing is left."""
        for line in self.filtered(lambda l: l.product_id.garment_item_type == 'garment' and l.garment_rejected_qty):
            uom = line.product_id.uom_id
            moves = line.move_ids.filtered(
                lambda m: m.picking_code == 'outgoing' and m.state not in ('done', 'cancel')
            ).sorted(lambda m: (m.date, m.id), reverse=True)
            excess = sum(m.product_uom._compute_quantity(m.product_uom_qty, uom, round=False) for m in moves) \
                - line._garment_open_allowed()
            for move in moves:
                if uom.compare(excess, 0.0) <= 0:
                    break
                qty = move.product_uom._compute_quantity(move.product_uom_qty, uom, round=False)
                cut = min(qty, excess)
                excess -= cut
                if move.quantity:
                    move._do_unreserve()
                if uom.compare(qty - cut, 0.0) <= 0:
                    move._action_cancel()
                else:
                    move.product_uom_qty = uom._compute_quantity(qty - cut, move.product_uom, round=False)
                    move._action_assign()
                if move.picking_id:
                    move.picking_id.message_post(body=_(
                        "%(qty)s %(product)s rejected at inspection: not to be delivered (%(order)s keeps the "
                        "ordered quantity).", qty="%g" % cut, product=line.product_id.display_name,
                        order=line.order_id.name))
            pickings = moves.picking_id.filtered(lambda p: p.state not in ('done', 'cancel')
                                                 and all(m.state == 'cancel' for m in p.move_ids))
            pickings.action_cancel()

    def _garment_allowed_units(self):
        """Garments are ordered in pieces or dozens only (client, 27 October)."""
        self.ensure_one()
        dozen = self.env.ref('uom.product_uom_dozen', raise_if_not_found=False)
        return self.product_id.uom_id | (dozen or self.env['uom.uom'])

    @api.depends('product_id')
    def _compute_allowed_uom_ids(self):
        super()._compute_allowed_uom_ids()
        for line in self.filtered(lambda l: l.product_id.garment_item_type == 'garment'):
            line.allowed_uom_ids = line._garment_allowed_units()

    @api.constrains('product_uom_id', 'product_id')
    def _check_garment_unit(self):
        for line in self.filtered(lambda l: l.product_id.garment_item_type == 'garment' and l.product_uom_id):
            if line.product_uom_id not in line._garment_allowed_units():
                raise ValidationError(_(
                    "%(garment)s is ordered in %(units)s only.", garment=line.product_id.display_name,
                    units=_(" or ").join(line._garment_allowed_units().mapped('name'))))
