"""The Online Shops Hub module is now part of the WooCommerce and Shopify connectors."""


def migrate(cr, version):
    cr.execute("SELECT 1 FROM ir_module_module WHERE name = 'dotbd_ecommerce_hub' "
               "AND state IN ('installed', 'to upgrade', 'to remove')")
    if not cr.fetchone():
        return
    cr.execute("""DELETE FROM ir_ui_view WHERE id IN (SELECT res_id FROM ir_model_data
                  WHERE module = 'dotbd_ecommerce_hub' AND model = 'ir.ui.view')""")
    cr.execute("DELETE FROM ir_model WHERE model = 'dotbd.ecommerce.hub.relay'")
    cr.execute("DELETE FROM ir_model_data WHERE module = 'dotbd_ecommerce_hub'")
    cr.execute("UPDATE ir_module_module SET state = 'uninstalled', latest_version = NULL "
               "WHERE name = 'dotbd_ecommerce_hub'")
