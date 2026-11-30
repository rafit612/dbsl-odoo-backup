# -*- coding: utf-8 -*-
"""Advanced order and customer operations.

* **Order changes on Shopify** — items added / removed / re-counted (an order
  edit, a post-purchase upsell) and a new shipping address are followed in
  Odoo until something has shipped.
* **Edit Shopify orders from Odoo** — a quantity changed or a product added
  on a Shopify order in Odoo is applied on Shopify with an order edit
  (begin → set quantity / add variant → commit), in a queued job.
* **Customers and orders → Shopify** — Send to Shopify on a contact
  (``customerSet``, upsert by e-mail, + address) or on an Odoo sales order
  (``orderCreate``: lines on the linked variants, customer, shipping).
* **Point of Sale** orders can be left out.
* **Segments** — Shopify customer segments become contact tags.
* **B2B** — companies with their locations and contacts become company
  contacts; an order bought for a company is invoiced to the company and
  shipped to its location (store option).
"""
from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError

from ..tools.shopify_api import gid as make_gid

ORDER_EDIT_BEGIN = """mutation($id: ID!) { orderEditBegin(id: $id) {
  calculatedOrder { id lineItems(first: 250) { nodes { id quantity variant { id } } } } userErrors { field message } } }"""
ORDER_EDIT_SET_QTY = """mutation($id: ID!, $line: ID!, $qty: Int!) {
  orderEditSetQuantity(id: $id, lineItemId: $line, quantity: $qty, restock: true) { userErrors { field message } } }"""
ORDER_EDIT_ADD = """mutation($id: ID!, $variant: ID!, $qty: Int!) {
  orderEditAddVariant(id: $id, variantId: $variant, quantity: $qty, allowDuplicates: true) { userErrors { field message } } }"""
ORDER_EDIT_COMMIT = """mutation($id: ID!, $note: String) { orderEditCommit(id: $id, notifyCustomer: false, staffNote: $note) {
  order { id lineItems(first: 250) { nodes { id currentQuantity variant { id } } } } userErrors { field message } } }"""
CUSTOMER_SET = """mutation($input: CustomerSetInput!, $identifier: CustomerSetIdentifiers) {
  customerSet(input: $input, identifier: $identifier) { customer { id } userErrors { field message } } }"""
ADDRESS_CREATE = """mutation($c: ID!, $a: MailingAddressInput!) {
  customerAddressCreate(customerId: $c, address: $a, setAsDefault: true) { address { id } userErrors { field message } } }"""
ORDER_CREATE = """mutation($o: OrderCreateOrderInput!) { orderCreate(order: $o, options: {sendReceipt: false}) {
  order { id name lineItems(first: 250) { nodes { id variant { id } } } } userErrors { field message } } }"""
SEGMENTS_QUERY = """query($first: Int!, $after: String) { segments(first: $first, after: $after) {
  pageInfo { hasNextPage endCursor } nodes { id name } } }"""
SEGMENT_MEMBERS = """query($first: Int!, $after: String, $segment: ID!) {
  customerSegmentMembers(first: $first, after: $after, segmentId: $segment) {
    pageInfo { hasNextPage endCursor } edges { node { id } } } }"""
COMPANY_ADDRESS = 'address1 address2 city zip countryCode zoneCode phone recipient companyName'
COMPANIES_QUERY = """query($first: Int!, $after: String, $query: String) { companies(first: $first, after: $after, query: $query) {
  pageInfo { hasNextPage endCursor } nodes { id name externalId note updatedAt
    contacts(first: 50) { nodes { customer { id } } }
    locations(first: 50) { nodes { id name billingAddress { %(a)s } shippingAddress { %(a)s } } } } } }""" % {
    'a': COMPANY_ADDRESS}
COMPANY_QUERY = """query($id: ID!) { company(id: $id) { id name externalId note updatedAt
    contacts(first: 50) { nodes { customer { id } } }
    locations(first: 50) { nodes { id name billingAddress { %(a)s } shippingAddress { %(a)s } } } } }""" % {
    'a': COMPANY_ADDRESS}


