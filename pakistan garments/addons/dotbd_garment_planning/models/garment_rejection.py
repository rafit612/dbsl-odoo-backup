"""What happens to rejected goods.

Client blueprint *Detail Garments Development Project*, point 52: a rejection is not an end state.
Somebody has to decide whether the goods are reworked, sold as second quality, scrapped or sent back
to the supplier, and that decision has to leave a trace and a stock movement.
"""
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

REJECTION_STAGES = [
    ('yarn', 'Yarn'),
    ('grey', 'Grey Fabric'),
    ('dyed', 'Dyed Fabric'),
    ('cutting', 'Cutting'),
    ('embroidery', 'Embroidery / Printing'),
    ('sewing', 'Sewing'),
    ('finishing', 'Finishing'),
    ('packing', 'Packing'),
]
DECISIONS = [
    ('rework', 'Rework'),
    ('downgrade', 'Downgrade (second quality)'),
    ('scrap', 'Scrap'),
    ('return', 'Return to Supplier'),
]


class GarmentRejection(models.Model):
    _name = 'garment.rejection'
    _description = 'Rejected Goods Decision'
    _inherit = ['garment.stage.mixin']
    _order = 'id desc'

    _garment_sequence_code = 'garment.rejection'
    _garment_editable_states = ('draft',)

    state = fields.Selection([
        ('draft', 'Draft'),
        ('decided', 'Decision Taken'),
        ('done', 'Closed'),
        ('cancel', 'Cancelled'),
    ], default='draft', required=True, tracking=True, copy=False)
    stage = fields.Selection(REJECTION_STAGES, required=True, default='grey', tracking=True)
    decision = fields.Selection(DECISIONS, tracking=True)
    product_id = fields.Many2one('product.product', 'Item', required=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    qty = fields.Float('Quantity', digits=(12, 3), required=True)
    lot_id = fields.Many2one('stock.lot', 'Lot / Batch', domain="[('product_id', '=', product_id)]")
    roll_id = fields.Many2one('garment.fabric.roll', 'Roll')
    vendor_id = fields.Many2one('res.partner', 'Supplier')
    defect_ids = fields.Many2many('garment.defect', string='Defects')
    reason = fields.Char('Reason')
    detected_on = fields.Date('Detected On', default=fields.Date.context_today)
    decided_by_id = fields.Many2one('res.users', 'Decided by', readonly=True, copy=False)
    decision_date = fields.Date('Decision Date', readonly=True, copy=False)
    location_id = fields.Many2one('stock.location', 'From Location', domain=[('usage', '=', 'internal')])
    scrap_id = fields.Many2one('stock.scrap', 'Scrap', readonly=True, copy=False)
    picking_id = fields.Many2one('stock.picking', 'Return Transfer', readonly=True, copy=False)
    note = fields.Char('Remarks')

    @api.constrains('qty')
    def _check_qty(self):
        for record in self:
            if record.qty <= 0:
                raise ValidationError(_("A rejected quantity must be above zero."))

    def _garment_take_decision(self, decision):
        self.ensure_one()
        if self.state == 'cancel':
            raise UserError(_("%s is cancelled.", self.name))
        self.write({
            'decision': decision,
            'state': 'decided',
            'decided_by_id': self.env.user.id,
            'decision_date': fields.Date.context_today(self),
        })

    def action_rework(self):
        """Back into the process: the goods stay in stock and the stage is repeated."""
        for record in self:
            record._garment_take_decision('rework')
        return self._garment_notify(_("Sent for rework"), _(
            "The goods stay in stock; repeat the stage that rejected them and record the new quantity there."))

    def action_downgrade(self):
        """Second quality: kept in stock, sold at a lower price, never mixed with the export order."""
        for record in self:
            record._garment_take_decision('downgrade')
            leftover = self.env['stock.location'].search([
                ('garment_stage_code', '=', 'leftover'), ('company_id', 'in', (record.company_id.id, False)),
            ], limit=1)
            if leftover and record.location_id and record.location_id != leftover:
                record._garment_internal_move(leftover)
        return self._garment_notify(_("Downgraded"), _(
            "Recorded as second quality and moved to the leftover location where one exists."))

    def action_scrap(self):
        """A real stock scrap, so the loss is in the accounts and not only in a comment."""
        for record in self:
            if record.scrap_id:
                continue
            scrap = self.env['stock.scrap'].create({
                'product_id': record.product_id.id,
                'scrap_qty': record.qty,
                'product_uom_id': record.product_id.uom_id.id,
                'lot_id': record.lot_id.id,
                'company_id': record.company_id.id,
                'origin': record.name,
                **({'location_id': record.location_id.id} if record.location_id else {}),
            })
            scrap.action_validate()
            record.scrap_id = scrap
            record._garment_take_decision('scrap')
        return self._garment_notify(_("Scrapped"), _(
            "A stock scrap was validated, so the quantity and its value leave stock."))

    def action_return_to_supplier(self):
        """An outgoing transfer back to the supplier; the claim follows on the purchase order."""
        for record in self:
            if record.picking_id:
                continue
            if not record.vendor_id:
                raise UserError(_("Set the supplier of %s before returning the goods.", record.name))
            picking_type = self.env['stock.picking.type'].search([
                ('code', '=', 'outgoing'), ('company_id', '=', record.company_id.id)], limit=1)
            if not picking_type:
                raise UserError(_("No delivery operation type is configured."))
            source = record.location_id or picking_type.default_location_src_id
            destination = record.vendor_id.with_company(record.company_id).property_stock_supplier \
                or self.env.ref('stock.stock_location_suppliers', raise_if_not_found=False)
            values = {
                'partner_id': record.vendor_id.id,
                'picking_type_id': picking_type.id,
                'location_id': source.id,
                'location_dest_id': destination.id,
                'origin': record.name,
                'company_id': record.company_id.id,
                'move_ids': [fields.Command.create({
                    'product_id': record.product_id.id,
                    'product_uom_qty': record.qty,
                    'product_uom': record.product_id.uom_id.id,
                    'location_id': source.id,
                    'location_dest_id': destination.id,
                    'company_id': record.company_id.id,
                })],
            }
            if record.plan_id:
                values = record.plan_id._garment_link_document(values)
            picking = self.env['stock.picking'].create(values)
            picking.action_confirm()
            record.picking_id = picking
            record._garment_take_decision('return')
        return self._garment_notify(_("Return created"), _(
            "A delivery back to the supplier is waiting in Inventory. Validate it there and claim the value "
            "on the purchase order."))

    def _garment_internal_move(self, destination):
        self.ensure_one()
        picking_type = self.env['stock.picking.type'].search([
            ('code', '=', 'internal'), ('company_id', '=', self.company_id.id)], limit=1)
        if not picking_type:
            return False
        values = {
            'picking_type_id': picking_type.id,
            'location_id': self.location_id.id,
            'location_dest_id': destination.id,
            'origin': self.name,
            'company_id': self.company_id.id,
            'move_ids': [fields.Command.create({
                'product_id': self.product_id.id,
                'product_uom_qty': self.qty,
                'product_uom': self.product_id.uom_id.id,
                'location_id': self.location_id.id,
                'location_dest_id': destination.id,
                'company_id': self.company_id.id,
            })],
        }
        if self.plan_id:
            values = self.plan_id._garment_link_document(values)
        picking = self.env['stock.picking'].create(values)
        picking.action_confirm()
        self.picking_id = picking
        return picking

    def action_done(self):
        for record in self:
            if record.state != 'decided':
                raise UserError(_("Take a decision on %s first.", record.name))
            record.state = 'done'
        return True

    def action_cancel(self):
        self.write({'state': 'cancel'})

    def action_reset_draft(self):
        self._garment_require_manager()
        self.filtered(lambda r: r.state in ('decided', 'done')).write({'state': 'draft'})
