import re
from collections import defaultdict

from markupsafe import Markup, escape

from odoo import Command, api, fields, models
from odoo.tools import SQL
from odoo.exceptions import UserError

from .metal_access import require_feature
from .metal_customer_price import can_see_cost
from .metal_short_code import code_key
from .product import _fmt, counts_text


class MetalQuickQuote(models.AbstractModel):
    """Data for the quick quotation screen: one keyboard flow from customer to item, location, kg and rate."""
    _name = 'metal.quick.quote'
    _description = 'Quick Quotation'

    def _check(self):
        require_feature(self.env, 'group_quick_quote', self.env._('Quick Quotation'))

    @api.model
    def bootstrap(self):
        self._check()
        company = self.env.company
        return {
            'company': company.display_name,
            'currency': {'symbol': company.currency_id.symbol, 'position': company.currency_id.position,
                         'digits': company.currency_id.decimal_places},
            'today': str(fields.Date.context_today(self)),
            'can_confirm': self.env.user.has_group('sales_team.group_sale_salesman'),
            'can_sms': 'sms.composer' in self.env,
        }

    @api.model
    def search_customers(self, term=''):
        self._check()
        term = str(term or '').strip()[:100]
        domain = [('company_id', 'in', [False, self.env.company.id]), ('parent_id', '=', False)]
        if term:
            domain += ['|', '|', '|', ('name', 'ilike', term), ('phone', 'ilike', term),
                       ('ref', 'ilike', term), ('email', 'ilike', term)]
        partners = self.env['res.partner'].search(domain, limit=15, order='customer_rank desc, name')
        show_due = self.env.user.has_group('dotbd_metal_trade.group_customer_due')
        result = []
        currency = self.env.company.currency_id
        for partner in partners:
            amounts = partner.sudo()._mt_receivable_amounts(self.env.company, []) if show_due else {}
            due, advance = amounts.get('due', 0.0), amounts.get('advance', 0.0)
            result.append({'id': partner.id, 'name': partner.display_name, 'phone': partner.phone or '',
                           'due': due, 'due_text': currency.format(due) if due else '',
                           'advance_text': currency.format(advance) if advance else ''})
        return result

    @api.model
    def create_customer(self, name, phone='', street=''):
        """A walk-in customer who is not in the list yet: name and mobile are enough to quote.

        Made behind the Quick Quotation right, so a salesperson without Contact Creation can still add one;
        a mobile that already belongs to someone is refused, so the same customer is not made twice."""
        self._check()
        name, phone, street = (str(value or '').strip() for value in (name, phone, street))
        if not name:
            raise UserError(self.env._("Type the customer's name."))
        Partner = self.env['res.partner'].sudo()
        digits = re.sub(r'\D', '', phone)
        if phone and len(digits) < 6:
            raise UserError(self.env._("The mobile number looks too short."))
        if digits:
            # stored numbers carry spaces, dashes and country codes: compare the last ten digits only
            Partner.flush_model(['phone', 'parent_id', 'company_id', 'active'])
            self.env.cr.execute(SQL(
                """SELECT id FROM res_partner
                    WHERE active AND parent_id IS NULL AND (company_id IS NULL OR company_id = %s)
                      AND right(regexp_replace(phone, '\\D', '', 'g'), 10) = %s
                    ORDER BY id LIMIT 1""", self.env.company.id, digits[-10:]))
            same = Partner.browse([row[0] for row in self.env.cr.fetchall()])
            if same:
                raise UserError(self.env._("This mobile already belongs to %(name)s. Search for that customer instead.",
                                           name=same.display_name))
        partner = Partner.create({'name': name, 'phone': phone or False, 'street': street or False,
                                  'customer_rank': 1, 'company_id': False})
        partner.message_post(body=self.env._('Added on the Quick Quotation screen by %s.', self.env.user.name))
        return {'id': partner.id, 'name': partner.display_name, 'phone': partner.phone or '',
                'due': 0.0, 'due_text': ''}

    def _free_by_product(self, products):
        """{product id: free kg} over the company's internal locations, in one query."""
        free = defaultdict(float)
        for product, quantity, reserved in self.env['stock.quant'].sudo()._read_group([
                ('company_id', '=', self.env.company.id), ('product_id', 'in', products.ids),
                ('location_id.usage', '=', 'internal')], ['product_id'], ['quantity:sum', 'reserved_quantity:sum']):
            free[product.id] += quantity - reserved
        return free

    @api.model
    def search_items(self, term='', in_stock_only=False, limit=40):
        """The stock item list: every saleable product sold by weight with its free kg, like the item list of
        an accounting package's sales voucher. A product with several variants (grade, surface, size...) is one
        row; choosing it opens the variant picker (``item_variants``). A word may also be an attribute value,
        so "Mirror 201 3F" narrows to those variants."""
        self._check()
        domain = [('is_storable', '=', True), ('sale_ok', '=', True),
                  ('company_id', 'in', [False, self.env.company.id])]
        # a short code, with or without dashes: BM06, bm06-201, bm062014f; else the words of the name
        key = code_key(str(term or ''))
        by_code = [('mt_code_key', '=like', key + '%')] if key else []
        if by_code and self.env['product.product'].search_count(domain + by_code, limit=1):
            domain = domain + by_code
        else:
            for word in str(term or '').split()[:6]:
                domain += ['|', '|', '|', ('name', 'ilike', word), ('default_code', 'ilike', word),
                           ('mt_purchase_code', 'ilike', word),
                           ('product_template_attribute_value_ids.name', '=ilike', word)]
        limit = min(int(limit or 40), 100)
        if in_stock_only:
            in_stock = self.env['stock.quant'].sudo()._read_group([
                ('company_id', '=', self.env.company.id), ('location_id.usage', '=', 'internal'),
                ('quantity', '>', 0)], ['product_id'])
            domain.append(('id', 'in', [product.id for (product,) in in_stock]))
        products = self.env['product.product'].search(domain, limit=2000, order='default_code, name, id')
        by_template = defaultdict(lambda: self.env['product.product'])
        for product in products:
            by_template[product.product_tmpl_id] |= product
        free = self._free_by_product(products)
        rows = []
        for template, variants in by_template.items():
            if len(rows) > limit:
                break
            if len(variants) == 1:
                p = variants
                rows.append({
                    'id': p.id, 'key': 'p%d' % p.id, 'code': p.default_code or '',
                    'name': p.with_context(display_default_code=False).display_name,
                    'uom': p.uom_id.name, 'free': free.get(p.id, 0.0), 'free_text': _fmt(free.get(p.id, 0.0)),
                    'price': p.lst_price, 'variant_count': 1,
                })
                continue
            total = sum(free.get(p.id, 0.0) for p in variants)
            best = max(variants, key=lambda p: free.get(p.id, 0.0))
            rows.append({
                'id': best.id, 'key': 't%d' % template.id, 'template_id': template.id,
                'code': template.mt_short_code or template.default_code or '',
                'name': template.name, 'uom': template.uom_id.name, 'free': total, 'free_text': _fmt(total),
                'price': best.lst_price, 'variant_count': len(variants), 'variant_ids': variants.ids,
            })
        return {'has_more': len(rows) > limit, 'items': rows[:limit]}

    @api.model
    def item_variants(self, template_id):
        """The variant picker of a product: its attributes with their values, and every saleable variant with
        the values it is made of, its free kg and price (the "Configure your product" dialog, on the keyboard)."""
        self._check()
        template = self.env['product.template'].browse(int(template_id or 0)).exists()
        if not template:
            raise UserError(self.env._('This product no longer exists.'))
        variants = self.env['product.product'].search([
            ('product_tmpl_id', '=', template.id), ('sale_ok', '=', True), ('is_storable', '=', True),
            ('company_id', 'in', [False, self.env.company.id])], order='id')
        free = self._free_by_product(variants)
        lines = template.valid_product_template_attribute_line_ids._without_no_variant_attributes()
        attributes, fixed = [], []
        for line in lines:
            values = line.product_template_value_ids._only_active()
            if len(values) > 1:
                attributes.append({'id': line.id, 'name': line.attribute_id.name,
                                   'values': [{'id': ptav.id, 'name': ptav.name} for ptav in values]})
            elif values:
                fixed.append({'name': line.attribute_id.name, 'value': values.name})
        return {
            'template': {'id': template.id, 'name': template.name},
            'attributes': attributes,
            'fixed': fixed,
            'variants': [{
                'id': p.id, 'code': p.default_code or '', 'variant_count': 1,
                'name': p.with_context(display_default_code=False).display_name,
                'uom': p.uom_id.name, 'free': free.get(p.id, 0.0), 'free_text': _fmt(free.get(p.id, 0.0)),
                'price': p.lst_price, 'values': p.product_template_attribute_value_ids.ids,
            } for p in variants],
        }

    def _price_info(self, product, partner, rate=None, lot_qty=None):
        """The price a seller should know before quoting: the customer's last price for the product, the product
        price now, the cost (figure only for those allowed) and whether ``rate`` is below it."""
        company = self.env.company
        currency = company.currency_id
        Price = self.env['metal.customer.price']
        last = Price._mt_last(partner, product, company) if partner else {}
        cost, source = product.sudo()._mt_unit_cost(company, lot_qty)
        see_cost = can_see_cost(self.env)
        info = {
            'last_price': last.get('price') or 0.0, 'last_text': Price._mt_last_text(last),
            'list_price': product.lst_price, 'list_text': currency.format(product.lst_price),
            'price_went_up': bool(last) and currency.compare_amounts(product.lst_price, last['price']) > 0,
            'use_last': bool(last) and company.mt_use_customer_price,
            'cost_text': currency.format(cost) if see_cost and cost else '', 'cost_source': source if see_cost else '',
            'below_cost': False,
        }
        if rate not in (None, '', False) and cost:
            info['below_cost'] = currency.compare_amounts(float(rate), cost) < 0
        return info

    @api.model
    def price_check(self, product_id, partner_id=False, rate=None, lots=None):
        """Is the typed rate below cost? With the coils chosen, their own cost counts."""
        self._check()
        product = self.env['product.product'].browse(int(product_id or 0)).exists()
        if not product:
            raise UserError(self.env._('This product no longer exists.'))
        partner = self.env['res.partner'].browse(int(partner_id or 0)).exists()
        lot_qty = {}
        for chosen in lots or []:
            lot = self.env['stock.lot'].browse(int(chosen.get('lot_id') or 0)).exists()
            if lot and lot.product_id == product and float(chosen.get('qty') or 0.0) > 0:
                lot_qty[lot] = lot_qty.get(lot, 0.0) + float(chosen['qty'])
        return self._price_info(product, partner, rate, lot_qty)

    @api.model
    def item_locations(self, product_id, partner_id=False):
        """Where the item is: free kg and coils / pieces per internal location, and the customer's price."""
        self._check()
        product = self.env['product.product'].browse(int(product_id)).exists()
        if not product:
            raise UserError(self.env._('This product no longer exists.'))
        rows = product._mt_stock_by_location(self.env.company)
        forms = product.product_tmpl_id.mt_form_ids
        form_uoms = forms.count_uom_id
        for row in rows:  # a form found in stock (a leftover coil...) can be sold too
            form_uoms |= self.env['uom.uom'].union(*row['counts'].keys())
        locations = []
        for row in rows:
            location = row['location']
            counts = row['free_counts'] or row['counts']
            main_uom = max(counts.items(), key=lambda kv: kv[1])[0] if counts else self.env['uom.uom']
            locations.append({
                'id': location.id, 'name': location.complete_name,
                'warehouse': location.warehouse_id.name or '',
                'free': row['free'], 'free_text': _fmt(row['free']),
                'counts': counts_text(counts), 'count_uom_id': main_uom.id or False,
                'count_uom': main_uom.name or '',
                'count_by_uom': {str(uom.id): qty for uom, qty in counts.items() if uom},
            })
        return {
            'product': {'id': product.id, 'code': product.default_code or '',
                        'name': product.with_context(display_default_code=False).display_name,
                        'uom': product.uom_id.name, 'price': product.lst_price},
            'locations': locations,
            'lots': self._lots_of(product),
            'pricing': self._price_info(product, self.env['res.partner'].browse(int(partner_id or 0)).exists()),
            'forms': [{'id': uom.id, 'name': uom.name,
                       'weight': forms.filtered(lambda f: f.count_uom_id == uom)[:1].weight or 0.0}
                      for uom in form_uoms],
        }

    @api.model
    def document_action(self, order_id, kind):
        """After saving: print the quotation, or open Odoo's own e-mail or SMS window for it."""
        self._check()
        order = self.env['sale.order'].browse(int(order_id or 0)).exists()
        if not order:
            raise UserError(self.env._('This quotation no longer exists.'))
        order.check_access('read')
        if kind == 'print':
            return self.env.ref('sale.action_report_saleorder').report_action(order)
        if kind == 'email':
            return order.action_quotation_send()
        if kind == 'sms':
            if 'sms.composer' not in self.env:
                raise UserError(self.env._('The SMS app is not installed.'))
            if not order.partner_id.phone:
                raise UserError(self.env._('%s has no phone number.', order.partner_id.display_name))
            document = self.env._('order') if order.state == 'sale' else self.env._('quotation')
            return {
                'type': 'ir.actions.act_window', 'name': self.env._('Send SMS'), 'res_model': 'sms.composer',
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'new',
                'context': {
                    'default_res_model': 'sale.order', 'default_res_id': order.id,
                    'default_composition_mode': 'comment', 'default_number_field_name': 'phone',
                    'default_body': self.env._(
                        '%(company)s: your %(document)s %(name)s is %(amount)s. Thank you.',
                        company=order.company_id.name, document=document, name=order.name,
                        amount=order.currency_id.format(order.amount_total)),
                },
            }
        raise UserError(self.env._('Unknown action.'))

    def _lots_of(self, product):
        """Every coil (lot) of the product with free stock, wherever it is: the seller may pick some, optionally."""
        rows = self.env['stock.quant'].sudo()._read_group(
            [('product_id', '=', product.id), ('company_id', '=', self.env.company.id),
             ('location_id.usage', '=', 'internal'), ('lot_id', '!=', False)],
            ['lot_id', 'location_id'], ['quantity:sum', 'reserved_quantity:sum'])
        lots = []
        for lot, location, quantity, reserved in rows:
            free = (quantity or 0.0) - (reserved or 0.0)
            if product.uom_id.compare(free, 0) <= 0:
                continue
            lots.append({
                'id': lot.id, 'name': lot.name, 'location_id': location.id, 'location': location.complete_name,
                'warehouse': location.warehouse_id.name or '', 'free': free, 'free_text': _fmt(free),
                'lc': lot.mt_lc_id.name or '', 'count': lot.mt_count_text or '',
            })
        return sorted(lots, key=lambda r: (r['location'], r['name']))

    def _free_at(self, product, location):
        """Free kg of the product at the location (and below it), or in the whole company without one."""
        domain = [('product_id', '=', product.id), ('company_id', '=', self.env.company.id),
                  ('location_id.usage', '=', 'internal')]
        if location:
            domain.append(('location_id', 'child_of', location.id))
        [(quantity, reserved)] = self.env['stock.quant'].sudo()._read_group(
            domain, [], ['quantity:sum', 'reserved_quantity:sum'])
        return max((quantity or 0.0) - (reserved or 0.0), 0.0)

    def _demand_note(self, rows, query, order):
        """The chatter note of the quotation: what the customer wanted, what was quoted, what was in stock."""
        _ = self.env._
        head = Markup('<tr>%s</tr>') % Markup('').join(
            Markup('<th style="padding:2px 8px;text-align:%s;">%s</th>') % (align, label) for label, align in [
                (_('Product'), 'left'), (_('From'), 'left'), (_('Customer wanted (kg)'), 'right'),
                (_('Quoted (kg)'), 'right'), (_('Free in stock then (kg)'), 'right'), (_('In stock?'), 'left'),
                (_('Not served (kg)'), 'right')])
        body = Markup('')
        for row in rows:
            if row['free'] >= row['asked']:
                in_stock = _('Yes, all of it')
            elif row['free'] > 0:
                in_stock = _('Partly: %s kg short', _fmt(row['asked'] - row['free']))
            else:
                in_stock = _('No stock')
            cells = [(row['product'].display_name, 'left'), (row['location'].display_name or _('Warehouse decides'), 'left'),
                     (_fmt(row['asked']), 'right'), (_fmt(row['quoted']), 'right'), (_fmt(row['free']), 'right'),
                     (in_stock, 'left'), (_fmt(row['asked'] - row['served']), 'right')]
            body += Markup('<tr>%s</tr>') % Markup('').join(
                Markup('<td style="padding:2px 8px;text-align:%s;">%s</td>') % (align, escape(text))
                for text, align in cells)
        title = _('Sales order confirmed on the Quick Quotation screen (%s).', query.name) if order.state == 'sale' \
            else _('Quotation made on the Quick Quotation screen (%s).', query.name)
        totals = _('Customer wanted %(asked)s kg, quoted %(quoted)s kg, not served %(short)s kg.',
                   asked=_fmt(sum(r['asked'] for r in rows)), quoted=_fmt(sum(r['quoted'] for r in rows)),
                   short=_fmt(sum(r['asked'] - r['served'] for r in rows)))
        return Markup('<p><b>%s</b><br/>%s</p><table style="border-collapse:collapse;">%s%s</table>') % (
            title, totals, head, body)

    @api.model
    def create_quotation(self, partner_id, lines, note='', confirm=False, decision='full_demand'):
        """The salesman's decision on what the customer asked, like the order query's four buttons:

        quote_available  quote what is free at the chosen location, the rest is demand not served
        full_demand      quote what was typed; a line may say the customer wanted more (``asked``): the extra,
                         and any part not in stock, is demand not served
        pre_order        quote everything asked, all of it is demand not served (nothing in stock)
        cancelled        no quotation, the customer left: all of it is demand not served

        Every line is kept as an order query with demand requests, so the workspace, the KPI dashboard and
        the demand reports count it like any other query.
        """
        self._check()
        if decision not in ('quote_available', 'full_demand', 'pre_order', 'cancelled'):
            raise UserError(self.env._('Unknown decision.'))
        partner = self.env['res.partner'].browse(int(partner_id or 0)).exists()
        if not partner:
            raise UserError(self.env._('Choose the customer first.'))
        rows = []
        for line in lines or []:
            product = self.env['product.product'].browse(int(line.get('product_id') or 0)).exists()
            asked = float(line.get('qty') or 0.0)
            if not product or asked <= 0:
                continue
            location = self.env['stock.location'].browse(int(line.get('location_id') or 0)).exists()
            if location and (location.usage != 'internal' or location.company_id not in (self.env.company, False)):
                raise UserError(self.env._('%s is not a stock location of this company.', location.display_name))
            free = self._free_at(product, location)
            qty = asked  # what the salesman typed on the line
            asked = max(float(line.get('asked') or 0.0), qty)  # what the customer really wanted, when it was more
            if decision == 'quote_available':
                quoted = served = min(qty, free)
            elif decision == 'full_demand':
                quoted, served = qty, min(qty, free)
            elif decision == 'pre_order':
                quoted, served = qty, 0.0
            else:
                quoted = served = 0.0
            lot_rows = []
            for chosen in line.get('lots') or []:
                lot = self.env['stock.lot'].browse(int(chosen.get('lot_id') or 0)).exists()
                lot_qty = float(chosen.get('qty') or 0.0)
                if not lot or lot.product_id != product or lot_qty <= 0:
                    continue
                lot_rows.append({'lot': lot, 'qty': lot_qty})
            count_qty = float(line.get('count_qty') or 0.0)
            count_uom = self.env['uom.uom'].browse(int(line.get('count_uom_id') or 0)).exists()
            rows.append({'product': product, 'location': location, 'qty': qty, 'asked': asked, 'served': served,
                         'free': free,
                         'quoted': quoted, 'price': line.get('price'), 'lots': lot_rows,
                         # the customer wanted more than was quoted: only the available part was quoted
                         'source': 'quote_available' if decision == 'full_demand' and asked > qty else decision,
                         'count_qty': count_qty if count_uom else 0.0, 'count_uom': count_uom,
                         'size': str(line.get('size') or '').strip()[:60]})
        if not rows:
            raise UserError(self.env._('Add at least one item with a quantity.'))
        if decision == 'quote_available' and not any(row['quoted'] > 0 for row in rows):
            raise UserError(self.env._('Nothing is free to quote. Use "Pre-Order" or "Quote Full Demand" instead.'))

        warehouse = rows[0]['location'].warehouse_id or self.env['stock.warehouse'].search(
            [('company_id', '=', self.env.company.id)], limit=1)
        query = self.env['metal.order.query'].create({
            'partner_id': partner.id, 'warehouse_id': warehouse.id or False,
            'line_ids': [Command.create({
                'product_id': row['product'].id, 'asked_qty': row['asked'],
                'count_uom_id': row['count_uom'].id or False, 'asked_count': row['count_qty']}) for row in rows],
        })
        order = self.env['sale.order']
        order_lines = []
        for row in rows:
            if row['quoted'] <= 0:
                continue
            vals = {'product_id': row['product'].id, 'product_uom_qty': row['quoted'],
                    'mt_source_location_id': row['location'].id or False, 'mt_size': row['size'] or False}
            if row['price'] not in (None, '', False):
                vals['price_unit'] = float(row['price'])
            if row['lots']:
                vals['mt_lot_ids'] = [Command.set([r['lot'].id for r in row['lots']])]
                vals['mt_lot_qty_ids'] = [Command.create({
                    'lot_id': r['lot'].id, 'qty': r['qty'], 'location_id': row['location'].id or False})
                    for r in row['lots']]
            if row['count_uom']:
                share = row['quoted'] / row['qty'] if row['qty'] else 1.0
                vals.update(mt_count_uom_id=row['count_uom'].id, mt_count_qty=round(row['count_qty'] * share, 4))
            order_lines.append(Command.create(vals))
        if order_lines:
            order_vals = {'partner_id': partner.id, 'order_line': order_lines, 'origin': query.name}
            if warehouse:
                order_vals['warehouse_id'] = warehouse.id  # the first line's store; other lines follow their own
            if note:
                order_vals['note'] = str(note)[:2000]
            order = self.env['sale.order'].create(order_vals)
            if confirm and decision != 'pre_order':
                order.action_confirm()  # notes the lines sold below cost
            else:
                below = order.order_line._mt_price_warning_note()
                if below:
                    order.message_post(body=below)
            order.message_post(body=self._demand_note(rows, query, order))
            chosen = {}
            for row in rows:
                for lot_row in row['lots']:
                    chosen[lot_row['lot'].id] = chosen.get(lot_row['lot'].id, 0.0) + lot_row['qty']
            if chosen:
                order.message_post(body=self.env['stock.lot'].browse(list(chosen))._mt_origin_note(
                    self.env._('Products and lots chosen by the seller'), chosen))

        Shortage = self.env['metal.demand.shortage']
        for row in rows:
            Shortage._mt_record(
                row['product'], row['asked'], row['served'], row['source'],
                company_id=self.env.company.id, partner_id=partner.id, user_id=self.env.user.id,
                warehouse_id=(row['location'].warehouse_id or warehouse).id or False,
                count_uom_id=row['count_uom'].id or False, asked_count=row['count_qty'],
                sale_order_id=order.id or False, query_id=query.id,
                note=self.env._('From Quick Quotation %s', query.name))
            self.env['metal.demand.request'].create({
                'partner_id': partner.id, 'end_customer_id': partner.id, 'party_type': 'customer',
                'product_id': row['product'].id, 'quantity': row['asked'],
                'warehouse_id': (row['location'].warehouse_id or warehouse).id or False, 'query_id': query.id,
                'sale_order_id': order.id or False, 'state': 'lost' if decision == 'cancelled' else 'quoted'})
        query.write({'sale_order_id': order.id or False,
                     'state': {'quote_available': 'quoted', 'full_demand': 'quoted',
                               'pre_order': 'pre_order', 'cancelled': 'cancel'}[decision]})
        asked = sum(row['asked'] for row in rows)
        short = sum(row['asked'] - row['served'] for row in rows)
        query.message_post(body=self._demand_note(rows, query, order) if order else self.env._(
            'Quick Quotation: %(decision)s. Asked %(asked)s kg, not served %(short)s kg.',
            decision=dict(Shortage._fields['source'].selection)[decision], asked=_fmt(asked), short=_fmt(short)))
        return {'id': order.id or False, 'name': order.name or False, 'state': order.state or False,
                'query_id': query.id, 'query_name': query.name, 'decision': decision,
                'asked': asked, 'short': short, 'short_text': _fmt(short),
                'amount': order.amount_total if order else 0.0,
                'amount_text': order.currency_id.format(order.amount_total) if order else ''}


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    mt_source_location_id = fields.Many2one(
        'stock.location', 'Deliver From', domain="[('usage', '=', 'internal')]", check_company=True,
        help="The store or location this line's goods leave from. Its warehouse makes the delivery.")

    @api.depends('mt_source_location_id')
    def _compute_warehouse_id(self):
        super()._compute_warehouse_id()
        for line in self.filtered('mt_source_location_id'):
            line.warehouse_id = line.mt_source_location_id.warehouse_id or line.warehouse_id

    def _prepare_procurement_values(self):
        values = super()._prepare_procurement_values()
        if self.mt_source_location_id:
            values['mt_source_location_id'] = self.mt_source_location_id.id
        return values


class StockRule(models.Model):
    _inherit = 'stock.rule'

    def _get_stock_move_values(self, product_id, product_qty, product_uom, location_dest_id, name, origin,
                               company_id, values):
        move_values = super()._get_stock_move_values(product_id, product_qty, product_uom, location_dest_id, name,
                                                     origin, company_id, values)
        source = self.env['stock.location'].browse(values.get('mt_source_location_id') or [])
        if source and move_values.get('location_id'):
            start = self.env['stock.location'].browse(move_values['location_id'])
            if source._child_of(start):  # the move takes the goods straight from the chosen location
                move_values['location_id'] = source.id
        return move_values
