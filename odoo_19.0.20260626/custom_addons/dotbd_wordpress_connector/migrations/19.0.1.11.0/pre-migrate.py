"""The add-on modules were folded into this module: their records, models and
fields now belong to it, and the old module entries are marked uninstalled."""

ADDONS = ['dotbd_wordpress_stock', 'dotbd_wordpress_account', 'dotbd_wordpress_delivery', 'dotbd_wordpress_loyalty', 'dotbd_wordpress_mrp']


def migrate(cr, version):
    cr.execute("SELECT name FROM ir_module_module WHERE name IN %s AND state IN ('installed', 'to upgrade', 'to remove')", (tuple(ADDONS),))
    installed = [r[0] for r in cr.fetchall()]
    if not installed:
        return
    cr.execute("""UPDATE ir_model_data d SET module = %s
                  WHERE d.module IN %s AND NOT EXISTS (
                      SELECT 1 FROM ir_model_data o WHERE o.module = %s AND o.name = d.name)""",
               ('dotbd_wordpress_connector', tuple(installed), 'dotbd_wordpress_connector'))
    cr.execute("DELETE FROM ir_model_data WHERE module IN %s", (tuple(installed),))
    cr.execute("UPDATE ir_module_module SET state = 'uninstalled', latest_version = NULL WHERE name IN %s",
               (tuple(installed),))
