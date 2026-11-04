from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import UserError

BUYABLE_STATES = ('approved', 'po_created', 'yarn_received', 'fabric_ready')


class GarmentYarnPurchaseWizard(models.TransientModel):
    """Buy the yarn still to order from one or several vendors (client, 14 October).

    One row per yarn and vendor: to split a yarn, lower the kilos on its row and add a row for the same
    yarn with the other vendor. Each vendor gets one RFQ, linked to the yarn line like Create RFQs."""
    _name = 'garment.yarn.purchase.wizard'
    _description = 'Buy Yarn from Several Vendors'

    fabric_plan_ids = fields.Many2many('garment.fabric.plan', string='Yarn & Fabric Plans', readonly=True)
    line_ids = fields.One2many('garment.yarn.purchase.wizard.line', 'wizard_id', string='Purchases')
    summary = fields.Html(compute='_compute_summary')

    @api.model
    def _garment_open(self, fabric_plans):
        fabric_plans = fabric_plans.filtered(lambda f: f.state in BUYABLE_STATES and f.has_yarn_to_order)
        if not fabric_plans:
            raise UserError(_("No yarn is left to buy. Approve the Yarn & Fabric Plan first, or add Extra Fabric."))
        wizard = self.create({
            'fabric_plan_ids': [fields.Command.set(fabric_plans.ids)],
            'line_ids': [fields.Command.create({
                'yarn_line_id': line.id, 'vendor_id': line.vendor_id.id, 'qty': line.qty_to_order,
            }) for line in fabric_plans.yarn_line_ids if line.product_id
                and line.product_id.uom_id.compare(line.qty_to_order, 0) > 0],
        })
        return {
            'type': 'ir.actions.act_window', 'name': _('Buy Yarn from Several Vendors'),
            'res_model': self._name, 'res_id': wizard.id, 'view_mode': 'form', 'target': 'new',
        }

    @api.depends('line_ids.qty', 'line_ids.yarn_line_id')
    def _compute_summary(self):
        for wizard in self:
            rows = []
            for yarn_line in wizard.fabric_plan_ids.yarn_line_ids.filtered(
                    lambda l: l.product_id and l.product_id.uom_id.compare(l.qty_to_order, 0) > 0):
                chosen = sum(wizard.line_ids.filtered(lambda r: r.yarn_line_id == yarn_line).mapped('qty'))
                rows.append(_("%(yarn)s: still to order %(todo).2f kg, in these rows %(chosen).2f kg",
                              yarn=yarn_line.product_id.display_name, todo=yarn_line.qty_to_order, chosen=chosen))
            wizard.summary = '<br/>'.join(rows)

    def action_create_rfqs(self):
        self.ensure_one()
        rows = self.line_ids.filtered(lambda r: r.qty > 0)
        if not rows:
            raise UserError(_("Type the kilos to buy on at least one row."))
        if rows.filtered(lambda r: not r.vendor_id):
            raise UserError(_("Choose a vendor on every row."))
        closed = rows.yarn_line_id.fabric_plan_id.filtered(lambda f: f.state not in BUYABLE_STATES)
        if closed:
            raise UserError(_("%s is no longer approved: nothing can be bought for it.", ", ".join(closed.mapped('name'))))
        by_yarn = defaultdict(float)
        for row in rows:
            by_yarn[row.yarn_line_id] += row.qty
        for yarn_line, qty in by_yarn.items():
            if yarn_line.product_id.uom_id.compare(qty, yarn_line.qty_to_order) > 0:
                raise UserError(_(
                    "%(yarn)s: the rows add up to %(qty).2f kg but only %(todo).2f kg is still to order. "
                    "To buy more than the plan needs, type Extra Fabric on the Yarn & Fabric Plan first.",
                    yarn=yarn_line.product_id.display_name, qty=qty, todo=yarn_line.qty_to_order))
        orders = self.env['purchase.order']
        for fabric_plan in rows.yarn_line_id.fabric_plan_id:
            plan_rows = rows.filtered(lambda r: r.yarn_line_id.fabric_plan_id == fabric_plan)
            orders |= fabric_plan._garment_create_rfq_orders([(r.yarn_line_id, r.vendor_id, r.qty) for r in plan_rows])
        message = _("%s created. Check them and press Confirm Order.", ", ".join(orders.mapped('name')))
        for fabric_plan in rows.yarn_line_id.fabric_plan_id:
            fabric_plan.message_post(body=message)
        return self.env['garment.fabric.plan']._garment_notify(_("RFQs created"), message)


class GarmentYarnPurchaseWizardLine(models.TransientModel):
    _name = 'garment.yarn.purchase.wizard.line'
    _description = 'Buy Yarn from Several Vendors: row'

    wizard_id = fields.Many2one('garment.yarn.purchase.wizard', required=True, ondelete='cascade')
    yarn_line_id = fields.Many2one(
        'garment.fabric.plan.yarn', 'Yarn', required=True,
        domain="[('fabric_plan_id', 'in', parent.fabric_plan_ids)]")
    product_id = fields.Many2one(related='yarn_line_id.product_id', string='Yarn Product')
    fabric_plan_id = fields.Many2one(related='yarn_line_id.fabric_plan_id', string='Yarn & Fabric Plan')
    vendor_id = fields.Many2one('res.partner', 'Vendor', required=True)
    qty = fields.Float('KG to Buy', digits=(12, 2))

    @api.onchange('yarn_line_id')
    def _onchange_yarn_line_id(self):
        """A new row for a yarn already in the list gets the kilos the other rows leave."""
        for row in self.filtered('yarn_line_id'):
            others = row.wizard_id.line_ids.filtered(lambda r: r.yarn_line_id == row.yarn_line_id and r != row)
            row.qty = max(row.yarn_line_id.qty_to_order - sum(others.mapped('qty')), 0.0)
