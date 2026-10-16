from collections import defaultdict

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.tools import SQL

from .product import _fmt
from .sale_order import bool_domain


def can_see_cost(env):
    return env.su or env.user.has_group('dotbd_metal_trade.group_see_cost')


class MetalCustomerPrice(models.Model):
    """The price a customer last paid for a product: customers are not on price lists, each one has their own rate
    per product, higher for one, lower for another. Kept up to date by confirmed sales orders and by invoices made
    without an order; new quotation lines start from it (client 2026-10-16)."""
    _name = 'metal.customer.price'
    _inherit = ['mail.thread']
    _description = 'Customer Price'
    _order = 'partner_id, product_id'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', required=True, index=True, default=lambda self: self.env.company)
    partner_id = fields.Many2one('res.partner', 'Customer', required=True, index=True, ondelete='cascade',
                                 domain="[('parent_id', '=', False)]")
    product_id = fields.Many2one('product.product', 'Product', required=True, index=True, ondelete='cascade',
                                 check_company=True)
    uom_id = fields.Many2one(related='product_id.uom_id', string='Unit')
    currency_id = fields.Many2one('res.currency', required=True, default=lambda self: self.env.company.currency_id)
    price_unit = fields.Monetary('Last Price', currency_field='currency_id', required=True, tracking=True,
                                 help="Per unit, after the line discount, as on the order or invoice.")
    date = fields.Date('Sold On', required=True, default=fields.Date.context_today, tracking=True)
    sale_order_id = fields.Many2one('sale.order', 'Sales Order', check_company=True, ondelete='set null', tracking=True)
    invoice_id = fields.Many2one('account.move', 'Invoice', check_company=True, ondelete='set null', tracking=True)
    quantity = fields.Float('Quantity', digits='Product Unit')
    user_id = fields.Many2one('res.users', 'Salesperson', tracking=True)
    previous_price = fields.Monetary('Price Before', currency_field='currency_id')
    previous_date = fields.Date('Sold Before On')
    previous_order_id = fields.Many2one('sale.order', 'Order Before', check_company=True, ondelete='set null')
    list_price = fields.Float('Product Price Now', compute='_compute_list_price', digits='Product Price')
    price_went_up = fields.Boolean('Product Price Went Up', compute='_compute_list_price', search='_search_price_went_up',
                                   help="The product's price is now higher than this customer's last price.")

    _unique_customer_product = models.Constraint(
        'UNIQUE(company_id, partner_id, product_id)', 'A customer has one price per product.')

    @api.depends('product_id', 'price_unit')
    def _compute_list_price(self):
        for row in self:
            row.list_price = row.product_id.lst_price
            # the product price is in company currency
            last = row.currency_id._convert(row.price_unit, row.company_id.currency_id, row.company_id,
                                            fields.Date.context_today(row)) if row.currency_id else row.price_unit
            row.price_went_up = bool(row.product_id) and row.company_id.currency_id.compare_amounts(
                row.list_price, last) > 0

    def _search_price_went_up(self, operator, value):
        rows = self.search([('company_id', 'in', self.env.companies.ids)])
        return bool_domain(operator, value, rows.filtered('price_went_up').ids)

    @api.depends('partner_id', 'product_id')
    def _compute_display_name(self):
        for row in self:
            row.display_name = '%s · %s' % (row.partner_id.display_name or '', row.product_id.display_name or '')

    def action_history(self):
        """Every confirmed sale of this product to this customer, newest first."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': self.env._('Price History'), 'res_model': 'sale.order.line',
            'view_mode': 'list', 'views': [(self.env.ref('dotbd_metal_trade.view_metal_customer_price_history').id, 'list')],
            'domain': [('order_id.partner_id', 'child_of', self.partner_id.id), ('product_id', '=', self.product_id.id),
                       ('state', '=', 'sale'), ('company_id', '=', self.company_id.id)],
            'context': {'create': False},
        }

    # ------------------------------------------------------------------ reading

    @api.model
    def _mt_find(self, partner, product, company):
        if not partner or not product:
            return self.browse()
        return self.sudo().search([('company_id', '=', company.id), ('product_id', '=', product.id),
                                   ('partner_id', '=', partner.commercial_partner_id.id)], limit=1)

    @api.model
    def _mt_last(self, partner, product, company, currency=None, uom=None, exclude_order=None, exclude_invoice=None):
        """{price, date, order} of the customer's last sale of the product, in ``currency`` per ``uom``; the sale of
        ``exclude_order`` / ``exclude_invoice`` itself is skipped (a document shows the price before it). Empty dict
        when never sold."""
        row = self._mt_find(partner, product, company)
        if not row:
            return {}
        price, date, order = row.price_unit, row.date, row.sale_order_id
        if (exclude_order and order and order == exclude_order) or \
                (exclude_invoice and row.invoice_id and row.invoice_id == exclude_invoice):
            if not row.previous_date:
                return {}
            price, date, order = row.previous_price, row.previous_date, row.previous_order_id
        currency = currency or company.currency_id
        if row.currency_id != currency:
            price = row.currency_id._convert(price, currency, company, fields.Date.context_today(self))
        if uom and uom != product.uom_id:
            price = product.uom_id._compute_price(price, uom)
        return {'price': price, 'date': date, 'order': order, 'currency': currency}

    @api.model
    def _mt_last_text(self, last):
        if not last:
            return ''
        text = '%s · %s' % (last['currency'].format(last['price']), fields.Date.to_string(last['date']))
        return '%s · %s' % (text, last['order'].name) if last['order'] else text

    # ------------------------------------------------------------------ writing

    @api.model
    def _mt_record(self, rows):
        """Remember the latest price per (company, customer, product). ``rows``: dicts with company, partner, product,
        price (per product unit, company currency or ``currency``), date, order, invoice, qty, user."""
        latest = {}
        for row in rows:
            key = (row['company'].id, row['partner'].commercial_partner_id.id, row['product'].id)
            if key not in latest or (row['date'], row['order'].id or 0) >= (latest[key]['date'], latest[key]['order'].id or 0):
                latest[key] = row
        Price = self.sudo().with_context(tracking_disable=False)
        for (company_id, partner_id, product_id), row in latest.items():
            source = row['order'] or row['invoice']
            note = self.env._('Price from %(document)s (%(user)s).', document=source.name or '', user=self.env.user.name)
            current = Price.search([('company_id', '=', company_id), ('partner_id', '=', partner_id),
                                    ('product_id', '=', product_id)], limit=1)
            vals = {'price_unit': row['price'], 'currency_id': row['currency'].id, 'date': row['date'],
                    'sale_order_id': row['order'].id or False, 'invoice_id': row['invoice'].id or False,
                    'quantity': row['qty'], 'user_id': row['user'].id or False}
            if not current:
                created = Price.create(dict(vals, company_id=company_id, partner_id=partner_id, product_id=product_id))
                created.message_post(body=note)
                continue
            if row['date'] < current.date:
                continue  # an older sale confirmed late does not replace the newer price
            same_sale = (row['order'] and row['order'] == current.sale_order_id) or \
                (row['invoice'] and row['invoice'] == current.invoice_id)
            if not same_sale:
                vals.update(previous_price=current.price_unit, previous_date=current.date,
                            previous_order_id=current.sale_order_id.id or False)
            current.write(vals)
            current.message_post(body=note)

    @api.model
    def _mt_goods_line(self, product):
        return product and product.type == 'consu'

    @api.model
    def _mt_rows_from_sale_lines(self, lines):
        rows = []
        for line in lines:
            order = line.order_id
            if line.display_type or line.is_downpayment or line.mt_is_due_note or not self._mt_goods_line(line.product_id):
                continue
            net = line._mt_net_price()
            if net <= 0:
                continue
            rows.append({'company': order.company_id, 'partner': order.partner_id, 'product': line.product_id,
                         'price': net, 'currency': order.currency_id, 'date': order.date_order.date(),
                         'order': order, 'invoice': self.env['account.move'], 'qty': line.product_uom_qty,
                         'user': order.user_id})
        return rows

    @api.model
    def _mt_rows_from_invoice_lines(self, lines):
        rows = []
        for line in lines:
            move = line.move_id
            if line.display_type != 'product' or line.sale_line_ids or not self._mt_goods_line(line.product_id):
                continue
            qty = line.quantity
            net = line.price_subtotal / qty if qty else 0.0
            if line.product_uom_id and line.product_uom_id != line.product_id.uom_id:
                net = line.product_uom_id._compute_price(net, line.product_id.uom_id)
            if net <= 0:
                continue
            rows.append({'company': move.company_id, 'partner': move.partner_id, 'product': line.product_id,
                         'price': net, 'currency': move.currency_id, 'date': move.invoice_date or move.date,
                         'order': self.env['sale.order'], 'invoice': move, 'qty': qty,
                         'user': move.invoice_user_id})
        return rows

    @api.model
    def _mt_rebuild(self):
        """Fill the prices from what was already sold: the last two confirmed sales per customer and product (the
        older one becomes "before"), then invoices made without an order when they are newer."""
        self.env['sale.order.line'].flush_model()
        self.env['sale.order'].flush_model()
        self.env.cr.execute(SQL("""
            SELECT id FROM (
                SELECT l.id, row_number() OVER (
                           PARTITION BY o.company_id, p.commercial_partner_id, l.product_id
                           ORDER BY o.date_order DESC, o.id DESC, l.id DESC) AS rank
                  FROM sale_order_line l
                  JOIN sale_order o ON o.id = l.order_id
                  JOIN res_partner p ON p.id = o.partner_id
                  JOIN product_product pp ON pp.id = l.product_id
                  JOIN product_template pt ON pt.id = pp.product_tmpl_id
                 WHERE o.state = 'sale' AND l.display_type IS NULL AND pt.type = 'consu'
                   AND l.price_unit > 0 AND NOT COALESCE(l.is_downpayment, FALSE)
                   AND NOT COALESCE(l.mt_is_due_note, FALSE)
            ) ranked WHERE rank <= 2 ORDER BY id"""))
        lines = self.env['sale.order.line'].sudo().browse([row[0] for row in self.env.cr.fetchall()])
        rows = sorted(self._mt_rows_from_sale_lines(lines), key=lambda r: (r['date'], r['order'].id))
        for row in rows:  # oldest first, so the newest ends as the price and the one before as "before"
            self._mt_record([row])
        self.env['account.move.line'].flush_model()
        self.env.cr.execute(SQL("""
            SELECT DISTINCT ON (m.company_id, p.commercial_partner_id, l.product_id) l.id
              FROM account_move_line l
              JOIN account_move m ON m.id = l.move_id
              JOIN res_partner p ON p.id = m.partner_id
             WHERE m.move_type = 'out_invoice' AND m.state = 'posted' AND l.display_type = 'product'
               AND l.product_id IS NOT NULL
               AND NOT EXISTS (SELECT 1 FROM sale_order_line_invoice_rel r WHERE r.invoice_line_id = l.id)
             ORDER BY m.company_id, p.commercial_partner_id, l.product_id, m.invoice_date DESC NULLS LAST, l.id DESC"""))
        inv_lines = self.env['account.move.line'].sudo().browse([row[0] for row in self.env.cr.fetchall()])
        self._mt_record(self._mt_rows_from_invoice_lines(inv_lines))
        return self.sudo().search_count([])


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _mt_unit_cost(self, company, lot_qty=None):
        """Cost per product unit in company currency, and where it comes from. With coils (``lot_qty``:
        {lot: kg}) each coil counts at its own cost — its own valuation when the product is valued per lot, else the
        landed cost per unit of its LC shipment — weighted by kg; otherwise the product's average cost."""
        self.ensure_one()
        product = self.with_company(company)
        average = product.avg_cost or product.standard_price
        if not lot_qty:
            return average, self.env._('average cost')
        total = weight = 0.0
        names = []
        for lot, qty in lot_qty.items():
            cost = 0.0
            lot = lot.with_company(company)
            if lot.lot_valuated:
                cost = lot.avg_cost
            elif lot.mt_shipment_id:
                cost = self.env['metal.lc.shipment.line'].sudo().search(
                    [('shipment_id', '=', lot.mt_shipment_id.id), ('product_id', '=', self.id),
                     ('landed_unit_cost', '>', 0)], limit=1).landed_unit_cost
            total += (cost or average) * qty
            weight += qty
            names.append(lot.mt_lc_id.name or lot.name)
        if not weight:
            return average, self.env._('average cost')
        return total / weight, self.env._('cost of %s', ', '.join(dict.fromkeys(names)))


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    mt_below_cost_count = fields.Integer('Lines Below Cost', compute='_compute_mt_below_cost_count')

    @api.depends('order_line.mt_below_cost')
    def _compute_mt_below_cost_count(self):
        for order in self:
            order.mt_below_cost_count = len(order.order_line.filtered('mt_below_cost'))

    def action_confirm(self):
        result = super().action_confirm()
        confirmed = self.filtered(lambda o: o.state == 'sale')
        Price = self.env['metal.customer.price']
        Price._mt_record(Price._mt_rows_from_sale_lines(confirmed.order_line))
        for order in confirmed:
            note = order.order_line._mt_price_warning_note()
            if note:
                order.message_post(body=note)
        return result


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    mt_last_price = fields.Monetary('Customer Last Price', compute='_compute_mt_customer_price',
                                    help="What this customer paid per unit for this product last time (another order).")
    mt_last_price_text = fields.Char('Last Price', compute='_compute_mt_customer_price',
                                     help="What this customer paid per unit for this product last time: price, date and order.")
    mt_cost_price = fields.Monetary('Unit Cost', compute='_compute_mt_customer_price', currency_field='mt_company_currency_id',
                                    groups='dotbd_metal_trade.group_see_cost',
                                    help="Cost per unit: of the chosen or delivered coils (their LC), else the average cost.")
    mt_company_currency_id = fields.Many2one(related='company_id.currency_id', string='Company Currency')
    mt_below_cost = fields.Boolean('Below Cost', compute='_compute_mt_customer_price')
    mt_price_went_up = fields.Boolean('Product Price Went Up', compute='_compute_mt_customer_price')
    mt_price_note = fields.Char('Price Check', compute='_compute_mt_customer_price')

    def _mt_net_price(self):
        """Per product unit, after discount, without tax."""
        self.ensure_one()
        net = self.price_subtotal / self.product_uom_qty if self.product_uom_qty else self.price_unit * (1 - (self.discount or 0.0) / 100)
        if self.product_uom_id and self.product_id and self.product_uom_id != self.product_id.uom_id:
            net = self.product_uom_id._compute_price(net, self.product_id.uom_id)
        return net

    def _mt_lot_qty(self):
        """{lot: kg} of this line: the coils chosen by the seller, else the coils reserved or delivered."""
        lots = defaultdict(float)
        for row in self.mt_lot_qty_ids:
            lots[row.lot_id] += row.qty
        if not lots:
            for move_line in self.move_ids.filtered(lambda m: m.state != 'cancel').move_line_ids.filtered('lot_id'):
                lots[move_line.lot_id] += move_line.quantity
        return dict(lots)

    def _mt_cost_and_source(self):
        self.ensure_one()
        return self.product_id._mt_unit_cost(self.company_id or self.env.company, self._mt_lot_qty())

    @api.depends('product_id', 'product_uom_id', 'price_unit', 'discount', 'product_uom_qty', 'order_id.partner_id',
                 'order_id.currency_id', 'mt_lot_qty_ids.qty', 'mt_lot_qty_ids.lot_id', 'move_ids.move_line_ids.lot_id')
    def _compute_mt_customer_price(self):
        Price = self.env['metal.customer.price']
        see_cost = can_see_cost(self.env)
        for line in self:
            line.mt_last_price = 0.0
            line.mt_last_price_text = False
            line.mt_cost_price = 0.0
            line.mt_below_cost = line.mt_price_went_up = False
            line.mt_price_note = False
            order = line.order_id
            if line.display_type or not line.product_id or line.product_id.type != 'consu' or line.mt_is_due_note:
                continue
            company = line.company_id or self.env.company
            last = Price._mt_last(order.partner_id, line.product_id, company, order.currency_id, line.product_uom_id,
                                  exclude_order=order._origin)
            if last:
                line.mt_last_price = last['price']
                line.mt_last_price_text = Price._mt_last_text(last)
            cost, source = line.sudo()._mt_cost_and_source()
            line.mt_cost_price = cost
            net = line._mt_net_price()
            if order.currency_id and order.currency_id != company.currency_id:
                net = order.currency_id._convert(net, company.currency_id, company, fields.Date.context_today(line))
            notes = []
            if cost and line.price_unit and company.currency_id.compare_amounts(net, cost) < 0:
                line.mt_below_cost = True
                notes.append(self.env._('Below cost (%s)', company.currency_id.format(cost)) if see_cost
                             else self.env._('Below cost'))
            list_price = line.product_id.lst_price
            if last and line.currency_id.compare_amounts(list_price, last['price']) > 0:
                line.mt_price_went_up = True
                notes.append(self.env._('Product price is now %(now)s, the customer last paid %(last)s',
                                        now=line.currency_id.format(list_price), last=line.currency_id.format(last['price'])))
            line.mt_price_note = ' · '.join(notes) or False

    @api.depends('order_id.partner_id')
    def _compute_price_unit(self):
        """A new line starts at the customer's last price for the product, when they bought it before; otherwise
        the usual product / price-list price. A price typed by hand is kept (Odoo's own rule)."""
        free = self.filtered(lambda l: l.order_id and l.product_id and not l.is_downpayment and not l.qty_invoiced
                             and not (l.currency_id or l.company_id.currency_id or self.env.company.currency_id).compare_amounts(
                                 l.technical_price_unit, l.price_unit)
                             and not self.env.context.get('mt_no_customer_price'))
        super()._compute_price_unit()
        Price = self.env['metal.customer.price']
        for line in free:
            company = line.company_id or self.env.company
            # only quotations: a confirmed order keeps the price it was sold at (03 AD-13)
            if not company.mt_use_customer_price or line.product_id.type != 'consu' \
                    or line.order_id.state not in ('draft', 'sent'):
                continue
            last = Price._mt_last(line.order_id.partner_id, line.product_id, company, line.order_id.currency_id,
                                  line.product_uom_id, exclude_order=line.order_id._origin)
            if last:
                line.with_context(sale_write_from_compute=True).update(
                    {'price_unit': last['price'], 'technical_price_unit': last['price']})

    def write(self, vals):
        """A changed unit price is noted on the order's chatter: before → after, the customer's last price and
        whether it is below cost (client 2026-10-16, "chatter e tracking thakbe")."""
        if 'price_unit' not in vals or self.env.context.get('sale_write_from_compute'):
            return super().write(vals)
        before = {line.id: line.price_unit for line in self if not line.display_type}
        result = super().write(vals)
        by_order = defaultdict(list)
        for line in self.filtered(lambda l: l.id in before):
            if line.currency_id.compare_amounts(before[line.id], line.price_unit):
                by_order[line.order_id].append(line)
        for order, lines in by_order.items():
            items = Markup('').join(Markup('<li>%s</li>') % escape(self.env._(
                '%(product)s: %(before)s → %(after)s%(last)s%(below)s', product=line.product_id.display_name,
                before=line.currency_id.format(before[line.id]), after=line.currency_id.format(line.price_unit),
                last=self.env._(' (customer\'s last price %s)', line.mt_last_price_text) if line.mt_last_price_text else '',
                below=self.env._(' — below cost') if line.mt_below_cost else '')) for line in lines)
            order.message_post(body=Markup('<p><b>%s</b></p><ul>%s</ul>') % (
                self.env._('Unit price changed by %s:', self.env.user.name), items))
        return result

    @api.onchange('price_unit', 'discount')
    def _onchange_mt_price_check(self):
        if self.mt_below_cost and self.price_unit:
            return {'warning': {'title': self.env._('Below cost'), 'message': self.env._(
                '%(product)s: %(note)s. Check the price before sending the quotation.',
                product=self.product_id.display_name, note=self.mt_price_note)}}

    def _mt_price_warning_note(self):
        """Chatter table of lines sold below cost, so a manager sees who sold what under cost."""
        lines = self.filtered('mt_below_cost')
        if not lines:
            return False
        # the chatter is read by everyone on the order: no cost figure here, the Cost column shows it to those allowed
        rows = Markup('').join(Markup('<li>%s</li>') % escape(self.env._(
            '%(product)s: %(qty)s %(uom)s at %(price)s', product=line.product_id.display_name,
            qty=_fmt(line.product_uom_qty), uom=line.product_uom_id.name or '',
            price=line.currency_id.format(line.price_unit))) for line in lines)
        return Markup('<p><b>%s</b></p><ul>%s</ul>') % (
            self.env._('Priced below cost by %s:', self.env.user.name), rows)


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _post(self, soft=True):
        posted = super()._post(soft=soft)
        invoices = posted.filtered(lambda m: m.move_type == 'out_invoice')
        if invoices:
            Price = self.env['metal.customer.price']
            Price._mt_record(Price._mt_rows_from_invoice_lines(invoices.invoice_line_ids))
        return posted


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    mt_last_price_text = fields.Char('Last Price', compute='_compute_mt_customer_price',
                                     help="What this customer paid per unit for this product last time: price, date and order.")
    mt_below_cost = fields.Boolean('Below Cost', compute='_compute_mt_customer_price')
    mt_price_note = fields.Char('Price Check', compute='_compute_mt_customer_price')

    @api.depends('product_id', 'price_unit', 'discount', 'quantity', 'move_id.partner_id', 'product_uom_id')
    def _compute_mt_customer_price(self):
        Price = self.env['metal.customer.price']
        see_cost = can_see_cost(self.env)
        for line in self:
            line.mt_last_price_text = False
            line.mt_below_cost = False
            line.mt_price_note = False
            move = line.move_id
            if move.move_type != 'out_invoice' or line.display_type != 'product' or not line.product_id \
                    or line.product_id.type != 'consu':
                continue
            company = move.company_id or self.env.company
            last = Price._mt_last(move.partner_id, line.product_id, company, move.currency_id, line.product_uom_id,
                                  exclude_order=line.sale_line_ids.order_id[:1] or None,
                                  exclude_invoice=move._origin or None)
            line.mt_last_price_text = Price._mt_last_text(last) or False
            lot_qty = line.sale_line_ids[:1].sudo()._mt_lot_qty() if line.sale_line_ids else None
            cost, _source = line.product_id.sudo()._mt_unit_cost(company, lot_qty)
            net = line.price_unit * (1 - (line.discount or 0.0) / 100)
            if line.product_uom_id and line.product_uom_id != line.product_id.uom_id:
                net = line.product_uom_id._compute_price(net, line.product_id.uom_id)
            if move.currency_id != company.currency_id:
                net = move.currency_id._convert(net, company.currency_id, company, move.invoice_date or fields.Date.context_today(line))
            if cost and line.price_unit and company.currency_id.compare_amounts(net, cost) < 0:
                line.mt_below_cost = True
                line.mt_price_note = self.env._('Below cost (%s)', company.currency_id.format(cost)) if see_cost \
                    else self.env._('Below cost')
