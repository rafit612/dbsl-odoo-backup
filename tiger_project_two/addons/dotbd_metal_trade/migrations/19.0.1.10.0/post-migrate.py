from odoo import SUPERUSER_ID, Command, api

# feature rights added after 19.0.1.4.x; the install hook that hands out rights does not run on an upgrade
NEW_FEATURES = ('group_order_query', 'group_weighbridge', 'group_stock_alert')


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    if env['ir.config_parameter'].sudo().get_param('dotbd_metal_trade.new_users_all_features') != 'True':
        return  # rights are given user by user in this database: leave the new ones for the administrator
    users = env['res.users'].sudo().search([('share', '=', False)])
    groups = env['res.groups'].browse([env.ref('dotbd_metal_trade.%s' % xmlid).id for xmlid in NEW_FEATURES])
    groups.sudo().write({'user_ids': [Command.link(user.id) for user in users]})
    env['res.groups']._mt_sync_default_group(True)
