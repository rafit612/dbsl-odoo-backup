"""What happens to rejected goods.

Client blueprint *Detail Garments Development Project*, point 52: a rejection is not an end state.
Somebody has to decide whether the goods are reworked, sold as second quality, scrapped or sent back
to the supplier, and that decision has to leave a trace and a stock movement.
"""
import base64
import io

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
    # A reworked lot goes back out to be re-dyed and comes back as a new lot, losing weight on the way.
    # The client keeps this as its own register ("Reprocess Lot's Issue & Receive Status", with
    # "8406 / 02670" and "5\9 / RP-61\26"): the rework decision alone does not say what came back, so
    # a lot could be sent for rework and quietly never return.
    reprocess_partner_id = fields.Many2one('res.partner', 'Reprocessed By', tracking=True,
                                           help="The dyer or mill doing the rework.")
    reprocess_challan_no = fields.Char('Reprocess Challan No.', copy=False,
                                       help="The challan the goods went back out on.")
    reprocess_issue_date = fields.Date('Sent for Rework', tracking=True)
    reprocess_issued_kg = fields.Float('Weight Sent', digits=(12, 2))
    reprocess_lot_ref = fields.Char('New Lot Ref.', copy=False,
                                    help="The lot number it came back under, which is not the one it "
                                         "went out as.")
    reprocess_received_kg = fields.Float('Weight Returned', digits=(12, 2))
    reprocess_receipt_date = fields.Date('Returned On', tracking=True)
    reprocess_loss_kg = fields.Float('Rework Loss', compute='_compute_reprocess', store=True,
                                     digits=(12, 2))
    reprocess_loss_pct = fields.Float('Rework Loss (%)', compute='_compute_reprocess', store=True,
                                      digits=(5, 2),
                                      help="Blank until the goods come back, so a lot still out does "
                                           "not read as a total loss.")

    @api.depends('reprocess_issued_kg', 'reprocess_received_kg')
    def _compute_reprocess(self):
        for record in self:
            returned = record.reprocess_received_kg
            record.reprocess_loss_kg = max(record.reprocess_issued_kg - returned, 0.0) if returned else 0.0
            record.reprocess_loss_pct = (
                record.reprocess_loss_kg / record.reprocess_issued_kg * 100.0
            ) if (returned and record.reprocess_issued_kg) else 0.0

    @api.constrains('reprocess_issued_kg', 'reprocess_received_kg', 'qty')
    def _check_reprocess(self):
        for record in self:
            if record.reprocess_issued_kg < 0 or record.reprocess_received_kg < 0:
                raise ValidationError(_("Rework weights cannot be negative."))
            if record.reprocess_issued_kg and record.reprocess_issued_kg > record.qty + 0.001:
                raise ValidationError(_(
                    "%(sent)s kg cannot be sent for rework when only %(qty)s kg was rejected.",
                    sent=f"{record.reprocess_issued_kg:.2f}", qty=f"{record.qty:.2f}"))
            if record.reprocess_received_kg > record.reprocess_issued_kg + 0.001:
                raise ValidationError(_(
                    "More came back from rework than went out: %(back)s kg against %(sent)s kg.",
                    back=f"{record.reprocess_received_kg:.2f}",
                    sent=f"{record.reprocess_issued_kg:.2f}"))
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
        self._garment_cap_deliveries()

    def _garment_cap_deliveries(self):
        """Rejected finished garments (not reworked) leave the customer's open delivery (client, 27 October)."""
        garments = self.filtered(lambda r: r.decision != 'rework' and r.product_id.garment_item_type == 'garment'
                                 and r.plan_id.sale_order_id)
        lines = garments.plan_id.sale_order_id.order_line.filtered(lambda l: l.product_id in garments.product_id)
        lines.sudo()._garment_cap_open_deliveries()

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


