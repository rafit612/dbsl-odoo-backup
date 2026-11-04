GARMENT_SETTINGS = {
    'group_product_variant': True,
    'group_uom': True,
    'group_stock_production_lot': True,
    'group_lot_on_delivery_slip': True,
    'group_stock_multi_locations': True,
    'group_stock_adv_location': True,
    'group_mrp_routings': True,
    'group_analytic_accounting': True,
}


def post_init_hook(env):
    """Installing the module must leave a working garment setup (11_INSTALL_AND_SETUP.md)."""
    env['res.config.settings'].create(dict(GARMENT_SETTINGS)).execute()
    env['res.company'].search([])._garment_apply_setup()
    env['res.company'].search([])._garment_apply_average_cost()
