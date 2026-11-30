"""Live check of upsell / cross-sell offers and net profit by shop against the
real shop (:8090) and Odoo 19 (:8080). Start from snapshot before16 and
restore it afterwards."""
import json
import secrets
import sys
import urllib.request
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec')
from rpc_helpers import kw, sql, wp, wait_until  # noqa: E402

results = []


def check(name, ok, detail=''):
    results.append((name, bool(ok)))
    print('%s %-50s %s' % ('PASS' if ok else 'FAIL', name, detail), flush=True)


def tmpl(sku):
    return int(sql("select product_tmpl_id from product_product where default_code='%s'" % sku))


def wc_id(sku):
    return wp('echo wc_get_product_id_by_sku("%s");' % sku)


def offers(sku):
    return wp('$p=wc_get_product(wc_get_product_id_by_sku("%s")); echo implode(",", $p->get_upsell_ids()), "|", '
              'implode(",", $p->get_cross_sell_ids());' % sku)


MUG, BOT, GIFT, TOTE = tmpl('MUG-001'), tmpl('BOT-001'), tmpl('GIFT-001'), tmpl('TOTE-001')

# 1. Odoo -> shop
kw('product.template', 'write', [[MUG], {'ecommerce_upsell_ids': [(6, 0, [GIFT])], 'ecommerce_cross_sell_ids': [(6, 0, [BOT])]}])
want = '%s|%s' % (wc_id('GIFT-001'), wc_id('BOT-001'))
try:
    wait_until(lambda: offers('MUG-001') == want, timeout=180)
    check('Offers set in Odoo reach the shop', True, want)
except TimeoutError:
    check('Offers set in Odoo reach the shop', False, offers('MUG-001'))

# 2. the shop shows them
html = urllib.request.urlopen('http://localhost:8090/product/ceramic-coffee-mug/').read().decode()
check('Product page shows the upsell', 'dbsl-upsells' in html and 'Coffee Gift Box' in html)

# 3. shop -> Odoo
wp('$p=wc_get_product(%s); $p->set_upsell_ids(array(%s)); $p->save();' % (wc_id('BOT-001'), wc_id('TOTE-001')))
try:
    wait_until(lambda: sql("select count(*) from dotbd_ecommerce_upsell_rel where template_id=%s and offer_id=%s"
                           % (BOT, TOTE)) == '1', timeout=180)
    check('Offer set in WordPress comes into Odoo', True)
except TimeoutError:
    check('Offer set in WordPress comes into Odoo', False)


# 4. an order with offer items
def order(items, payment='cod'):
    billing = {'first_name': 'Dry', 'last_name': 'Run', 'email': 'dry.%s@example.com' % secrets.token_hex(2),
               'country': 'US', 'state': 'CA', 'city': 'Oakland', 'address_1': '1 Main St', 'postcode': '94601'}
    adds = ''.join('$o->add_product(wc_get_product(wc_get_product_id_by_sku("%s")),%s);' % i for i in items)
    return wp('''$o=wc_create_order(); %s
$o->set_address(json_decode('%s', true),"billing"); $o->set_address(json_decode('%s', true),"shipping");
$o->set_payment_method("%s"); $o->calculate_totals(); $o->save();
%s echo $o->get_id();''' % (adds, json.dumps(billing), json.dumps(billing), payment,
                             '$o->payment_complete();' if payment == 'dbsl_online' else '$o->update_status("processing");')).splitlines()[-1]


ref = order([('MUG-001', 1), ('GIFT-001', 1), ('BOT-001', 1)])
so, _ = wait_until(lambda: sql("select id from sale_order where client_order_ref='%s'" % ref), timeout=240)
marks = sql("select pp.default_code||'='||coalesce(l.ecommerce_offer_type,'-') from sale_order_line l "
            "join product_product pp on pp.id=l.product_id where l.order_id=%s order by l.id" % so).split()
check('Order lines marked upsell / cross-sell', 'GIFT-001=upsell' in marks and 'BOT-001=cross_sell' in marks
      and 'MUG-001=-' in marks, ' '.join(marks))
n = kw('sale.report', 'search_count', [[('ecommerce_offer_type', '!=', False), ('order_reference', '=', 'sale.order,%s' % so)]])
check('Upsell & Cross-sell Sales report', n == 2, '%s rows' % n)

# 5. net profit: costs per order
exp = int(sql("select id from account_account where code_store->>'1'='620000'"))
accrued = int(sql("select id from account_account where code_store->>'1'='211100'"))
kw('dotbd.ecommerce.cost.rule', 'create', [[
    {'backend_id': 1, 'name': 'Online fee', 'cost_type': 'gateway', 'woo_gateway_id': 'dbsl_online',
     'percent': 2.9, 'fixed_amount': 0.3, 'account_id': exp},
    {'backend_id': 1, 'name': 'Courier', 'cost_type': 'shipping', 'fixed_amount': 5,
     'account_id': exp, 'counterpart_account_id': accrued}]])
ref2 = order([('BOT-001', 2)], payment='dbsl_online')
so2, _ = wait_until(lambda: sql("select id from sale_order where client_order_ref='%s' and ecommerce_cost_move_id is not null" % ref2), timeout=240)
total = float(wp('echo wc_get_order(%s)->get_total();' % ref2))
lines = sql("select aml.name||'='||aml.debit from account_move_line aml join sale_order s on s.ecommerce_cost_move_id=aml.move_id "
            "where s.id=%s and aml.debit>0 order by aml.id" % so2)
fee = round(total * 0.029 + 0.3, 2)
check('Costs posted for a paid online order', ('=%s' % fee) in lines and '=5.00' in lines, lines.replace('\n', ' | '))
analytic = sql("select count(*) from account_analytic_line al join account_move_line aml on aml.id=al.move_line_id "
               "join sale_order s on s.ecommerce_cost_move_id=aml.move_id where s.id=%s" % so2)
check('Costs on the shop analytic account', analytic == '2', analytic)
paid = sql("select payment_state from account_move where invoice_origin=(select name from sale_order where id=%s) and move_type='out_invoice'" % so2)
check('Order invoiced and paid', paid in ('paid', 'in_payment'), paid)

# 6. the report
summary = {}
for r in kw('dotbd.ecommerce.profit.report', 'search_read', [[('backend_id', '=', 1)]], fields=['category', 'amount']):
    summary[r['category']] = round(summary.get(r['category'], 0) + r['amount'], 2)
check('Net Profit by Shop report', summary.get('1_revenue', 0) > 0 and summary.get('3_cost', 0) < 0, json.dumps(summary))

# 7. cancel reverses the costs
ref3 = order([('MUG-001', 1)])
so3, _ = wait_until(lambda: sql("select id from sale_order where client_order_ref='%s' and ecommerce_cost_move_id is not null" % ref3), timeout=240)
kw('sale.order', 'action_cancel', [[int(so3)]], context={'disable_cancel_warning': True})
rev = sql("select count(*) from account_move m join sale_order s on m.reversed_entry_id=s.ecommerce_cost_move_id where s.id=%s" % so3)
check('Cancel reverses the costs', rev == '1', rev)

print('\n%s/%s passed' % (sum(ok for _, ok in results), len(results)))