class GarmentRejectionReport(models.Model):
    """The Rejected Goods report, in PDF and Excel (client, 27 October)."""
    _inherit = 'garment.rejection'

    def _garment_report_records(self):
        return (self or self.search([])).sorted(lambda r: (r.detected_on or fields.Date.today(), r.id))

    def _garment_report_summary(self):
        """Quantities by stage and decision, each in its own unit."""
        rows = {}
        stages = dict(self._fields['stage']._description_selection(self.env))
        decisions = dict(self._fields['decision']._description_selection(self.env))
        for record in self:
            key = (stages.get(record.stage, ''), decisions.get(record.decision, _('Not decided')), record.uom_id.name or '')
            row = rows.setdefault(key, {'count': 0, 'qty': 0.0})
            row['count'] += 1
            row['qty'] += record.qty
        return [{'stage': s, 'decision': d, 'uom': u, **v} for (s, d, u), v in sorted(rows.items())]

    def action_print_report_pdf(self):
        records = self._garment_report_records()
        return self.env.ref('dotbd_garment_planning.action_report_garment_rejection').report_action(records)

    def action_export_report_excel(self):
        records = self._garment_report_records()
        import xlsxwriter  # noqa: PLC0415 - an Odoo requirement, imported where it is used like Odoo does
        output = io.BytesIO()
        book = xlsxwriter.Workbook(output, {'in_memory': True})
        title = book.add_format({'bold': True, 'font_size': 14})
        head = book.add_format({'bold': True, 'bg_color': '#E8EEF4', 'border': 1, 'text_wrap': True, 'valign': 'vcenter'})
        cell = book.add_format({'border': 1})
        num = book.add_format({'border': 1, 'num_format': '#,##0.000'})
        bold = book.add_format({'border': 1, 'bold': True})
        boldn = book.add_format({'border': 1, 'bold': True, 'num_format': '#,##0.000'})
        stages = dict(self._fields['stage']._description_selection(self.env))
        decisions = dict(self._fields['decision']._description_selection(self.env))
        states = dict(self._fields['state']._description_selection(self.env))

        sheet = book.add_worksheet(_("Rejected Goods")[:31])
        sheet.write(0, 0, _("REJECTED GOODS REPORT"), title)
        sheet.write(1, 0, _("%s records", len(records)))
        heads = [_("Reference"), _("Garment Plan"), _("Sales Order"), _("Stage"), _("Item"), _("Quantity"), _("Unit"),
                 _("Lot / Batch"), _("Supplier"), _("Defects"), _("Reason"), _("Detected On"), _("Decision"),
                 _("Decided by"), _("Decision Date"), _("Status"), _("Remarks")]
        row = 3
        sheet.write_row(row, 0, heads, head)
        first = row + 1
        for record in records:
            row += 1
            values = [record.name or '', record.plan_id.name or '', record.plan_id.sale_order_id.name or '',
                      stages.get(record.stage, ''), record.product_id.display_name or '']
            sheet.write_row(row, 0, values, cell)
            sheet.write_number(row, 5, record.qty, num)
            sheet.write_row(row, 6, [record.uom_id.name or '', record.lot_id.name or '', record.vendor_id.name or '',
                                     ", ".join(record.defect_ids.mapped('name')), record.reason or '',
                                     str(record.detected_on or ''), decisions.get(record.decision, ''),
                                     record.decided_by_id.name or '', str(record.decision_date or ''),
                                     states.get(record.state, ''), record.note or ''], cell)
        row += 1
        sheet.write(row, 0, _("Total"), bold)
        sheet.write_formula(row, 5, "=SUM(F%d:F%d)" % (first + 1, row), boldn)
        sheet.set_column(0, 2, 15)
        sheet.set_column(3, 3, 14)
        sheet.set_column(4, 4, 36)
        sheet.set_column(5, 16, 14)

        sheet = book.add_worksheet(_("Summary")[:31])
        sheet.write(0, 0, _("REJECTED GOODS BY STAGE AND DECISION"), title)
        sheet.write_row(2, 0, [_("Stage"), _("Decision"), _("Records"), _("Quantity"), _("Unit")], head)
        row = 2
        for item in records._garment_report_summary():
            row += 1
            sheet.write(row, 0, item['stage'], cell)
            sheet.write(row, 1, item['decision'], cell)
            sheet.write_number(row, 2, item['count'], cell)
            sheet.write_number(row, 3, item['qty'], num)
            sheet.write(row, 4, item['uom'], cell)
        sheet.set_column(0, 1, 24)
        sheet.set_column(2, 4, 14)

        book.close()
        attachment = self.env['ir.attachment'].create({
            'name': "%s.xlsx" % _("Rejected Goods Report"), 'type': 'binary',
            'datas': base64.b64encode(output.getvalue()),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {'type': 'ir.actions.act_url', 'url': '/web/content/%s?download=true' % attachment.id, 'target': 'self'}
