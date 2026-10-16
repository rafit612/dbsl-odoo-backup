from odoo import Command, api, models
from odoo.exceptions import AccessError

# every feature right of the module; all of them are given to internal users by default (03 AD-12).
# The Metal Dashboard is not among them: it shows the whole business, so administrators give it person by person
# (client 2026-10-11).
FEATURE_GROUPS = [
    'group_lc_user', 'group_lc_manager', 'group_process_user', 'group_sales_kiosk', 'group_stock_kiosk',
    'group_customer_due', 'group_source_stock', 'group_return_adjust', 'group_match_delivered',
    'group_count_adjustment', 'group_order_query', 'group_weighbridge',
    'group_stock_alert', 'group_quick_quote', 'group_quick_invoice', 'group_quick_delivery', 'group_lot_generator', 'group_delivery_charges', 'group_quick_discount', 'group_customer_price',
]


def require_feature(env, group, label):
    """Server-side check behind every feature button (hidden buttons are not a security boundary)."""
    if not env.su and not env.user.has_group('dotbd_metal_trade.%s' % group):
        raise AccessError(env._(
            "You are not allowed to use \"%s\". An administrator can enable it on your user: "
            "Settings → Users → Metal Trade.", label))


class ResGroups(models.Model):
    _inherit = 'res.groups'

    @api.model
    def _mt_feature_groups(self):
        groups = self.env['res.groups']
        for xmlid in FEATURE_GROUPS:
            groups |= self.env.ref('dotbd_metal_trade.%s' % xmlid)
        return groups

    @api.model
    def _mt_grant_all_users(self):
        users = self.env['res.users'].sudo().search([('share', '=', False)])
        self._mt_feature_groups().sudo().write({'user_ids': [Command.link(user.id) for user in users]})
        return len(users)

    @api.model
    def _mt_sync_default_group(self, enabled):
        """New users receive the implied groups of base.default_user_group (base/models/res_users.py:203)."""
        default_group = self.env.ref('base.default_user_group', raise_if_not_found=False)
        if not default_group:
            self.env['res.config.settings'].sudo().open_new_user_default_groups()
            default_group = self.env.ref('base.default_user_group')
        command = Command.link if enabled else Command.unlink
        default_group.sudo().write({'implied_ids': [command(group.id) for group in self._mt_feature_groups()]})
