from odoo import SUPERUSER_ID, Command, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    # each customer's last price per product, from what was already sold
    env['metal.customer.price']._mt_rebuild()
    # the Customer Prices right, for everyone when this database gives every feature to all users
    if env['ir.config_parameter'].sudo().get_param('dotbd_metal_trade.new_users_all_features') != 'True':
        return
    users = env['res.users'].sudo().search([('share', '=', False)])
    env.ref('dotbd_metal_trade.group_customer_price').sudo().write({'user_ids': [Command.link(u.id) for u in users]})
    env['res.groups']._mt_sync_default_group(True)
