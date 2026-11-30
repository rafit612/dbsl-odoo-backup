# -*- coding: utf-8 -*-
"""Orders Shopify → Odoo, and cancel both ways.

* Lines: each Shopify line on the Odoo variant linked to its Shopify variant
  (the product is imported first if needed; a custom item without a product
  goes on the store's custom-item product). The unit price is what the
  customer really paid: the original price minus every discount Shopify
  allocated to the line (line discounts and order discounts alike), so no
  separate discount line is needed. Shipping lines go on the shipping product
  at their discounted price.
* Currency: the store's currency, or the customer's (``order_currency``).
* Filters: payment status, fulfilment status, test orders.
* State: confirmed, or cancelled when Shopify cancelled it. Statuses are
  followed on later imports.
* Totals: taxes are mapped by the accounting bridge; without it an order
  whose Odoo total differs from Shopify's is flagged and the store's
  responsible gets an activity, instead of a silently wrong total.
"""
from odoo import Command, _, fields, models
from odoo.tools import float_compare

from .shopify_store_customers import ADDRESS_FIELDS

MONEY = 'shopMoney { amount currencyCode } presentmentMoney { amount currencyCode }'
ORDER_FIELDS = """
  id legacyResourceId name createdAt processedAt updatedAt cancelledAt test sourceName
  email phone note tags displayFinancialStatus displayFulfillmentStatus currencyCode presentmentCurrencyCode
  taxesIncluded paymentGatewayNames discountCodes
  customer { id }
  purchasingEntity { ... on PurchasingCompany { company { id } location { id } } }
  billingAddress { %(addr)s } shippingAddress { %(addr)s }
  totalPriceSet { %(money)s } totalTaxSet { %(money)s } totalReceivedSet { %(money)s }
  refunds(first: 20) { id createdAt note totalRefundedSet { %(money)s }
    refundLineItems(first: 100) { nodes { quantity lineItem { id } subtotalSet { %(money)s } } }
    refundShippingLines(first: 10) { nodes { subtotalAmountSet { %(money)s } } } }
  lineItems(first: 250) { nodes { id name sku quantity currentQuantity
    variant { id } product { id }
    originalUnitPriceSet { %(money)s }
    discountAllocations { allocatedAmountSet { %(money)s } }
    taxLines { title rate priceSet { %(money)s } } } }
  fulfillments(first: 10) { id status createdAt trackingInfo { number company url } }
  returns(first: 10) { nodes { id name status returnLineItems(first: 50) { nodes {
    ... on ReturnLineItem { id quantity returnReasonNote fulfillmentLineItem { lineItem { id } } } } } } }
  shippingLines(first: 20) { nodes { id title code isRemoved
    discountedPriceSet { %(money)s }
    taxLines { title rate priceSet { %(money)s } } } }
""" % {'addr': ADDRESS_FIELDS, 'money': MONEY}
ORDERS_QUERY = """query($first: Int!, $after: String, $query: String) {
  orders(first: $first, after: $after, query: $query, sortKey: UPDATED_AT) {
    pageInfo { hasNextPage endCursor } nodes { %s } } }""" % ORDER_FIELDS
ORDER_QUERY = """query($id: ID!) { order(id: $id) { %s } }""" % ORDER_FIELDS
ORDER_CANCEL = """mutation($id: ID!, $reason: OrderCancelReason!, $note: String, $refund: Boolean) {
  orderCancel(orderId: $id, reason: $reason, restock: true, notifyCustomer: false, staffNote: $note,
              refundMethod: {originalPaymentMethodsRefund: $refund}) {
    job { id } orderCancelUserErrors { field message code } } }"""


