METAL_SETTINGS = {
    'group_uom': True,
    'group_stock_production_lot': True,
    'group_stock_multi_locations': True,
    'mt_new_users_all_features': True,
}


def post_init_hook(env):
    """Installing the module leaves a working setup (03 AD-11): lots, locations, warehouses, units,
    and every Metal Trade feature switched on for all internal users and for new users (03 AD-12)."""
    env['ir.config_parameter'].sudo().set_param('dotbd_metal_trade.new_users_all_features', 'True')
    env['res.config.settings'].create(dict(METAL_SETTINGS)).execute()
    env.ref('base.group_user').sudo().write({
        'implied_ids': [(4, env.ref('stock.group_stock_multi_warehouses').id)],
    })
    env['res.groups']._mt_grant_all_users()
    # cash, bank, cheque and the country's mobile wallets, for every company that already has a chart of accounts
    env['res.company'].sudo().search([])._mt_setup_payment_methods()
    # each customer's last price per product, when the module is installed on a database that already sold
    env['metal.customer.price']._mt_rebuild()
