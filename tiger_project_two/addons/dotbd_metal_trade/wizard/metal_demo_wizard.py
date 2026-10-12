from datetime import timedelta

from odoo import Command, fields, models
from odoo.exceptions import UserError

DEMO_LC = 'LC-DEMO-001'


class MetalDemoWizard(models.TransientModel):
    """Fills a test database with a complete example so every screen, filter and kiosk column shows data.

    See HOW_TO_USE.md, Appendix D, for what is created and where to look.
    """
    _name = 'metal.demo.wizard'
    _description = 'Load Metal Trade Demo Data'

    summary = fields.Text(readonly=True)

    def action_load(self):
        self.ensure_one()
        company = self.env.company
        if self.env['metal.lc'].search_count([('name', '=', DEMO_LC), ('company_id', '=', company.id)]):
            raise UserError(self.env._("Demo data is already loaded in this company (LC %s exists).", DEMO_LC))
        wizard = self.with_context(skip_sms=True, tracking_disable=True)
        data = wizard._demo_master(company)
        wizard._demo_purchases(data)
        wizard._demo_stock(data)
        wizard._demo_cutting(data)
        wizard._demo_opening_balances(data)
        wizard._demo_sales(data)
        self.summary = '\n'.join(data['log'])
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Letters of Credit'),
            'res_model': 'metal.lc',
            'view_mode': 'list,form',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('name', 'like', 'LC-DEMO-')],
        }

    # ------------------------------------------------------------------ helpers

    def _now(self, days=0):
        return fields.Datetime.now() + timedelta(days=days)

    def _validate(self, picking, quantities=None, counts=None, backorder=True):
        """What a store user does: set the done quantity (and count), click Validate, answer the backorder question."""
        picking.action_assign()
        moves = picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
        for move in moves:
            qty = (quantities or {}).get(move.product_id)
            if qty is not None:
                move.quantity = qty
            elif picking.picking_type_code == 'incoming' or not move.quantity:
                move.quantity = move.product_uom_qty
            if counts and move.product_id in counts:
                move.move_line_ids[:1].mt_count_qty = counts[move.product_id]
        moves.picked = True
        result = picking.button_validate()
        if isinstance(result, dict) and result.get('res_model') == 'metal.lot.choice':
            # the demo store keeper does not pick a coil by hand: skip and let Odoo reserve
            # merged, not replaced: a replaced context drops skip_sms and Enterprise then asks the SMS question
            result = self.env['metal.lot.choice'].with_context(**result['context']).create({}).action_skip()
        if isinstance(result, dict) and result.get('res_model') == 'confirm.stock.sms':
            # answered without touching the company's SMS setting; skip_sms keeps the text from being sent
            result = self.env['confirm.stock.sms'].with_context(**result['context'], skip_sms=True).create(
                {'pick_ids': [Command.set(picking.ids)]}).send_sms()
        if isinstance(result, dict) and result.get('res_model') == 'stock.backorder.confirmation':
            confirmation = self.env['stock.backorder.confirmation'].with_context(result['context']).create({})
            if backorder:
                confirmation.process()
            else:
                confirmation.process_cancel_backorder()
        return picking

    def _transfer(self, product, qty, count, form, source, destination, validate=True):
        picking = self.env['stock.picking'].create({
            'picking_type_id': source.int_type_id.id,
            'location_id': source.lot_stock_id.id,
            'location_dest_id': destination.lot_stock_id.id,
            'origin': self.env._('Demo stock for %s', destination.name),
            'move_ids': [Command.create({
                'product_id': product.id, 'product_uom': product.uom_id.id, 'product_uom_qty': qty, 'mt_count_qty': count,
                'mt_count_uom_id': form.id,
                'location_id': source.lot_stock_id.id, 'location_dest_id': destination.lot_stock_id.id,
            })],
        })
        picking.action_confirm()
        if validate:
            self._validate(picking)
        return picking

    def _sale(self, customer, warehouse, lines, days_ago=0, confirm=True):
        """lines: (product, form, count, weight, price)"""
        order = self.env['sale.order'].create({
            'partner_id': customer.id,
            'warehouse_id': warehouse.id,
            'order_line': [Command.create({
                'product_id': product.id, 'mt_count_uom_id': form.id, 'mt_count_qty': count,
                'product_uom_qty': weight, 'price_unit': price, 'tax_ids': [Command.clear()],
            }) for product, form, count, weight, price in lines],
        })
        if confirm:
            order.action_confirm()
        order.date_order = self._now(-days_ago)
        return order

    def _delivery(self, order):
        return order.picking_ids.filtered(lambda p: p.picking_type_code == 'outgoing' and p.state not in ('done', 'cancel'))

    def _return(self, picking, quantities, validate=True):
        wizard = self.env['stock.return.picking'].with_context(
            active_id=picking.id, active_ids=picking.ids, active_model='stock.picking').create({})
        for line in wizard.product_return_moves:
            line.quantity = quantities.get(line.product_id, 0.0)
        returned = self.env['stock.picking'].browse(wizard.action_create_returns()['res_id'])
        if validate:
            self._validate(returned)
        return returned

    def _invoice(self, order, days_ago=0):
        if not self.env['account.journal'].search_count([('type', '=', 'sale'), ('company_id', '=', order.company_id.id)]):
            return self.env['account.move']
        invoice = order._create_invoices()
        invoice.invoice_date = fields.Date.context_today(self) - timedelta(days=days_ago)
        invoice.action_post()
        return invoice

    def _pay(self, invoice, amount=None):
        if not invoice:
            return
        values = {} if amount is None else {'amount': amount}
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids).create(values)._create_payments()

    # ------------------------------------------------------------------ master data

    def _demo_master(self, company):
        kg = self.env.ref('uom.product_uom_kgm')
        coil = self.env.ref('dotbd_metal_trade.uom_coil')
        piece = self.env.ref('dotbd_metal_trade.uom_piece')
        Warehouse = self.env['stock.warehouse']
        main = Warehouse.search([('company_id', '=', company.id)], limit=1)

        def warehouse(name, code):
            return Warehouse.search([('company_id', '=', company.id), ('code', '=', code)], limit=1) or \
                Warehouse.create({'name': name, 'code': code, 'company_id': company.id})

        mh = warehouse('MH Store', 'MH')
        field = warehouse('Field Godown', 'FLD')
        category = self.env['product.category'].create({'name': 'Metal Sheets (Demo)', 'property_cost_method': 'average'})

        mother_coil = self.env.ref('dotbd_metal_trade.uom_mother_coil')

        def product(name, forms, price):
            return self.env['product.product'].create({
                'name': name, 'type': 'consu', 'is_storable': True, 'tracking': 'lot', 'categ_id': category.id,
                'uom_id': kg.id, 'list_price': price, 'invoice_policy': 'delivery',
                'mt_form_ids': [Command.create({'count_uom_id': uom.id, 'weight': weight, 'sequence': index})
                                for index, (uom, weight) in enumerate(forms)],
            })

        products = {
            'alu': product('Aluminium Sheet 1.2 mm', [(mother_coil, 1000.0), (coil, 82.5), (piece, 5.0)], 330.0),
            'mirror': product('Mirror 1.20-4F-304-SS Sheet', [(piece, 5.0), (coil, 100.0)], 370.0),
            'matt': product('Matt 1.00-4F-304-SS Sheet', [(piece, 4.0)], 365.0),
            'hairline': product('Hair Line 1.20-4F-304-SS Sheet', [(piece, 5.0), (coil, 90.0)], 380.0),
            'ss': product('SS 304 Coil 0.8 mm', [(mother_coil, 800.0), (coil, 100.0), (piece, 8.0)], 360.0),
        }
        forms = {'mother': mother_coil, 'coil': coil, 'piece': piece}
        Partner = self.env['res.partner']
        vendors = {
            'shanghai': Partner.create({'name': 'Shanghai Metals Co. (Demo)', 'is_company': True}),
            'jindal': Partner.create({'name': 'Jindal Stainless Ltd. (Demo)', 'is_company': True}),
            'posco': Partner.create({'name': 'Posco Trading (Demo)', 'is_company': True}),
        }
        customers = {key: Partner.create({'name': name, 'is_company': True, 'phone': phone, 'email': email})
                     for key, name, phone, email in [
                         ('rahman', 'Rahman Steel House (Demo)', '+000 1700 000 001', 'rahman@example.com'),
                         ('karim', 'Karim Metal Works (Demo)', '+000 1700 000 002', 'karim@example.com'),
                         ('nova', 'Nova Kitchen Equipment (Demo)', '+000 1700 000 003', 'nova@example.com'),
                         ('asia', 'Asia Fabricators (Demo)', '+000 1700 000 004', 'asia@example.com'),
                         ('city', 'City Railing & Gates (Demo)', '+000 1700 000 005', 'city@example.com'),
                         ('prime', 'Prime Elevators Ltd. (Demo)', '+000 1700 000 006', 'prime@example.com'),
                     ]}
        banks = {
            'commercial': self.env['res.bank'].create({'name': 'Example Commercial Bank (Demo)'}),
            'trade': self.env['res.bank'].create({'name': 'Example Trade Bank (Demo)'}),
        }
        return {'company': company, 'wh': main, 'mh': mh, 'fld': field, 'p': products, 'f': forms, 'vendors': vendors,
                'customers': customers, 'banks': banks,
                'log': [self.env._('Warehouses: %(a)s, %(b)s, %(c)s', a=main.name, b=mh.name, c=field.name),
                        self.env._('%s products with coil / piece forms', len(products))]}

    # ------------------------------------------------------------------ LCs and purchases

    def _demo_purchases(self, d):
        p, f, v, today = d['p'], d['f'], d['vendors'], fields.Date.context_today(self)
        LC = self.env['metal.lc']

        def lc(name, vendor, bank, amount, opened_days_ago, state_actions):
            record = LC.create({
                'name': name, 'partner_id': vendor.id, 'bank_id': bank.id, 'amount': amount, 'margin_percent': 10.0,
                'bank_reference': 'REF-%s' % name[-3:], 'open_date': today - timedelta(days=opened_days_ago),
                'shipment_date': today - timedelta(days=opened_days_ago - 20),
                'expiry_date': today + timedelta(days=90 - opened_days_ago),
            })
            for action in state_actions:
                getattr(record, action)()
            return record

        def purchase(record, vendor, lines, receive):
            order = self.env['purchase.order'].create({
                'partner_id': vendor.id, 'mt_lc_id': record.id, 'picking_type_id': d['wh'].in_type_id.id,
                'order_line': [Command.create({
                    'product_id': product.id, 'mt_count_uom_id': form.id, 'mt_count_qty': count, 'product_qty': weight,
                    'price_unit': price, 'tax_ids': [Command.clear()],
                }) for product, form, count, weight, price in lines],
            })
            order.button_confirm()
            for picking in order.picking_ids:
                if receive:
                    self._validate(picking)
                else:
                    picking.scheduled_date = self._now()
            return order

        lc1 = lc(DEMO_LC, v['shanghai'], d['banks']['commercial'], 1040000.0, 75, ['action_open'])
        purchase(lc1, v['shanghai'], [(p['alu'], f['mother'], 3, 3000.0, 300.0), (p['mirror'], f['piece'], 80, 400.0, 350.0)], True)
        lc1.action_received()

        lc2 = lc('LC-DEMO-002', v['jindal'], d['banks']['trade'], 756000.0, 50, ['action_open', 'action_shipped'])
        purchase(lc2, v['jindal'], [(p['matt'], f['piece'], 100, 400.0, 340.0), (p['hairline'], f['piece'], 60, 300.0, 360.0),
                                    (p['ss'], f['mother'], 2, 1600.0, 320.0)], True)
        lc2.action_received()

        lc3 = lc('LC-DEMO-003', v['posco'], d['banks']['commercial'], 952500.0, 30, ['action_open', 'action_shipped'])
        purchase(lc3, v['posco'], [(p['ss'], f['mother'], 3, 2400.0, 325.0), (p['mirror'], f['piece'], 100, 500.0, 345.0)], False)

        lc('LC-DEMO-004', v['posco'], d['banks']['trade'], 400000.0, 2, [])
        d['lcs'] = lc1 | lc2 | lc3
        d['log'].append(self.env._('4 Letters of Credit: 2 received, 1 shipped (receipt due today), 1 draft'))

    # ------------------------------------------------------------------ stock between warehouses

    def _demo_stock(self, d):
        p, f = d['p'], d['f']
        self._transfer(p['mirror'], 50.0, 10, f['piece'], d['wh'], d['mh'])
        self._transfer(p['matt'], 80.0, 20, f['piece'], d['wh'], d['mh'])
        self._transfer(p['hairline'], 100.0, 20, f['piece'], d['wh'], d['fld'])
        d['log'].append(self.env._('Stock moved to MH Store and Field Godown'))

    # ------------------------------------------------------------------ cutting

    def _demo_cutting(self, d):
        p, f, Process = d['p'], d['f'], self.env['metal.process.order']

        def lot(product, name):
            return self.env['stock.lot'].search([('product_id', '=', product.id), ('name', '=', name)], limit=1)

        # a mother coil of aluminium becomes coils and pieces of the same product; the rest stays as mother coil
        alu = Process.create({
            'warehouse_id': d['wh'].id, 'product_id': p['alu'].id, 'count_uom_id': f['mother'].id,
            'lot_id': lot(p['alu'], DEMO_LC).id, 'wastage_qty': 10.0,
            'output_ids': [
                Command.create({'product_id': p['alu'].id, 'count_uom_id': f['coil'].id, 'count_qty': 8, 'weight_qty': 660.0}),
                Command.create({'product_id': p['alu'].id, 'count_uom_id': f['piece'].id, 'count_qty': 50, 'weight_qty': 250.0}),
            ],
        })
        alu.action_process()
        ss = Process.create({
            'warehouse_id': d['wh'].id, 'product_id': p['ss'].id, 'count_uom_id': f['mother'].id,
            'lot_id': lot(p['ss'], 'LC-DEMO-002').id, 'wastage_qty': 5.0,
            'output_ids': [
                Command.create({'product_id': p['ss'].id, 'count_uom_id': f['coil'].id, 'count_qty': 6, 'weight_qty': 600.0}),
                Command.create({'product_id': p['ss'].id, 'count_uom_id': f['piece'].id, 'count_qty': 20, 'weight_qty': 160.0}),
            ],
        })
        ss.action_process()
        Process.create({
            'warehouse_id': d['wh'].id, 'product_id': p['alu'].id, 'count_uom_id': f['mother'].id,
            'lot_id': lot(p['alu'], DEMO_LC).id, 'wastage_qty': 10.0, 'input_count': 1,
            'output_ids': [Command.create({'product_id': p['alu'].id, 'count_uom_id': f['coil'].id, 'count_qty': 12, 'weight_qty': 990.0})],
            'note': self.env._('<p>Planned for tomorrow morning.</p>'),
        })
        self._transfer(p['alu'], 165.0, 2, f['coil'], d['wh'], d['fld'])
        d['log'].append(self.env._('3 processing orders: 2 done, 1 to do'))

    # ------------------------------------------------------------------ customer balances

    def _demo_opening_balances(self, d):
        journal = self.env['account.journal'].search([('type', '=', 'sale'), ('company_id', '=', d['company'].id)], limit=1)
        d['accounting'] = bool(journal)
        if not journal:
            d['log'].append(self.env._('No sales journal: invoices, dues and payments were skipped'))
            return
        today = fields.Date.context_today(self)
        c = d['customers']
        for key, amount, days_ago, move_type, label in [
            ('rahman', 25000.0, 40, 'out_invoice', self.env._('Earlier sale (demo)')),
            ('karim', 48500.0, 5, 'out_invoice', self.env._('Earlier sale (demo)')),
            ('asia', 12000.0, 70, 'out_invoice', self.env._('Earlier sale (demo)')),
            ('prime', 15000.0, 3, 'out_refund', self.env._('Advance received (demo)')),
        ]:
            move = self.env['account.move'].create({
                'move_type': move_type, 'partner_id': c[key].id, 'journal_id': journal.id,
                'invoice_date': today - timedelta(days=days_ago),
                'invoice_line_ids': [Command.create({'name': label, 'quantity': 1, 'price_unit': amount,
                                                     'tax_ids': [Command.clear()]})],
            })
            move.action_post()
        d['log'].append(self.env._('Customer dues: 3 older invoices and 1 unused advance'))

    # ------------------------------------------------------------------ sales in every state

    def _demo_sales(self, d):
        p, f, c, wh, mh = d['p'], d['f'], d['customers'], d['wh'], d['mh']

        # 1. delivered, invoiced, fully paid; coils and pieces of the same product on one order
        s1 = self._sale(c['rahman'], wh, [(p['alu'], f['coil'], 2, 166.4, 330.0), (p['alu'], f['piece'], 10, 50.0, 340.0),
                                          (p['mirror'], f['piece'], 10, 50.0, 370.0)], days_ago=20)
        self._validate(self._delivery(s1))
        self._pay(self._invoice(s1, days_ago=18))
        # an open return of 1 mirror piece still to receive in the store
        self._return(s1.picking_ids.filtered(lambda x: x.state == 'done')[:1], {p['mirror']: 5.0}, validate=False)

        # 2. delivered, invoiced, partly paid
        s2 = self._sale(c['karim'], wh, [(p['matt'], f['piece'], 30, 120.0, 365.0), (p['ss'], f['coil'], 2, 200.0, 360.0)], days_ago=12)
        self._validate(self._delivery(s2))
        self._pay(self._invoice(s2, days_ago=10), amount=30000.0)

        # 3. delivered short without backorder -> "Match Order to Delivered"
        s3 = self._sale(c['nova'], wh, [(p['hairline'], f['piece'], 20, 100.0, 380.0)], days_ago=6)
        self._validate(self._delivery(s3), quantities={p['hairline']: 80.0}, counts={p['hairline']: 16}, backorder=False)

        # 4. partly delivered, backorder is late
        s4 = self._sale(c['asia'], wh, [(p['ss'], f['coil'], 4, 400.0, 360.0)], days_ago=8)
        self._validate(self._delivery(s4), quantities={p['ss']: 200.0}, counts={p['ss']: 2}, backorder=True)
        self._delivery(s4).scheduled_date = self._now(-3)

        # 5. sold from MH Store today, stock is in other warehouses -> shortage banner
        s5 = self._sale(c['city'], mh, [(p['mirror'], f['piece'], 20, 100.0, 370.0), (p['alu'], f['coil'], 3, 247.5, 330.0)], days_ago=1)
        self._delivery(s5).scheduled_date = self._now()

        # 6. upcoming delivery (customer has an unused advance)
        s6 = self._sale(c['prime'], wh, [(p['matt'], f['piece'], 25, 100.0, 365.0)])
        self._delivery(s6).scheduled_date = self._now(3)

        # 7. delivered and invoiced, customer returned 5 pieces -> waiting for a decision
        s7 = self._sale(c['rahman'], wh, [(p['alu'], f['piece'], 30, 150.0, 340.0)], days_ago=10)
        delivered = self._validate(self._delivery(s7))
        self._invoice(s7, days_ago=9)
        self._return(delivered, {p['alu']: 25.0})

        # 8. quotation not confirmed yet (customer with previous due): mirror as pieces and as a coil
        self._sale(c['karim'], wh, [(p['mirror'], f['piece'], 12, 60.0, 370.0), (p['mirror'], f['coil'], 1, 100.0, 365.0)],
                   confirm=False)

        # 9. sold from MH Store, stock requested from the main warehouse (transfer on its way)
        s9 = self._sale(c['asia'], mh, [(p['hairline'], f['piece'], 30, 150.0, 380.0)], days_ago=2)
        delivery9 = self._delivery(s9)
        delivery9.action_assign()
        self.env['metal.source.wizard'].with_context(default_picking_id=delivery9.id).create({'mode': 'transfer'}).action_confirm()
        delivery9.scheduled_date = self._now()

        # 10. one coil returned and exchanged, replacement to deliver today
        s10 = self._sale(c['nova'], wh, [(p['alu'], f['coil'], 1, 82.5, 330.0)], days_ago=4)
        delivered = self._validate(self._delivery(s10))
        self._return(delivered, {p['alu']: 82.5})
        self.env['metal.return.adjust.wizard'].with_context(default_sale_order_id=s10.id).create({
            'decision': 'exchange', 'note': self.env._('Damaged edge (demo)')}).action_confirm()
        self._delivery(s10).scheduled_date = self._now()

        d['log'].append(self.env._('10 sales orders in every state, 3 returns (1 waiting for a decision, 1 exchanged, 1 to receive)'))