class ShopifyStore(models.Model):
    _inherit = 'dotbd.shopify.store'

    import_test_orders = fields.Boolean(
        string='Import Test Orders',
        help="Orders placed with Shopify's test gateway (development stores, test mode).")

    def action_import_orders(self):
        self.ensure_one()
        store = self.with_company(self.company_id)
        return self._log_notice(store._run('order', store._import_orders), _('Orders imported'))

    def _order_search(self, since=None):
        parts = []
        if since:
            parts.append(self._search_filter(since))
        return ' AND '.join(parts) or None

    def _import_orders(self, since=None, ids=None, query=None):
        client = self._client()
        counters = {'record_count': 0, 'created_count': 0, 'updated_count': 0, 'skipped_count': 0}
        if ids:
            nodes = (client.query(ORDER_QUERY, {'id': oid})['order'] for oid in ids)
        else:
            nodes = client.paginate(ORDERS_QUERY, ['orders'], {'query': query or self._order_search(since)}, page_size=25)
        for node in nodes:
            if not node:
                continue
            counters['record_count'] += 1
            outcome = self._import_safely(self._import_order_record, node) or 'skipped'
            counters['%s_count' % outcome] += 1
        return counters

    def _job_import_order(self, order_gid):
        return self._import_orders(ids=[order_gid])

    # ------------------------------------------------------------- filters --
    @staticmethod
    def _csv_set(value):
        return {v.strip().upper() for v in (value or '').split(',') if v.strip()}

    def _order_wanted(self, node):
        if node.get('test') and not self.import_test_orders:
            return False
        financial = self._csv_set(self.order_financial_status)
        if financial and (node.get('displayFinancialStatus') or '') not in financial:
            return False
        fulfillment = self._csv_set(self.order_fulfillment_status)
        if fulfillment and (node.get('displayFulfillmentStatus') or '') not in fulfillment:
            return False
        return True

    # -------------------------------------------------------------- import --
    def _import_order_record(self, node):
        self = self.with_context(shopify_from_store=True)
        Binding = self.env['dotbd.shopify.binding']
        order = Binding.find(self, 'sale.order', node['id'])
        if order:
            self._order_updated(order, node)
            return 'updated'
        if node.get('cancelledAt') or not self._order_wanted(node):
            return 'skipped'
        values = self._order_values(node)
        if not values:
            return 'skipped'
        order = self.env['sale.order'].create(values)
        Binding.bind(self, order, node['id'], ref=node.get('name'),
                     updated_at=self._parse_datetime(node.get('updatedAt')))
        self._order_created(order, node)
        order.action_confirm()
        self._check_order_total(order, node)
        order.message_post(body=_('Received from Shopify store %(store)s as %(name)s.',
                                  store=self.name, name=node.get('name')))
        return 'created'

    def _order_created(self, order, node):
        """Hook for bridges (taxes, payments, warehouse)."""

    def _order_updated(self, order, node):
        values = {'shopify_financial_status': node.get('displayFinancialStatus'),
                  'shopify_fulfillment_status': node.get('displayFulfillmentStatus')}
        order.write({k: v for k, v in values.items() if order[k] != v})
        if node.get('cancelledAt') and order.state != 'cancel':
            order.with_context(disable_cancel_warning=True).action_cancel()
            order.message_post(body=_('Cancelled on Shopify.'))

    def _money(self, money_set):
        key = 'presentmentMoney' if self.order_currency == 'presentment' else 'shopMoney'
        return self._to_float(((money_set or {}).get(key) or {}).get('amount'))

    def _order_currency_code(self, node):
        return node.get('presentmentCurrencyCode') if self.order_currency == 'presentment' \
            else node.get('currencyCode')

    def _order_values(self, node):
        partner = self._order_partner(node)
        if not partner:
            return None
        values = {
            'partner_id': partner.id,
            'partner_invoice_id': partner.id,
            'partner_shipping_id': self._order_shipping_partner(partner, node).id,
            'company_id': self.company_id.id,
            'client_order_ref': node.get('name'),
            'origin': _('Shopify %s', node.get('name')),
            'date_order': self._parse_datetime(node.get('processedAt') or node.get('createdAt')),
            'shopify_store_id': self.id,
            'shopify_financial_status': node.get('displayFinancialStatus'),
            'shopify_fulfillment_status': node.get('displayFulfillmentStatus'),
            'shopify_gateway': ', '.join(node.get('paymentGatewayNames') or []) or False,
            # An order made by an app reports the app's id as its source.
            'shopify_source': ('app' if (node.get('sourceName') or '').isdigit() else node.get('sourceName')) or False,
            'shopify_discount_codes': ', '.join(node.get('discountCodes') or []) or False,
            'note': node.get('note') or False,
            'order_line': [Command.create(v) for v in self._order_line_values(node)],
        }
        pricelist = self._order_pricelist(node)
        if pricelist:
            values['pricelist_id'] = pricelist.id
        return values

    def _order_pricelist(self, node):
        """The order's currency comes from its pricelist (sale.order's
        currency_id is computed from it): the store pricelist when its
        currency matches, else any pricelist in the order's currency."""
        code = self._order_currency_code(node)
        if self.pricelist_id and self.pricelist_id.currency_id.name == code:
            return self.pricelist_id
        Pricelist = self.env['product.pricelist']
        pricelist = Pricelist.search([('currency_id.name', '=', code), '|', ('company_id', '=', False),
                                      ('company_id', '=', self.company_id.id)], limit=1)
        if pricelist or not code:
            return pricelist or self.pricelist_id
        # No pricelist in the order's currency: without one the order would
        # carry Shopify's amounts in the wrong currency. Make one.
        currency = self.env['res.currency'].with_context(active_test=False).search([('name', '=', code)], limit=1)
        if not currency:
            return self.pricelist_id
        if not currency.active:
            currency.sudo().active = True
        return Pricelist.sudo().create({'name': _('Shopify %s', code), 'currency_id': currency.id,
                                        'company_id': self.company_id.id})

    def _order_partner(self, node):
        Binding = self.env['dotbd.shopify.binding']
        customer_gid = (node.get('customer') or {}).get('id')
        if customer_gid:
            partner = Binding.find(self, 'res.partner', customer_gid)
            if not partner:
                self._import_customers(ids=[customer_gid])
                partner = Binding.find(self, 'res.partner', customer_gid)
            if partner:
                return partner
        email, billing = node.get('email'), node.get('billingAddress') or node.get('shippingAddress') or {}
        partner = self._match_partner(email, node.get('phone'))
        if partner:
            return partner
        name = ' '.join(p for p in (billing.get('firstName'), billing.get('lastName')) if p) \
            or email or _('Shopify customer %s', node.get('name'))
        values = {'name': name, 'email': email or False, 'customer_rank': 1}
        values.update(self._address_values(billing))
        return self.env['res.partner'].create(values)

    def _order_shipping_partner(self, partner, node):
        address = node.get('shippingAddress')
        if not address:
            return partner
        values = self._address_values(address)
        if all(partner[k] == (v or False) if k not in ('country_id', 'state_id') else partner[k].id == v
               for k, v in values.items() if k != 'phone'):
            return partner
        name = ' '.join(p for p in (address.get('firstName'), address.get('lastName')) if p) or partner.name
        existing = partner.child_ids.filtered(lambda c: c.type == 'delivery' and c.name == name
                                              and c.street == values.get('street') and c.zip == values.get('zip'))
        if existing:
            return existing[:1]
        return self.env['res.partner'].create(dict(values, parent_id=partner.id, type='delivery', name=name))

    def _order_line_values(self, node):
        lines = []
        for item in (node.get('lineItems') or {}).get('nodes') or []:
            quantity = item.get('currentQuantity') if item.get('currentQuantity') is not None else item['quantity']
            if not quantity:
                continue
            product = self._line_product(item)
            total = self._money(item.get('originalUnitPriceSet')) * item['quantity'] - sum(
                self._money(d.get('allocatedAmountSet')) for d in item.get('discountAllocations') or [])
            values = {'product_id': product.id, 'name': item.get('name') or product.display_name,
                      'product_uom_qty': quantity, 'price_unit': round(total / item['quantity'], 6),
                      'tax_ids': [Command.clear()], 'shopify_line_gid': item['id']}
            lines.append(self._line_values_hook(values, item))
        for shipping in (node.get('shippingLines') or {}).get('nodes') or []:
            if shipping.get('isRemoved') or not self.shipping_product_id:
                continue
            values = {'product_id': self.shipping_product_id.id, 'name': shipping.get('title') or _('Shipping'),
                      'product_uom_qty': 1, 'price_unit': self._money(shipping.get('discountedPriceSet')),
                      'tax_ids': [Command.clear()], 'shopify_line_gid': shipping['id']}
            lines.append(self._line_values_hook(values, shipping))
        return lines

    def _line_values_hook(self, values, item):
        """Bridges add taxes, analytic, … here."""
        return values

    def _line_product(self, item):
        Binding = self.env['dotbd.shopify.binding']
        variant_gid = (item.get('variant') or {}).get('id')
        product = Binding.find(self, 'product.product', variant_gid) if variant_gid else None
        if not product and (item.get('product') or {}).get('id'):
            self.with_context(shopify_force_import=True)._import_products(ids=[item['product']['id']])
            product = Binding.find(self, 'product.product', variant_gid) if variant_gid else None
        if not product:
            product = self.env.ref('dotbd_shopify_connector.product_shopify_custom_item')
        return product

    def _check_order_total(self, order, node):
        shop_total = self._money(node.get('totalPriceSet'))
        mismatch = float_compare(order.amount_total, shop_total,
                                 precision_rounding=order.currency_id.rounding) != 0
        order.shopify_total_mismatch = mismatch
        if mismatch:
            order.message_post(body=_('Total differs from Shopify: %(odoo)s in Odoo, %(shop)s on Shopify.',
                                      odoo=order.currency_id.format(order.amount_total),
                                      shop=order.currency_id.format(shop_total)))
            order.activity_schedule('mail.mail_activity_data_todo',
                                    user_id=(self.responsible_user_id or self.env.user).id,
                                    summary=_('Shopify total mismatch: %s', order.name))

    # --------------------------------------------------------- cancel → Shopify --
    def _job_cancel_order(self, order_id):
        order = self.env['sale.order'].browse(int(order_id)).exists()
        binding = self.env['dotbd.shopify.binding'].for_record(self, order) if order else None
        if not binding:
            return None
        return self._client().mutate(ORDER_CANCEL, {
            'id': binding.shopify_gid, 'reason': 'OTHER', 'refund': bool(self.cancel_refunds_payment),
            'note': _('Cancelled in Odoo (%s).', order.name)}, 'orderCancel')