class ShopifyStore(models.Model):
    _inherit = 'dotbd.shopify.store'

    order_follow_changes = fields.Boolean(
        string='Follow Order Changes', default=True,
        help="Items added / removed and a new shipping address on Shopify update the Odoo order, until "
             "something has shipped.")
    edit_orders_on_shopify = fields.Boolean(
        string='Edit Shopify Orders from Odoo', default=True,
        help="A quantity changed or a product added on a Shopify order in Odoo is applied on Shopify.")
    import_pos_orders = fields.Boolean(string='Import Point of Sale Orders', default=True)
    b2b_mode = fields.Boolean(string='B2B: Invoice the Company',
                              help="An order bought for a Shopify B2B company is invoiced to the company and "
                                   "shipped to the company location.")

    # ----------------------------------------------------------- filters --
    def _order_wanted(self, node):
        if not self.import_pos_orders and (node.get('sourceName') or '') == 'pos':
            return False
        return super()._order_wanted(node)

    # --------------------------------------------- order changes on Shopify --
    def _order_updated(self, order, node):
        super()._order_updated(order, node)
        if not self.order_follow_changes or order.state == 'cancel' or order.locked:
            return
        if 'picking_ids' in order._fields and order.picking_ids.filtered(lambda p: p.state == 'done'):
            return
        if node.get('shippingAddress'):
            shipping = self._order_shipping_partner(order.partner_id, node)
            if shipping != order.partner_shipping_id:
                order.partner_shipping_id = shipping
                order.message_post(body=_('Shipping address changed on Shopify: %s.', shipping.contact_address))
        self._follow_order_lines(order, node)

    def _follow_order_lines(self, order, node):
        by_gid = {l.shopify_line_gid: l for l in order.order_line if l.shopify_line_gid}
        changes = []
        for values in self._order_line_values(node):
            line = by_gid.pop(values['shopify_line_gid'], None)
            if line:
                if line.product_uom_qty != values['product_uom_qty']:
                    changes.append(_('%(p)s: %(a)s → %(b)s', p=line.product_id.display_name,
                                     a=line.product_uom_qty, b=values['product_uom_qty']))
                    line.product_uom_qty = values['product_uom_qty']
            else:
                order.order_line = [Command.create(values)]
                changes.append(_('%s added', values.get('name')))
        for line in by_gid.values():          # gone from Shopify (current quantity 0)
            if '/LineItem/' in line.shopify_line_gid and line.product_uom_qty:
                line.product_uom_qty = 0
                changes.append(_('%s removed', line.product_id.display_name))
        if changes:
            order.message_post(body=_('Changed on Shopify: %s.', '; '.join(changes)))

    # -------------------------------------------------- edit orders on Shopify --
    def _get_job_handlers(self):
        handlers = super()._get_job_handlers()
        handlers.update({'order_edit': self._job_edit_order, 'customer_export': self._job_export_customer,
                         'order_export': self._job_export_order})
        return handlers

    def _job_edit_order(self, order_id):
        order = self.env['sale.order'].browse(int(order_id)).exists()
        Binding = self.env['dotbd.shopify.binding']
        binding = Binding.for_record(self, order) if order else None
        if not binding or order.state != 'sale':
            return None
        client = self._client()
        calculated = client.mutate(ORDER_EDIT_BEGIN, {'id': binding.shopify_gid}, 'orderEditBegin')['calculatedOrder']
        remote = {line['id'].rsplit('/', 1)[-1]: line for line in calculated['lineItems']['nodes']}
        changed = 0
        product_lines = order.order_line.filtered(lambda l: l.product_id and not l.display_type
                                                  and (not l.shopify_line_gid or '/LineItem/' in l.shopify_line_gid))
        for line in product_lines:
            if line.shopify_line_gid:
                calc = remote.get(line.shopify_line_gid.rsplit('/', 1)[-1])
                if calc and calc['quantity'] != int(line.product_uom_qty):
                    client.mutate(ORDER_EDIT_SET_QTY, {'id': calculated['id'], 'line': calc['id'],
                                                       'qty': int(line.product_uom_qty)}, 'orderEditSetQuantity')
                    changed += 1
            else:
                variant = Binding.for_record(self, line.product_id)
                if variant and line.product_uom_qty:
                    client.mutate(ORDER_EDIT_ADD, {'id': calculated['id'], 'variant': variant.shopify_gid,
                                                   'qty': int(line.product_uom_qty)}, 'orderEditAddVariant')
                    changed += 1
        if not changed:
            return None
        result = client.mutate(ORDER_EDIT_COMMIT, {'id': calculated['id'], 'note': _('Edited in Odoo (%s).', order.name)},
                               'orderEditCommit')
        known = set(order.order_line.mapped('shopify_line_gid'))
        for item in result['order']['lineItems']['nodes']:
            if item['id'] in known or not item.get('variant'):
                continue
            product = Binding.find(self, 'product.product', item['variant']['id'])
            line = product_lines.filtered(lambda l: not l.shopify_line_gid and l.product_id == product)[:1]
            if line:
                line.shopify_line_gid = item['id']
        order.message_post(body=_('Order edited on Shopify (%s change(s)).', changed))
        return result

    # ------------------------------------------------- customers → Shopify --
    def _job_export_customer(self, partner_id):
        partner = self.env['res.partner'].browse(int(partner_id)).exists()
        if not partner:
            return None
        return self._export_customer(partner)

    def _export_customer(self, partner):
        if not partner.email:
            raise UserError(_('%s has no e-mail: Shopify customers are found by e-mail.', partner.display_name))
        Binding = self.env['dotbd.shopify.binding']
        names = (partner.name or '').split(' ', 1)
        customer_input = {'email': partner.email, 'firstName': names[0], 'lastName': names[1] if len(names) > 1 else '',
                          'note': partner.comment and str(partner.comment) or None,
                          'tags': partner.category_id.mapped('name')}
        if partner.phone:
            customer_input['phone'] = partner.phone
        binding = Binding.for_record(self, partner)
        identifier = {'id': binding.shopify_gid} if binding else {'email': partner.email}
        client = self._client()
        customer = client.mutate(CUSTOMER_SET, {'input': customer_input, 'identifier': identifier},
                                 'customerSet')['customer']
        if partner.street or partner.city:
            client.mutate(ADDRESS_CREATE, {'c': customer['id'], 'a': {
                'address1': partner.street or '', 'address2': partner.street2 or '', 'city': partner.city or '',
                'zip': partner.zip or '', 'countryCode': partner.country_id.code or None,
                'provinceCode': partner.state_id.code or None, 'company': partner.parent_id.name or None,
                'firstName': customer_input['firstName'], 'lastName': customer_input['lastName']}},
                'customerAddressCreate')
        Binding.bind(self, partner, customer['id'], ref=partner.email, direction='export')
        return customer

    # --------------------------------------------------- orders → Shopify --
    def _job_export_order(self, order_id):
        order = self.env['sale.order'].browse(int(order_id)).exists()
        return self._export_order(order) if order else None

    def _export_order(self, order):
        Binding = self.env['dotbd.shopify.binding']
        if Binding.for_record(self, order):
            raise UserError(_('%s is already on Shopify.', order.name))
        partner = order.partner_id
        customer = Binding.for_record(self, partner)
        if not customer and partner.email:
            self._export_customer(partner)
            customer = Binding.for_record(self, partner)
        currency = order.currency_id.name
        money = lambda amount: {'shopMoney': {'amount': round(amount, 2), 'currencyCode': currency}}  # noqa: E731
        items, shipping = [], []
        lines = order.order_line.filtered(lambda l: l.product_id and not l.display_type)
        for line in lines:
            if line.product_id == self.shipping_product_id or line.product_id.type == 'service' \
                    and 'deliver' in (line.product_id.name or '').lower():
                shipping.append({'title': line.name, 'priceSet': money(line.price_subtotal)})
                continue
            item = {'quantity': int(line.product_uom_qty), 'priceSet': money(line.price_reduce_taxexcl),
                    'taxLines': [{'title': t.name, 'rate': t.amount / 100.0,
                                  'priceSet': money(line.price_tax)} for t in line.tax_ids][:1]}
            variant = Binding.for_record(self, line.product_id)
            if variant:
                item['variantId'] = variant.shopify_gid
            else:
                item.update({'title': line.name, 'sku': line.product_id.default_code or None})
            items.append(item)
        address = lambda p: {'firstName': (p.name or '').split(' ')[0], 'lastName': ' '.join((p.name or '').split(' ')[1:]),  # noqa: E731
                             'address1': p.street or '', 'city': p.city or '', 'zip': p.zip or '',
                             'countryCode': p.country_id.code or None}
        order_input = {'currency': currency, 'lineItems': items, 'shippingLines': shipping,
                       'financialStatus': 'PENDING', 'sourceName': 'odoo', 'note': order.name,
                       'billingAddress': address(order.partner_invoice_id),
                       'shippingAddress': address(order.partner_shipping_id)}
        if customer:
            order_input['customer'] = {'toAssociate': {'id': customer.shopify_gid}}
        elif partner.email:
            order_input['email'] = partner.email
        result = self._client().mutate(ORDER_CREATE, {'o': order_input}, 'orderCreate')['order']
        Binding.bind(self, order, result['id'], ref=result['name'], direction='export')
        order.with_context(shopify_from_store=True).write({'shopify_store_id': self.id,
                                                            'client_order_ref': order.client_order_ref or result['name']})
        for item in result['lineItems']['nodes']:
            product = Binding.find(self, 'product.product', (item.get('variant') or {}).get('id')) \
                if item.get('variant') else None
            line = lines.filtered(lambda l: not l.shopify_line_gid and (not product or l.product_id == product))[:1]
            if line:
                line.with_context(shopify_from_store=True).shopify_line_gid = item['id']
        order.message_post(body=_('Sent to Shopify as %s.', result['name']))
        return result

    # ------------------------------------------------------------- segments --
    def action_import_segments(self):
        self.ensure_one()
        log = self.with_company(self.company_id)._run('customer', self._import_segments)
        return self._log_notice(log, _('Customer segments imported'))

    def _import_segments(self):
        Binding = self.env['dotbd.shopify.binding']
        Category = self.env['res.partner.category']
        client = self._client()
        read = tagged = 0
        for segment in client.paginate(SEGMENTS_QUERY, ['segments']):
            read += 1
            name = _('Shopify: %s', segment['name'])
            category = Category.search([('name', '=', name)], limit=1) or Category.create({'name': name})
            for member in client.paginate(SEGMENT_MEMBERS, ['customerSegmentMembers'], {'segment': segment['id']}):
                customer_gid = make_gid('Customer', member['id'].rsplit('/', 1)[-1])
                partner = Binding.find(self, 'res.partner', customer_gid)
                if partner and category not in partner.category_id:
                    partner.category_id = [Command.link(category.id)]
                    tagged += 1
        return {'record_count': read, 'updated_count': tagged, 'message': _('%s contacts tagged', tagged)}

    # ------------------------------------------------------------------ B2B --
    def action_import_companies(self):
        self.ensure_one()
        log = self.with_company(self.company_id)._run('customer', self._import_companies)
        return self._log_notice(log, _('B2B companies imported'))

    def _import_companies(self, ids=None):
        client = self._client()
        nodes = (client.query(COMPANY_QUERY, {'id': cid})['company'] for cid in ids) if ids \
            else client.paginate(COMPANIES_QUERY, ['companies'])
        counters = {'record_count': 0, 'created_count': 0, 'updated_count': 0}
        for node in nodes:
            if node:
                counters['record_count'] += 1
                counters['%s_count' % self._import_company_record(node)] += 1
        return counters

    def _company_address_values(self, address):
        if not address:
            return {}
        return self._address_values({'address1': address.get('address1'), 'address2': address.get('address2'),
                                     'city': address.get('city'), 'zip': address.get('zip'),
                                     'countryCodeV2': address.get('countryCode'),
                                     'provinceCode': address.get('zoneCode'), 'phone': address.get('phone')})

    def _import_company_record(self, node):
        Binding = self.env['dotbd.shopify.binding']
        Partner = self.env['res.partner']
        company = Binding.find(self, 'res.partner', node['id'])
        locations = (node.get('locations') or {}).get('nodes') or []
        values = {'name': node['name'], 'customer_rank': 1, 'ref': node.get('externalId') or False}
        if locations:
            values.update(self._company_address_values(locations[0].get('billingAddress')))
        if not Partner._fields['is_company'].compute:
            values['is_company'] = True
        outcome = 'updated' if company else 'created'
        if company:
            company.write(values)
        else:
            company = Partner.search([('is_company', '=', True), ('name', '=ilike', node['name'])], limit=1)
            if company:
                company.write(values)
            else:
                company = Partner.create(values)
        Binding.bind(self, company, node['id'], ref=node['name'])
        for location in locations:
            delivery = Binding.find(self, 'res.partner', location['id'])
            loc_values = dict(self._company_address_values(location.get('shippingAddress')
                                                           or location.get('billingAddress')),
                              name=location['name'], parent_id=company.id, type='delivery')
            if delivery:
                delivery.write(loc_values)
            else:
                delivery = Partner.create(loc_values)
            Binding.bind(self, delivery, location['id'], ref=location['name'])
        for contact in (node.get('contacts') or {}).get('nodes') or []:
            customer_gid = (contact.get('customer') or {}).get('id')
            person = Binding.find(self, 'res.partner', customer_gid) if customer_gid else None
            if not person and customer_gid:
                self._import_customers(ids=[customer_gid])
                person = Binding.find(self, 'res.partner', customer_gid)
            if person and person.parent_id != company:
                person.parent_id = company
        return outcome

    def _order_values(self, node):
        values = super()._order_values(node)
        entity = node.get('purchasingEntity') or {}
        if values and self.b2b_mode and entity.get('company'):
            Binding = self.env['dotbd.shopify.binding']
            company = Binding.find(self, 'res.partner', entity['company']['id'])
            if not company:
                self._import_companies(ids=[entity['company']['id']])
                company = Binding.find(self, 'res.partner', entity['company']['id'])
            if company:
                location = Binding.find(self, 'res.partner', (entity.get('location') or {}).get('id')) \
                    if entity.get('location') else None
                values.update(partner_id=company.id, partner_invoice_id=company.id,
                              partner_shipping_id=(location or company).id)
        return values

    def _default_topics(self):
        return super()._default_topics() + ['ORDERS_EDITED', 'COMPANIES_CREATE', 'COMPANIES_UPDATE']


