"""Live check of the Shopify accounting bridge: tax mapping, gateway workflow
(invoice + payment), refund Shopify -> Odoo, credit note Odoo -> Shopify,
profit report."""
import secrets
import time

from rpc import kw, sql
from shopq import q

results = []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print('%s %-50s %s' % ('PASS' if ok else 'FAIL', name, detail), flush=True)


def wait(fn, timeout=150):
    t0 = time.time()
    while time.time() - t0 < timeout:
        value = fn()
        if value:
            return value
        time.sleep(2)
    return None


def gql(query, variables=None):
    r = q(query, variables)
    if r.get('errors'):
        raise RuntimeError(r['errors'])
    return r['data']


# Demo admin: an accountant with analytic accounting.
groups = [int(sql("select res_id from ir_model_data where module='%s' and name='%s'" % g)) for g in (
    ('analytic', 'group_analytic_accounting'), ('account', 'group_account_readonly'))]
kw('res.users', 'write', [[2], {'group_ids': [(4, g) for g in groups]}])
bank = kw('account.journal', 'search', [[('type', '=', 'bank')]], limit=1)[0]
plan = kw('account.analytic.plan', 'search', [[('name', '=', 'Shopify Stores')]]) or [
    kw('account.analytic.plan', 'create', [{'name': 'Shopify Stores'}])]
analytic = kw('account.analytic.account', 'search', [[('name', '=', 'DBSL Shopify Test')]]) or [
    kw('account.analytic.account', 'create', [{'name': 'DBSL Shopify Test', 'plan_id': plan[0]}])]
kw('dotbd.shopify.store', 'write', [[1], {'analytic_account_id': analytic[0]}])
if not kw('dotbd.shopify.payment.map', 'search', [[('gateway', '=', 'bogus')]]):
    kw('dotbd.shopify.payment.map', 'create', [{'store_id': 1, 'gateway': 'bogus', 'policy': 'paid', 'journal_id': bank}])

variant = sql("select b.shopify_gid from dotbd_shopify_binding b join product_product p on p.id=b.res_id "
              "join product_template t on t.id=p.product_tmpl_id where b.model_name='product.product' "
              "and t.name->>'en_US'='The Collection Snowboard: Liquid' limit 1")


def shop_order(price=100.0):
    tax = round(price * 0.09, 2)
    total = price + tax
    sgd = lambda a: {'shopMoney': {'amount': a, 'currencyCode': 'SGD'}}  # noqa: E731
    return gql('''mutation($o: OrderCreateOrderInput!) { orderCreate(order: $o, options: {sendReceipt: false}) {
      order { id name totalPriceSet { shopMoney { amount } } lineItems(first: 1) { nodes { id } } } userErrors { message } } }''', {'o': {
        'email': 'acc.%s@example.com' % secrets.token_hex(2), 'test': True, 'financialStatus': 'PAID',
        'currency': 'SGD', 'taxesIncluded': False,
        'lineItems': [{'variantId': variant, 'quantity': 1, 'priceSet': sgd(price),
                       'taxLines': [{'title': 'GST', 'rate': 0.09, 'priceSet': sgd(tax)}]}],
        'transactions': [{'kind': 'SALE', 'status': 'SUCCESS', 'gateway': 'bogus', 'amountSet': sgd(total)}],
        'billingAddress': {'firstName': 'Acc', 'lastName': 'Test', 'address1': '5 Orchard Rd', 'city': 'Singapore',
                           'zip': '238826', 'countryCode': 'SG'}}})['orderCreate']['order']


# 1. tax + gateway workflow
order = shop_order()
so = int(wait(lambda: sql("select id from sale_order where client_order_ref='%s'" % order['name'])) or 0)
row = kw('sale.order', 'read', [[so], ['amount_total', 'shopify_total_mismatch', 'currency_id', 'invoice_ids']])[0]
taxes = sql("select string_agg(t.name->>'en_US', ',') from account_tax t join account_tax_sale_order_line_rel r "
            "on r.account_tax_id=t.id join sale_order_line l on l.id=r.sale_order_line_id where l.order_id=%s" % so)
check('Shopify GST 9% mapped to an Odoo tax, total matches',
      not row['shopify_total_mismatch'] and float(order['totalPriceSet']['shopMoney']['amount']) == row['amount_total'],
      '%s | %s %s' % (taxes, row['amount_total'], row['currency_id'][1]))
inv = wait(lambda: sql("select name||' '||payment_state from account_move where invoice_origin=(select name from sale_order where id=%s) "
                       "and move_type='out_invoice' and payment_state in ('paid','in_payment')" % so))
check('Paid on Shopify -> invoice posted and paid in Odoo', inv, inv)

# 2. refund on Shopify -> credit note in Odoo
line_gid = order['lineItems']['nodes'][0]['id']
gql('''mutation($i: RefundInput!, $k: String!) { refundCreate(input: $i) @idempotent(key: $k) { userErrors { message } } }''', {'k': secrets.token_hex(8), 'i': {
    'orderId': order['id'], 'note': 'Damaged in transit', 'notify': False,
    'refundLineItems': [{'lineItemId': line_gid, 'quantity': 1, 'restockType': 'NO_RESTOCK'}],
    'transactions': [{'orderId': order['id'], 'kind': 'REFUND', 'gateway': 'bogus', 'amount': '109.00'}]}})
credit = wait(lambda: sql("select name||' '||amount_total||' '||state from account_move where move_type='out_refund' "
                          "and invoice_origin=(select name from sale_order where id=%s)" % so))
check('Refund on Shopify -> credit note in Odoo', credit, credit)

# 3. credit note made in Odoo -> refund recorded on Shopify
order2 = shop_order(50.0)
so2 = int(wait(lambda: sql("select id from sale_order where client_order_ref='%s'" % order2['name'])) or 0)
inv2 = int(wait(lambda: sql("select id from account_move where invoice_origin=(select name from sale_order where id=%s) "
                            "and move_type='out_invoice' and state='posted'" % so2)) or 0)
wiz = kw('account.move.reversal', 'create', [{'reason': 'Goodwill', 'journal_id': kw('account.move', 'read', [[inv2], ['journal_id']])[0]['journal_id'][0]}],
         context={'active_model': 'account.move', 'active_ids': [inv2]})
res = kw('account.move.reversal', 'refund_moves', [[wiz]], context={'active_model': 'account.move', 'active_ids': [inv2]})
kw('account.move', 'action_post', [[res['res_id']]])
refunded = wait(lambda: gql('query($id: ID!) { order(id: $id) { refunds(first: 3) { id note } } }',
                            {'id': order2['id']})['order']['refunds'])
check('Credit note in Odoo -> refund on Shopify', refunded, str(refunded))

# 4. profit report
rows = kw('dotbd.shopify.profit.report', 'search_read', [[('store_id', '=', 1)]], fields=['category', 'channel', 'amount'])
summary = {}
for r in rows:
    summary[r['category']] = round(summary.get(r['category'], 0) + r['amount'], 2)
check('Net Profit by Store & Channel', rows, '%s, channels %s' % (summary, sorted({r['channel'] for r in rows})))

print('\n%s/%s passed' % (sum(results), len(results)))
