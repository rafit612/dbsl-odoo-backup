from odoo import fields, models


class MetalLotOrigin(models.AbstractModel):
    """Administrators' smart buttons on a sales order or a delivery: the lots of its products and where they came
    from — their Letters of Credit, shipments, shipping lists and purchase orders (client 2026-10-12)."""
    _name = 'metal.lot.origin'
    _description = 'Product Lots and their Origin'

    mt_origin_lot_count = fields.Integer('Origin Lot Count', compute='_compute_mt_origin')
    mt_origin_lc_count = fields.Integer('Origin LC Count', compute='_compute_mt_origin')
    mt_origin_shipment_count = fields.Integer('Origin Shipment Count', compute='_compute_mt_origin')
    mt_origin_packing_count = fields.Integer('Origin Shipping List Count', compute='_compute_mt_origin')
    mt_origin_purchase_count = fields.Integer('Origin Purchase Count', compute='_compute_mt_origin')

    def _mt_origin_lots(self):
        return self.env['stock.lot']

    def _compute_mt_origin(self):
        for record in self:
            lots = record._mt_origin_lots().sudo()
            record.mt_origin_lot_count = len(lots)
            record.mt_origin_lc_count = len(lots.mt_lc_id)
            record.mt_origin_shipment_count = len(lots.mt_shipment_id)
            record.mt_origin_packing_count = len(lots.mt_packing_id)
            record.mt_origin_purchase_count = len(lots.mt_purchase_id)

    def _mt_origin_open(self, xmlid, records):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(xmlid)
        action.update({'domain': [('id', 'in', records.ids)], 'context': {'create': False}})
        if len(records) == 1:
            action.update({'view_mode': 'form', 'views': [(False, 'form')], 'res_id': records.id})
        return action

    def action_mt_origin_lots(self):
        return self._mt_origin_open('stock.action_production_lot_form', self._mt_origin_lots())

    def action_mt_origin_lcs(self):
        return self._mt_origin_open('dotbd_metal_trade.action_metal_lc', self._mt_origin_lots().sudo().mt_lc_id)

    def action_mt_origin_shipments(self):
        return self._mt_origin_open('dotbd_metal_trade.action_metal_lc_shipment',
                                    self._mt_origin_lots().sudo().mt_shipment_id)

    def action_mt_origin_packings(self):
        return self._mt_origin_open('dotbd_metal_trade.action_metal_packing_list',
                                    self._mt_origin_lots().sudo().mt_packing_id)

    def action_mt_origin_purchases(self):
        return self._mt_origin_open('purchase.purchase_form_action', self._mt_origin_lots().sudo().mt_purchase_id)


class SaleOrder(models.Model):
    _name = 'sale.order'
    _inherit = ['sale.order', 'metal.lot.origin']

    def _mt_origin_lots(self):
        """The lots promised on the lines and the lots that really went out."""
        return self.order_line.mt_lot_ids | self.picking_ids.move_line_ids.lot_id


class StockPicking(models.Model):
    _name = 'stock.picking'
    _inherit = ['stock.picking', 'metal.lot.origin']

    def _mt_origin_lots(self):
        return self.move_line_ids.lot_id
