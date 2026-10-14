import math
import re
from collections import defaultdict

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from ..models.metal_access import require_feature
from ..models.product import _fmt

MAX_SERIALS = 1000  # per product and run: a serial is one unit, a big quantity would mean thousands of records


class MetalLotGenerator(models.TransientModel):
    """Lots and serial numbers for products tracked by them (client 2026-10-14).

    1. Stock of a tracked product lying without a lot / serial gets generated numbers: only the label changes,
       the quantity, the place and the value stay (no stock move).
    2. A tracked product with no stock at all can get demo stock with new lots / serials, through Odoo's own
       inventory adjustment (moves and value as usual) — for test and demo databases."""
    _name = 'metal.lot.generator'
    _description = 'Lot / Serial Number Generator'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    state = fields.Selection([('draft', 'Choose'), ('preview', 'Preview'), ('done', 'Done')], default='draft')
    product_ids = fields.Many2many('product.product', string='Only These Products',
                                   domain="[('tracking', '!=', 'none'), ('is_storable', '=', True)]",
                                   help="Empty: every product tracked by lot or serial number.")
    categ_id = fields.Many2one('product.category', 'Only This Category')
    do_label = fields.Boolean('Give numbers to stock without a lot / serial', default=True)
    do_demo = fields.Boolean('Put demo stock on tracked products with no stock',
                             help="Adds real stock through an inventory adjustment: for test and demo databases.")
    location_id = fields.Many2one('stock.location', 'Demo Stock In', domain="[('usage', '=', 'internal')]",
                                  default=lambda self: self.env['stock.warehouse'].search(
                                      [('company_id', '=', self.env.company.id)], limit=1).lot_stock_id)
    demo_lots = fields.Integer('Lots per Product', default=2)
    demo_qty = fields.Float('Quantity per Lot', digits='Product Unit',
                            help="0: the usual weight of the product's first form (one coil), else 10.")
    demo_serials = fields.Integer('Serial Numbers per Product', default=5)
    lot_prefix = fields.Char('Lot Prefix', default='LOT', required=True)
    serial_prefix = fields.Char('Serial Prefix', default='SN', required=True)
    line_ids = fields.One2many('metal.lot.generator.line', 'wizard_id', 'What Will Happen')
    result = fields.Html(readonly=True)

    # ------------------------------------------------------------------ numbers

    def _base_name(self, product, tracking):
        prefix = (self.serial_prefix if tracking == 'serial' else self.lot_prefix).strip()
        code = re.sub(r'[^A-Za-z0-9]+', '', product.default_code or '') or str(product.id)
        return '%s-%s-%s' % (prefix, code, fields.Date.context_today(self).strftime('%y%m%d'))

    def _new_names(self, product, count, taken=None):
        """``count`` free numbers like LOT-AL12-261014-0001, never one the product already has."""
        tracking = product.tracking
        base = self._base_name(product, tracking)
        existing = set(self.env['stock.lot'].sudo().search([
            ('product_id', '=', product.id), ('name', '=like', base + '-%')]).mapped('name')) | (taken or set())
        names, number = [], 0
        while len(names) < count:
            number += 1
            name = '%s-%04d' % (base, number)
            if name not in existing:
                names.append(name)
        return names

    def _make_lots(self, product, names):
        return self.env['stock.lot'].sudo().create([
            {'name': name, 'product_id': product.id, 'company_id': self.company_id.id} for name in names])

    # ------------------------------------------------------------------ what to do

    def _products(self):
        domain = [('tracking', '!=', 'none'), ('is_storable', '=', True),
                  ('company_id', 'in', [False, self.company_id.id])]
        if self.product_ids:
            domain.append(('id', 'in', self.product_ids.ids))
        if self.categ_id:
            domain.append(('categ_id', 'child_of', self.categ_id.id))
        return self.env['product.product'].search(domain)

    def _unlabelled_quants(self, products):
        return self.env['stock.quant'].sudo().search([
            ('product_id', 'in', products.ids), ('lot_id', '=', False), ('quantity', '>', 0),
            ('location_id.usage', '=', 'internal'), ('company_id', '=', self.company_id.id)])

    def _plan(self):
        """Preview lines: (product, location, action, quantity, numbers, note)."""
        self.ensure_one()
        products = self._products()
        rows = []
        if self.do_label:
            per_place = defaultdict(float)
            reserved = defaultdict(float)
            for quant in self._unlabelled_quants(products):
                per_place[(quant.product_id, quant.location_id)] += quant.quantity - quant.reserved_quantity
                reserved[(quant.product_id, quant.location_id)] += quant.reserved_quantity
            for (product, location), free in per_place.items():
                note = ''
                if product.lot_valuated:
                    rows.append((product, location, 'skip', free, 0,
                                 self.env._('Valued per lot: correct it with an inventory adjustment')))
                    continue
                if product.uom_id.compare(reserved[(product, location)], 0) > 0:
                    note = self.env._('%s reserved by open transfers keeps no number until it is unreserved',
                                      _fmt(reserved[(product, location)]))
                if product.uom_id.compare(free, 0) <= 0:
                    rows.append((product, location, 'skip', 0.0, 0, note))
                    continue
                if product.tracking == 'serial':
                    units = int(math.floor(free + 1e-9))
                    if units > MAX_SERIALS:
                        note = self.env._('Only %s serial numbers per run', MAX_SERIALS)
                        units = MAX_SERIALS
                    if free - units > 1e-6 and not note:
                        note = self.env._('%s left without a number (a serial number is one whole unit)',
                                          _fmt(free - units))
                    rows.append((product, location, 'label', float(units), units, note))
                else:
                    rows.append((product, location, 'label', free, 1, note))
        if self.do_demo:
            if not self.location_id:
                raise UserError(self.env._('Choose where the demo stock goes.'))
            labelled = {row[0] for row in rows if row[2] == 'label'}
            for product in products:
                if product in labelled or product.with_company(self.company_id).qty_available > 0:
                    continue
                if product.tracking == 'serial':
                    count = max(self.demo_serials, 0)
                    rows.append((product, self.location_id, 'demo', float(count), count, ''))
                else:
                    count = max(self.demo_lots, 0)
                    rows.append((product, self.location_id, 'demo', count * self._demo_qty(product), count, ''))
        return rows

    def _demo_qty(self, product):
        if self.demo_qty > 0:
            return self.demo_qty
        form = product.product_tmpl_id.mt_form_ids[:1]
        return form.weight or 10.0

    def action_preview(self):
        self.ensure_one()
        require_feature(self.env, 'group_lot_generator', self.env._('Lot / Serial Number Generator'))
        if not self.do_label and not self.do_demo:
            raise UserError(self.env._('Tick at least one of the two jobs.'))
        if self.demo_lots < 0 or self.demo_serials < 0 or self.demo_qty < 0:
            raise UserError(self.env._('Numbers cannot be negative.'))
        self.line_ids = [Command.clear()] + [Command.create({
            'product_id': product.id, 'location_id': location.id, 'action': action, 'quantity': qty,
            'number_count': count, 'note': note,
        }) for product, location, action, qty, count, note in self._plan()]
        self.state = 'preview'
        return self._reopen()

    def action_back(self):
        self.write({'state': 'draft', 'line_ids': [Command.clear()]})
        return self._reopen()

    # ------------------------------------------------------------------ do it

    def action_apply(self):
        self.ensure_one()
        require_feature(self.env, 'group_lot_generator', self.env._('Lot / Serial Number Generator'))
        if not self.env.user.has_group('stock.group_stock_manager'):
            raise UserError(self.env._('Only an inventory administrator can generate lots and serial numbers.'))
        done = []
        for line in self.line_ids.filtered(lambda l: l.action in ('label', 'demo') and l.number_count):
            if line.action == 'label':
                names = self._label(line.product_id, line.location_id)
            else:
                names = self._demo(line.product_id, line.location_id)
            line.numbers = '%s … %s' % (names[0], names[-1]) if len(names) > 1 else (names[0] if names else '')
            if names:
                done.append((line, names))
        rows = Markup('').join(Markup('<li><b>%s</b> (%s): %s — %s</li>') % (
            line.product_id.display_name, line.location_id.complete_name,
            self.env._('numbers given to stock') if line.action == 'label' else self.env._('demo stock added'),
            line.numbers) for line, _names in done)
        self.result = Markup('<p><b>%s</b></p><ul>%s</ul>') % (
            self.env._('%s product(s) done.', len(done)) if done else self.env._('Nothing to do.'), rows)
        self.state = 'done'
        return self._reopen()

    def _label(self, product, location):
        """Numbers on the free stock without one, quant by quant. Only the label moves: quantity, place, value stay."""
        Quant = self.env['stock.quant'].sudo()
        quants = Quant.search([('product_id', '=', product.id), ('location_id', '=', location.id),
                               ('lot_id', '=', False), ('quantity', '>', 0), ('company_id', '=', self.company_id.id)])
        uom = product.uom_id
        names_given = []
        if product.tracking == 'lot':
            free_total = sum(q.quantity - q.reserved_quantity for q in quants)
            if uom.compare(free_total, 0) <= 0:
                return []
            lot = self._make_lots(product, self._new_names(product, 1))
            for quant in quants:
                take = quant.quantity - quant.reserved_quantity
                if uom.compare(take, 0) <= 0:
                    continue
                self._relabel(quant, lot, take)
            names_given = lot.mapped('name')
            body = self.env._('Lot %(lot)s given to %(qty)s %(unit)s of stock without a lot in %(location)s by %(user)s.',
                              lot=lot.name, qty=_fmt(free_total), unit=uom.name, location=location.complete_name,
                              user=self.env.user.name)
            lot.message_post(body=body)
        else:
            units = 0
            for quant in quants:
                units += int(math.floor(quant.quantity - quant.reserved_quantity + 1e-9))
            units = min(units, MAX_SERIALS)
            if not units:
                return []
            lots = self._make_lots(product, self._new_names(product, units))
            remaining = list(lots)
            for quant in quants:
                free = int(math.floor(quant.quantity - quant.reserved_quantity + 1e-9))
                while free > 0 and remaining:
                    self._relabel(quant, remaining.pop(0), 1.0)
                    free -= 1
            names_given = lots.mapped('name')
        return names_given

    def _relabel(self, quant, lot, qty):
        Quant = self.env['stock.quant'].sudo()
        product, location = quant.product_id, quant.location_id
        package, owner, in_date = quant.package_id, quant.owner_id, quant.in_date
        Quant._update_available_quantity(product, location, -qty, package_id=package, owner_id=owner)
        Quant._update_available_quantity(product, location, qty, lot_id=lot, package_id=package, owner_id=owner,
                                         in_date=in_date)

    def _demo(self, product, location):
        """Demo stock through Odoo's inventory adjustment: one quant per new lot (or serial), applied."""
        if product.tracking == 'serial':
            count, qty = self.demo_serials, 1.0
        else:
            count, qty = self.demo_lots, self._demo_qty(product)
        if count <= 0:
            return []
        lots = self._make_lots(product, self._new_names(product, count))
        Quant = self.env['stock.quant'].sudo().with_context(inventory_mode=True)
        quants = Quant.create([{'product_id': product.id, 'location_id': location.id, 'lot_id': lot.id,
                                'inventory_quantity': qty} for lot in lots])
        quants.with_context(inventory_name=self.env._('Demo stock (lot generator)'))._apply_inventory()
        # one coil / piece per lot when the product has a form, so the coil and piece counts agree
        form = product.product_tmpl_id.mt_form_ids[:1]
        if form and product.tracking == 'lot':
            lines = self.env['stock.move.line'].sudo().search([
                ('product_id', '=', product.id), ('lot_id', 'in', lots.ids), ('state', '=', 'done'),
                ('location_dest_id', '=', location.id)])
            lines.write({'mt_count_qty': 1.0, 'mt_count_uom_id': form.count_uom_id.id})
            lines.move_id.write({'mt_count_qty': 1.0, 'mt_count_uom_id': form.count_uom_id.id})
        return lots.mapped('name')

    def _reopen(self):
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
                'views': [(False, 'form')], 'target': 'new', 'name': self.env._('Lot / Serial Number Generator')}


class MetalLotGeneratorLine(models.TransientModel):
    _name = 'metal.lot.generator.line'
    _description = 'Lot / Serial Number Generator - Line'

    wizard_id = fields.Many2one('metal.lot.generator', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', 'Product', readonly=True)
    tracking = fields.Selection(related='product_id.tracking')
    location_id = fields.Many2one('stock.location', 'Where', readonly=True)
    action = fields.Selection([('label', 'Give numbers to the stock'), ('demo', 'Add demo stock'),
                               ('skip', 'Left as it is')], 'What Happens', readonly=True)
    quantity = fields.Float(digits='Product Unit', readonly=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    number_count = fields.Integer('New Numbers', readonly=True)
    numbers = fields.Char('Numbers Made', readonly=True)
    note = fields.Char(readonly=True)
