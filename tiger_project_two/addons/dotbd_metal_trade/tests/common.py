from odoo import Command, fields
from odoo.tests import TransactionCase


class MetalTradeCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True, skip_sms=True))
        cls.company = cls.env.company
        cls.kg = cls.env.ref('uom.product_uom_kgm')
        cls.uom_mother = cls.env.ref('dotbd_metal_trade.uom_mother_coil')
        cls.uom_coil = cls.env.ref('dotbd_metal_trade.uom_coil')
        cls.uom_piece = cls.env.ref('dotbd_metal_trade.uom_piece')
        cls.wh = cls.env['stock.warehouse'].search([('company_id', '=', cls.company.id)], limit=1)
        cls.wh2 = cls.env['stock.warehouse'].create({'name': 'Second Store', 'code': 'SEC', 'company_id': cls.company.id})
        cls.stock = cls.wh.lot_stock_id
        cls.stock2 = cls.wh2.lot_stock_id
        cls.supplier_loc = cls.env.ref('stock.stock_location_suppliers')
        cls.category = cls.env['product.category'].create({'name': 'Metal Test', 'property_cost_method': 'average'})
        # one form per product (simple cases)
        cls.mother = cls._product('Alu 1.2 Mother Coil', [(cls.uom_mother, 1000.0)], cost=300.0)
        cls.coil = cls._product('Alu 1.2 Coil', [(cls.uom_coil, 82.5)], price=330.0)
        cls.piece = cls._product('Alu 1.2 Piece', [(cls.uom_piece, 5.0)], price=340.0)
        # several forms on one product: sold as pieces (default) and as coils
        cls.sheet = cls._product('Mirror 1.20 SS Sheet', [(cls.uom_piece, 5.0), (cls.uom_coil, 100.0)], cost=350.0, price=370.0)
        # the real case: one product stocked as mother coil, coil and piece
        cls.alu = cls._product('Aluminium Sheet 1.2 mm', [(cls.uom_mother, 1000.0), (cls.uom_coil, 82.5), (cls.uom_piece, 5.0)],
                               cost=300.0, price=330.0)
        cls.vendor = cls.env['res.partner'].create({'name': 'Test Metals Vendor', 'is_company': True})
        cls.customer = cls.env['res.partner'].create({
            'name': 'Test Steel Customer', 'is_company': True, 'phone': '+000 555 123', 'email': 'buyer@example.com'})

    @classmethod
    def _product(cls, name, forms, cost=0.0, price=0.0, tracking='lot'):
        return cls.env['product.product'].create({
            'name': name, 'type': 'consu', 'is_storable': True, 'tracking': tracking, 'categ_id': cls.category.id,
            'uom_id': cls.kg.id, 'standard_price': cost, 'list_price': price, 'invoice_policy': 'delivery',
            'mt_form_ids': [Command.create({'count_uom_id': uom.id, 'weight': weight, 'sequence': index})
                            for index, (uom, weight) in enumerate(forms)],
        })

    # ------------------------------------------------------------------ stock helpers

    def _add_stock(self, product, qty, location, count=0.0, lot_name='OPENING', lot=None, price=None, uom=None,
                   company=None):
        """Receive stock through a done move so the count ledger sees it."""
        if uom is None:  # pass an empty uom.uom recordset for loose weight
            uom = product.product_tmpl_id.mt_form_ids[:1].count_uom_id
        company = company or self.company
        if product.tracking == 'lot' and not lot:
            lot = self.env['stock.lot'].search([('name', '=', lot_name), ('product_id', '=', product.id),
                                                ('company_id', '=', company.id)], limit=1) or \
                self.env['stock.lot'].create({'name': lot_name, 'product_id': product.id, 'company_id': company.id})
        move = self.env['stock.move'].with_company(company).create({
            'product_id': product.id, 'product_uom': product.uom_id.id, 'product_uom_qty': qty,
            'location_id': self.supplier_loc.id, 'location_dest_id': location.id,
            'mt_count_qty': count, 'mt_count_uom_id': uom.id,
            'price_unit': product.standard_price if price is None else price, 'picked': True,
            'move_line_ids': [Command.create({
                'product_id': product.id, 'product_uom_id': product.uom_id.id, 'quantity': qty,
                'location_id': self.supplier_loc.id, 'location_dest_id': location.id,
                'lot_id': lot.id if lot else False, 'mt_count_qty': count, 'mt_count_uom_id': uom.id,
            })],
        })
        move._action_done()
        return lot

    def _validate(self, picking, quantities=None, backorder=True):
        """quantities: {product: done qty}. Missing products are fully done."""
        picking.action_assign()
        for move in picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
            qty = (quantities or {}).get(move.product_id, move.product_uom_qty)
            if move.product_id.tracking == 'lot' and picking.picking_type_code != 'incoming':
                if move.product_uom.compare(move.quantity, qty) != 0:
                    move.quantity = qty
            else:
                move.quantity = qty
        picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')).picked = True
        result = picking.button_validate()
        if isinstance(result, dict) and result.get('res_model') == 'metal.lot.choice':
            # "which coil goes out?" - the user presses Skip and Odoo reserves as usual
            result = self.env['metal.lot.choice'].with_context(result['context']).create({}).action_skip()
        if isinstance(result, dict) and result.get('res_model') == 'stock.backorder.confirmation':
            wizard = self.env['stock.backorder.confirmation'].with_context(result['context']).create({})
            if backorder:
                wizard.process()
            else:
                wizard.process_cancel_backorder()
        return picking

    def _sale(self, lines, partner=None, warehouse=None, confirm=True):
        """lines: (product, weight, count, price) or (product, weight, count, price, form)"""
        order_lines = []
        for line in lines:
            product, qty, count, price = line[:4]
            vals = {'product_id': product.id, 'product_uom_qty': qty, 'mt_count_qty': count, 'price_unit': price,
                    'tax_ids': [Command.clear()]}
            if len(line) > 4:
                vals['mt_count_uom_id'] = line[4].id
            order_lines.append(Command.create(vals))
        order = self.env['sale.order'].create({
            'partner_id': (partner or self.customer).id,
            'warehouse_id': (warehouse or self.wh).id,
            'order_line': order_lines,
        })
        if confirm:
            order.action_confirm()
        return order

    def _return(self, picking, quantities):
        wizard = self.env['stock.return.picking'].with_context(
            active_id=picking.id, active_ids=picking.ids, active_model='stock.picking').create({})
        for line in wizard.product_return_moves:
            line.quantity = quantities.get(line.product_id, 0.0)
        action = wizard.action_create_returns()
        return_picking = self.env['stock.picking'].browse(action['res_id'])
        for move in return_picking.move_ids:
            move.quantity = move.product_uom_qty
        return_picking.move_ids.picked = True
        return_picking.button_validate()
        return return_picking

    def _invoice(self, order):
        invoice = order._create_invoices()
        invoice.action_post()
        return invoice

    def _other_invoice(self, amount, partner=None):
        journal = self.env['account.journal'].search([('type', '=', 'sale'), ('company_id', '=', self.company.id)], limit=1)
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': (partner or self.customer).id, 'journal_id': journal.id,
            'invoice_date': fields.Date.today(),
            'invoice_line_ids': [Command.create({'name': 'Earlier sale', 'quantity': 1, 'price_unit': amount,
                                                 'tax_ids': [Command.clear()]})],
        })
        invoice.action_post()
        return invoice

    def _form_report(self, product, warehouse=None):
        """{form (empty = loose): row values} of the Coil & Piece Stock report."""
        # the view numbers its rows on the fly: drop cached rows of an earlier search before reading
        self.env['metal.stock.form.report'].invalidate_model()
        domain = [('product_id', '=', product.id)]
        if warehouse:
            domain.append(('warehouse_id', '=', warehouse.id))
        rows = {}
        for row in self.env['metal.stock.form.report'].search(domain):
            rows.setdefault(row.count_uom_id, []).append(row)
        return {uom: {f: sum(r[f] for r in recs) for f in (
            'on_hand_count', 'on_hand_weight', 'reserved_count', 'free_count', 'incoming_count', 'outgoing_count',
            'forecast_count')} for uom, recs in rows.items()}
