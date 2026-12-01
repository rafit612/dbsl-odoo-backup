#!/bin/bash
# Copy the WooCommerce connector modules from the Odoo 19 tree to the Odoo 20
# tree, then re-apply what differs in Odoo 20. Manifests (versions, data
# lists), security (ir.access.csv) and migrations stay as they are in 20.
set -e
cd /home/odoo-dbsl/Downloads/odoo
A=odoo_19.0.20260626/custom_addons; B=odoo_20.0.20260920/custom_addons
# Since 2026-12-01 the stock / account / loyalty / delivery / mrp add-ons live inside the connector
# (shopify_connector_map/merge_addons.py); its access CSVs sit in security/<part>/ in both trees.
for m in dotbd_wordpress_connector; do
  if [ ! -d $B/$m ]; then          # a module new in 19: take it whole, fix below
    rsync -a --exclude __pycache__ $A/$m/ $B/$m/
    sed -i -E "s/'version': '19\.0\./'version': '20.0./" $B/$m/__manifest__.py
  fi
  rsync -a --exclude __pycache__ --exclude __manifest__.py --exclude 'security/' --exclude 'migrations/' \
        --exclude 'doc/' $A/$m/ $B/$m/
done
python3 - <<'PY'
B='odoo_20.0.20260920/custom_addons'
p=B+'/dotbd_wordpress_connector/models/ecommerce_backend.py'; s=open(p).read()
s=s.replace("default=lambda self: self.env['ir.config_parameter'].sudo().get_param('web.base.url'),",
            "# Odoo 20 replaced get_param/set_param with typed getters.\n        default=lambda self: self.env['ir.config_parameter'].sudo().get_str('web.base.url'),")
s=s.replace("get_param('database.secret')", "get_str('database.secret')")
old="            'company_type': 'company' if billing.get('company') else 'person',\n"
if old in s:
    s=s.replace(old, "            # Odoo 20 removed res.partner.company_type: is_company is computed.\n")
assert '.get_param(' not in s and "'company_type'" not in s
open(p,'w').write(s)
# Odoo 20 builds sale.report from _select_dict / _groupby_list (SQL objects).
open(B+'/dotbd_wordpress_connector/models/sale_report.py','w').write('''# -*- coding: utf-8 -*-
"""Sales Analysis by shop: the shop an order came from, and whether a line
was bought from an upsell / cross-sell offer, as report dimensions."""
from odoo import fields, models


class SaleReport(models.Model):
    _inherit = 'sale.report'

    ecommerce_backend_id = fields.Many2one('dotbd.ecommerce.backend', string='Shop', readonly=True)
    ecommerce_offer_type = fields.Selection(
        [('upsell', 'Upsell'), ('cross_sell', 'Cross-sell')], string='Shop Offer', readonly=True)

    def _select_dict(self, table):
        res = super()._select_dict(table)
        res['ecommerce_backend_id'] = table.order_id.ecommerce_backend_id
        res['ecommerce_offer_type'] = table.ecommerce_offer_type
        return res

    def _groupby_list(self, table):
        return super()._groupby_list(table) + [table.order_id.ecommerce_backend_id, table.ecommerce_offer_type]
''')
import glob
for p in glob.glob(B+'/dotbd_wordpress_*/views/*.xml') + glob.glob(B+'/dotbd_wordpress_*/wizard/*.xml'):
    s=open(p).read()
    for a,b in [('fa-exchange','swap_horiz'),('fa-list-alt','list_alt'),('fa-bolt','flash_on'),
                ('fa-shopping-cart','shopping_cart'),('fa-arrow-right','arrow_forward'),('fa-download','download'),('fa-bar-chart','bar_chart'),
                ('fa-line-chart','show_chart'),('fa-plus','add')]:
        s=s.replace('icon="%s"'%a,'icon="%s"'%b)
    assert 'icon="fa-' not in s, p
    open(p,'w').write(s)
PY
echo "ported"
