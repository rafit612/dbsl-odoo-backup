from collections import defaultdict

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from .metal_access import require_feature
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
        for partner in partners:
            due = partner.sudo()._mt_receivable_amounts(self.env.company, [])['due'] if show_due else 0.0
            result.append({'id': partner.id, 'name': partner.display_name, 'phone': partner.phone or '',
                           'due': due, 'due_text': self.env.company.currency_id.format(due) if due else ''})
        return result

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
        an accounting package's sales voucher."""
        self._check()
        domain = [('is_storable', '=', True), ('sale_ok', '=', True),
                  ('company_id', 'in', [False, self.env.company.id])]
        for word in str(term or '').split()[:6]:
            domain += ['|', ('name', 'ilike', word), ('default_code', 'ilike', word)]
        limit = min(int(limit or 40), 100)
        if in_stock_only:
            in_stock = self.env['stock.quant'].sudo()._read_group([
                ('company_id', '=', self.env.company.id), ('location_id.usage', '=', 'internal'),
                ('quantity', '>', 0)], ['product_id'])
            domain.append(('id', 'in', [product.id for (product,) in in_stock]))
        products = self.env['product.product'].search(domain, limit=limit + 1, order='default_code, name')
        has_more = len(products) > limit
        products = products[:limit]
        free = self._free_by_product(products)
        return {'has_more': has_more, 'items': [{
            'id': p.id, 'code': p.default_code or '', 'name': p.with_context(display_default_code=False).display_name,
            'uom': p.uom_id.name, 'free': free.get(p.id, 0.0), 'free_text': _fmt(free.get(p.id, 0.0)),
            'price': p.lst_price,
        } for p in products]}

    @api.model
    def item_locations(self, product_id):
        """Where the item is: free kg and coils / pieces per internal location."""
        self._check()
        product = self.env['product.product'].browse(int(product_id)).exists()
        if not product:
            raise UserError(self.env._('This product no longer exists.'))
        rows = product._mt_stock_by_location(self.env.company)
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
            })
        return {
            'product': {'id': product.id, 'code': product.default_code or '',
                        'name': product.with_context(display_default_code=False).display_name,
                        'uom': product.uom_id.name, 'price': product.lst_price},
            'locations': locations,
        }

    @api.model
    def create_quotation(self, partner_id, lines, note='', confirm=False):
        """One quotation from the typed lines: each line keeps the location its stock comes from."""
        self._check()
        partner = self.env['res.partner'].browse(int(partner_id or 0)).exists()
        if not partner:
            raise UserError(self.env._('Choose the customer first.'))
        values = []
        for line in lines or []:
            product = self.env['product.product'].browse(int(line.get('product_id') or 0)).exists()
            qty = float(line.get('qty') or 0.0)
            if not product or qty <= 0:
                continue
            location = self.env['stock.location'].browse(int(line.get('location_id') or 0)).exists()
            if location and (location.usage != 'internal' or location.company_id not in (self.env.company, False)):
                raise UserError(self.env._('%s is not a stock location of this company.', location.display_name))
            vals = {'product_id': product.id, 'product_uom_qty': qty,
                    'mt_source_location_id': location.id or False}
            if line.get('price') not in (None, '', False):
                vals['price_unit'] = float(line['price'])
            if line.get('count_qty') and line.get('count_uom_id'):
                vals.update(mt_count_qty=float(line['count_qty']), mt_count_uom_id=int(line['count_uom_id']))
            values.append(Command.create(vals))
        if not values:
            raise UserError(self.env._('Add at least one item with a quantity.'))
        warehouses = self.env['stock.location'].browse(
            [int(line.get('location_id') or 0) for line in lines or []]).exists().warehouse_id
        order_vals = {'partner_id': partner.id, 'order_line': values}
        if warehouses:
            order_vals['warehouse_id'] = warehouses[0].id  # the first line's store; other lines follow their own
        if note:
            order_vals['note'] = str(note)[:2000]
        order = self.env['sale.order'].create(order_vals)
        order.message_post(body=self.env._('Quotation made on the Quick Quotation screen.'))
        if confirm:
            order.action_confirm()
        return {'id': order.id, 'name': order.name, 'state': order.state,
                'amount': order.amount_total, 'amount_text': order.currency_id.format(order.amount_total)}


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
