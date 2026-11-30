"""Dry run of the new order/customer/inventory/others features against the live shop."""
import json, sys, time
sys.path.insert(0, '/home/odoo-dbsl/Downloads/odoo/wordpress_connector_map/rec')
from rpc_helpers import kw, sql, wp, wait_until  # noqa: E402

B = 1
print('taxes   ', kw('dotbd.ecommerce.backend', 'action_load_shop_taxes', [[B]])['params']['message'])
print('gateways', kw('dotbd.ecommerce.backend', 'action_load_payment_gateways', [[B]])['params']['message'])
print('shipping', kw('dotbd.ecommerce.backend', 'action_load_shipping_methods', [[B]])['params']['message'])
carrier = kw('delivery.carrier', 'search', [[('name', '=', 'Standard Delivery')]])[0]
maps = kw('dotbd.ecommerce.shipping.map', 'search_read', [[('backend_id', '=', B)]], fields=['zone_name', 'title', 'woo_method_id'])
print('  shipping lines:', [(m['zone_name'], m['title']) for m in maps])
kw('dotbd.ecommerce.shipping.map', 'write', [[m['id'] for m in maps], {'carrier_id': carrier}])
fid = kw('ir.model.fields', 'search', [[('model', '=', 'sale.order'), ('name', '=', 'note')]])[0]
kw('dotbd.ecommerce.meta.map', 'create', [{'backend_id': B, 'applies_to': 'order', 'meta_key': '_gift_message', 'field_id': fid, 'direction': 'import'}])
pl = kw('product.pricelist', 'search', [[('name', '=', 'Wholesale')]])[0]
kw('dotbd.ecommerce.role.pricelist', 'create', [{'backend_id': B, 'role': 'wholesale_customer', 'pricelist_id': pl}])

# order with gift message, shipping, taxes
oid = wp('''$o=wc_create_order(); $o->add_product(wc_get_product(wc_get_product_id_by_sku("MUG-001")),1);
$a=["first_name"=>"Lena","last_name"=>"Park","email"=>"lena.dry@example.com","country"=>"US","state"=>"CA","city"=>"Oakland","address_1"=>"1 Bill Rd","postcode"=>"94601"];
$o->set_address($a,"billing"); $s=$a; $s["address_1"]="7 Gift Lane"; $o->set_address($s,"shipping");
$sh=new WC_Order_Item_Shipping(); $sh->set_method_title("Flat rate"); $sh->set_method_id("flat_rate"); $sh->set_instance_id("1"); $sh->set_total(5); $o->add_item($sh);
$o->set_customer_note("Leave at the door"); $o->update_meta_data("_gift_message","Happy birthday Mia!");
$o->set_payment_method("bacs"); $o->set_payment_method_title("Direct bank transfer");
$o->calculate_totals(); $o->save(); $o->update_status("processing"); echo $o->get_id();''').splitlines()[-1]
so, _ = wait_until(lambda: sql("select id from sale_order where client_order_ref='%s' and ecommerce_backend_id=1" % oid), timeout=90)
r = kw('sale.order', 'read', [[int(so)], ['partner_shipping_id', 'carrier_id', 'ecommerce_customer_note', 'ecommerce_payment_method', 'ecommerce_shop_status', 'note', 'amount_tax', 'amount_total']])[0]
print('order   ', json.dumps(r)[:600])
# ship it: validate delivery with tracking
pick = kw('stock.picking', 'search', [[('origin', '=', kw('sale.order', 'read', [[int(so)], ['name']])[0]['name'])]])
kw('stock.picking', 'write', [pick, {'carrier_tracking_ref': 'TRK-777'}])
for p in pick:
    for mv in kw('stock.move', 'search_read', [[('picking_id', '=', p)]], fields=['product_uom_qty']):
        kw('stock.move', 'write', [[mv['id']], {'quantity': mv['product_uom_qty']}])
res = kw('stock.picking', 'button_validate', [pick])
wait_until(lambda: wp('echo wc_get_order(%s)->get_status();' % oid) == 'completed', timeout=120)
print('shipped  shop status:', wp('echo wc_get_order(%s)->get_status();' % oid), '| notes:',
      wp('foreach (wc_get_order_notes(["order_id"=>%s]) as $n) echo ($n->customer_note?"[customer] ":"")."".$n->content." || ";' % oid)[:400])
# cancel another order from Odoo
oid2 = wp('''$o=wc_create_order(); $o->add_product(wc_get_product(wc_get_product_id_by_sku("MUG-001")),1);
$o->set_address(["first_name"=>"Cancel","last_name"=>"Me","email"=>"cancel.dry@example.com","country"=>"US"],"billing");
$o->set_payment_method("cod"); $o->calculate_totals(); $o->save(); $o->update_status("processing"); echo $o->get_id();''').splitlines()[-1]
so2, _ = wait_until(lambda: sql("select id from sale_order where client_order_ref='%s' and ecommerce_backend_id=1" % oid2), timeout=90)
kw('sale.order', 'action_cancel', [[int(so2)]])
wait_until(lambda: wp('echo wc_get_order(%s)->get_status();' % oid2) == 'cancelled', timeout=120)
print('cancel   shop status:', wp('echo wc_get_order(%s)->get_status();' % oid2))
# wholesale customer
uid = wp('''$id=wc_create_new_customer("ws.dry@example.com","wsdry","Pass#12345"); $u=new WP_User($id); $u->set_role("wholesale_customer");
update_user_meta($id,"first_name","Wanda"); update_user_meta($id,"last_name","Store"); update_user_meta($id,"billing_state","CA"); update_user_meta($id,"billing_country","US"); echo $id;''').splitlines()[-1]
pid, _ = wait_until(lambda: sql("select res_id from dotbd_ecommerce_binding where model_name='res.partner' and external_id='%s' and backend_id=1" % uid), timeout=120)
print('customer', kw('res.partner', 'read', [[int(pid)], ['name', 'ecommerce_role', 'property_product_pricelist', 'state_id']])[0])
