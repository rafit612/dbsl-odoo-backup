#!/bin/bash
# Copy the WooCommerce connector modules from the Odoo 19 tree to the Odoo 20
# tree, then re-apply what differs in Odoo 20. Manifests (versions, data
# lists), security (ir.access.csv) and migrations stay as they are in 20.
set -e
cd /home/odoo-dbsl/Downloads/odoo
A=odoo_19.0.20260626/custom_addons; B=odoo_20.0.20260920/custom_addons
for m in dotbd_ecommerce_connector dotbd_ecommerce_stock dotbd_ecommerce_account dotbd_ecommerce_loyalty; do
  rsync -a --exclude __pycache__ --exclude __manifest__.py --exclude 'security/' --exclude 'migrations/' \
        --exclude 'doc/' $A/$m/ $B/$m/
done
python3 - <<'PY'
B='odoo_20.0.20260920/custom_addons'
p=B+'/dotbd_ecommerce_connector/models/ecommerce_backend.py'; s=open(p).read()
s=s.replace("default=lambda self: self.env['ir.config_parameter'].sudo().get_param('web.base.url'),",
            "# Odoo 20 replaced get_param/set_param with typed getters.\n        default=lambda self: self.env['ir.config_parameter'].sudo().get_str('web.base.url'),")
s=s.replace("get_param('database.secret')", "get_str('database.secret')")
old="            'company_type': 'company' if billing.get('company') else 'person',\n"
if old in s:
    s=s.replace(old, "            # Odoo 20 removed res.partner.company_type: is_company is computed.\n")
assert '.get_param(' not in s and "'company_type'" not in s
open(p,'w').write(s)
for f in ['views/ecommerce_backend_views.xml','views/ecommerce_binding_views.xml','views/product_views.xml','views/res_partner_views.xml']:
    p=B+'/dotbd_ecommerce_connector/'+f; s=open(p).read()
    for a,b in [('fa-exchange','swap_horiz'),('fa-list-alt','list_alt'),('fa-bolt','flash_on'),
                ('fa-shopping-cart','shopping_cart'),('fa-arrow-right','arrow_forward')]:
        s=s.replace('icon="%s"'%a,'icon="%s"'%b)
    assert 'icon="fa-' not in s, f
    open(p,'w').write(s)
PY
echo "ported"
