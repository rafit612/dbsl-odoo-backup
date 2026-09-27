from odoo import SUPERUSER_ID, Command, api


def migrate(cr, version):
    # weighbridge: the two weighings are now "in" (arrival) and "out" (leaving); gross/tare follow from the direction
    cr.execute("""
        UPDATE metal_weighbridge_ticket
           SET weight_in = CASE WHEN direction = 'in' THEN gross_weight ELSE tare_weight END,
               time_in = CASE WHEN direction = 'in' THEN gross_time ELSE tare_time END,
               weight_out = CASE WHEN direction = 'in' THEN tare_weight ELSE gross_weight END,
               time_out = CASE WHEN direction = 'in' THEN tare_time ELSE gross_time END
         WHERE weight_in IS NULL AND weight_out IS NULL
    """)
    cr.execute("""
        UPDATE metal_weighbridge_ticket
           SET state = CASE WHEN COALESCE(weight_out, 0) > 0 THEN 'out' ELSE 'in' END
         WHERE state NOT IN ('in', 'out', 'done')
    """)
    # the dashboard right, for everyone when this database gives every feature to all users
    env = api.Environment(cr, SUPERUSER_ID, {})
    if env['ir.config_parameter'].sudo().get_param('dotbd_metal_trade.new_users_all_features') != 'True':
        return
    users = env['res.users'].sudo().search([('share', '=', False)])
    env.ref('dotbd_metal_trade.group_dashboard').sudo().write({'user_ids': [Command.link(u.id) for u in users]})
    env['res.groups']._mt_sync_default_group(True)