class ShopifyImportWizard(models.TransientModel):
    _name = 'dotbd.shopify.import.wizard'
    _description = 'Shopify Import by Date or ID'

    store_id = fields.Many2one('dotbd.shopify.store', required=True)
    what = fields.Selection([('order', 'Orders'), ('product', 'Products'), ('customer', 'Customers')],
                            default='order', required=True)
    mode = fields.Selection([('date', 'Date range'), ('ids', 'Shopify IDs')], default='date', required=True)
    date_field = fields.Selection([('created_at', 'Created'), ('updated_at', 'Last changed')], default='created_at',
                                  required=True, string='Date Of')
    date_from = fields.Date()
    date_to = fields.Date()
    shopify_ids = fields.Text(string='IDs', help="Numbers as the Shopify admin shows them (or GIDs), one per line "
                                                 "or comma-separated. Orders also by name, e.g. #1001.")

    def _query(self):
        parts = []
        if self.date_from:
            parts.append("%s:>='%s'" % (self.date_field, self.date_from.isoformat()))
        if self.date_to:
            parts.append("%s:<='%sT23:59:59'" % (self.date_field, self.date_to.isoformat()))
        return ' AND '.join(parts) or None

    def _gids(self):
        kind = {'order': 'Order', 'product': 'Product', 'customer': 'Customer'}[self.what]
        values = [v.strip() for v in (self.shopify_ids or '').replace(',', '\n').split('\n') if v.strip()]
        gids, names = [], []
        for value in values:
            if value.startswith('gid://'):
                gids.append(value)
            elif value.isdigit():
                gids.append(make_gid(kind, value))
            else:
                names.append(value)
        return gids, names

    def action_import(self):
        self.ensure_one()
        store = self.store_id.with_company(self.store_id.company_id).with_context(shopify_force_import=True)
        method = {'order': store._import_orders, 'product': store._import_products,
                  'customer': store._import_customers}[self.what]
        if self.mode == 'ids':
            gids, names = self._gids()
            if not gids and not names:
                raise UserError(_('Enter at least one ID.'))
            log = store._run(self.what, method, ids=gids) if gids else None
            if names:
                query = ' OR '.join('name:%s' % n for n in names)
                log = store._run(self.what, method, query=query)
        else:
            log = store._run(self.what, method, query=self._query())
        action = store._log_notice(log, _('Imported'))
        action['params']['next'] = {'type': 'ir.actions.act_window_close'}
        return action


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def action_shopify_export_customer(self):
        stores = self.env['dotbd.shopify.store'].search([('state', '=', 'connected')])
        if not stores:
            raise UserError(_('No connected Shopify store.'))
        for partner in self:
            for store in stores:
                store.with_company(store.company_id)._export_customer(partner)
        return stores[:1]._notify(_('Sent to Shopify'), _('%s contact(s) on Shopify.', len(self)), reload=False)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def action_shopify_export_order(self):
        stores = self.env['dotbd.shopify.store'].search([('state', '=', 'connected')])
        if not stores:
            raise UserError(_('No connected Shopify store.'))
        store = stores.filtered(lambda s: s.company_id == self.company_id)[:1] or stores[:1]
        for order in self:
            store.with_company(store.company_id)._export_order(order)
        return store._notify(_('Sent to Shopify'), _('%s order(s) on Shopify.', len(self)))


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._shopify_queue_edit()
        return lines

    def write(self, vals):
        result = super().write(vals)
        if 'product_uom_qty' in vals:
            self._shopify_queue_edit()
        return result

    def _shopify_queue_edit(self):
        if self.env.context.get('shopify_from_store'):
            return
        Binding = self.env['dotbd.shopify.binding'].sudo()
        for order in self.order_id.filtered(lambda o: o.state == 'sale' and o.shopify_store_id.edit_orders_on_shopify):
            if Binding.for_record(order.shopify_store_id, order):
                order.shopify_store_id._enqueue_outbound('order_edit', order.id, 'orders/edit')

