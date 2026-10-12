from collections import defaultdict

from markupsafe import Markup, escape

from odoo import api, fields, models

from .product import _fmt, counts_text


class StockLot(models.Model):
    _inherit = 'stock.lot'

    mt_lc_id = fields.Many2one('metal.lc', 'Letter of Credit', index='btree_not_null',
                               help="LC under which this stock was imported. Cut coils and pieces keep it.")
    mt_count_text = fields.Char('Coils / Pieces On Hand', compute='_compute_mt_count_text')
    mt_shipment_id = fields.Many2one('metal.lc.shipment', 'LC Shipment', index='btree_not_null',
                                     domain="[('lc_id', '=', mt_lc_id)]")
    mt_packing_id = fields.Many2one('metal.packing.list', 'Shipping List', index='btree_not_null',
                                    help="The shipping list this coil came with. Coils cut from it keep it.")
    mt_purchase_id = fields.Many2one('purchase.order', 'Purchase Order', index='btree_not_null',
                                     help="The purchase order this coil was bought on. Coils cut from it keep it.")

    def _mt_origin_note(self, title, qty_by_lot=None):
        """A chatter table: each coil with its kg, LC, purchase order, shipping list and shipment."""
        _ = self.env._
        lots = self.sudo()
        head = Markup('').join(Markup('<th style="padding:2px 8px;text-align:left;">%s</th>') % label for label in (
            _('Coil'), _('Weight'), _('Letter of Credit'), _('Purchase Order'), _('Shipping List'), _('Shipment')))
        body = Markup('')
        for lot in lots:
            qty = (qty_by_lot or {}).get(lot.id)
            cells = (lot.name, '%s %s' % (_fmt(qty), lot.product_id.uom_id.name) if qty else '', lot.mt_lc_id.name or '',
                     lot.mt_purchase_id.name or '', lot.mt_packing_id.name or '', lot.mt_shipment_id.name or '')
            body += Markup('<tr>%s</tr>') % Markup('').join(
                Markup('<td style="padding:2px 8px;">%s</td>') % escape(cell) for cell in cells)
        return Markup('<p><b>%s</b></p><table style="border-collapse:collapse;"><tr>%s</tr>%s</table>') % (
            title, head, body)

    def _compute_mt_count_text(self):
        data = self.env['metal.stock.count.report'].sudo()._read_group(
            [('lot_id', 'in', self.ids), ('count_uom_id', '!=', False)], ['lot_id', 'count_uom_id'], ['count_qty:sum'])
        per_lot = defaultdict(lambda: defaultdict(float))
        for lot, uom, qty in data:
            per_lot[lot.id][uom] += qty
        for lot in self:
            lot.mt_count_text = counts_text(per_lot[lot.id])

    @api.model
    def _mt_next_lot_names(self, product, base, count, company):
        """['LC-0425-001-01', ...]: one lot name per coil, continuing the numbers already used."""
        existing = self.sudo().search([('product_id', '=', product.id), ('name', '=like', '%s-%%' % base),
                                       ('company_id', 'in', (company.id, False))])
        used = set()
        for lot in existing:
            tail = lot.name[len(base) + 1:]
            if tail.isdigit():
                used.add(int(tail))
        names, number = [], 1
        while len(names) < count:
            if number not in used:
                names.append('%s-%02d' % (base, number))
            number += 1
        return names

    @api.model
    def _mt_find_lc_lot(self, lc, product, company, name=None):
        return self.search([
            ('name', '=', name or lc.name), ('product_id', '=', product.id),
            '|', ('company_id', '=', False), ('company_id', 'in', company.parent_ids.ids),
        ], limit=1)


class StockQuant(models.Model):
    _inherit = 'stock.quant'

    mt_count_text = fields.Char('Coils / Pieces', compute='_compute_mt_count_text')
    # stored so the stock can be grouped and filtered by them
    mt_lc_id = fields.Many2one(related='lot_id.mt_lc_id', string='LC', store=True, index='btree_not_null')
    mt_shipment_id = fields.Many2one(related='lot_id.mt_shipment_id', string='LC Shipment', store=True,
                                     index='btree_not_null')
    mt_packing_id = fields.Many2one(related='lot_id.mt_packing_id', string='Shipping List', store=True,
                                    index='btree_not_null')
    mt_purchase_id = fields.Many2one(related='lot_id.mt_purchase_id', string='Purchase Order', store=True,
                                     index='btree_not_null')

    def _compute_mt_count_text(self):
        data = self.env['metal.stock.count.report'].sudo()._read_group(
            [('product_id', 'in', self.product_id.ids), ('location_id', 'in', self.location_id.ids),
             ('count_uom_id', '!=', False)],
            ['product_id', 'location_id', 'lot_id', 'count_uom_id'], ['count_qty:sum'])
        per_key = defaultdict(lambda: defaultdict(float))
        for product, location, lot, uom, qty in data:
            per_key[(product.id, location.id, lot.id)][uom] += qty
        for quant in self:
            quant.mt_count_text = counts_text(per_key[(quant.product_id.id, quant.location_id.id, quant.lot_id.id)])


class StockLandedCost(models.Model):
    _inherit = 'stock.landed.cost'

    mt_lc_id = fields.Many2one('metal.lc', 'Letter of Credit', index='btree_not_null',
                               domain="[('company_id', 'parent_of', company_id)]")
    mt_shipment_id = fields.Many2one('metal.lc.shipment', 'LC Shipment', index='btree_not_null',
                                     domain="[('lc_id', '=', mt_lc_id)]")

    @api.onchange('mt_lc_id')
    def _onchange_mt_lc_id(self):
        if self.mt_lc_id and not self.picking_ids:
            self.picking_ids = self.mt_lc_id._mt_receipts()
