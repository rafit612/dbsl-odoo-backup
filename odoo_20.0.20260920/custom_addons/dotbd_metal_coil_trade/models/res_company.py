from odoo import fields, models

from .metal_process_order import WASTAGE_MODES


class ResCompany(models.Model):
    _inherit = 'res.company'

    mt_invoice_show_previous_due = fields.Boolean(
        'Print Previous Due on Quotations and Invoices', default=True,
        help="Quotations, pro-forma invoices and customer invoices print the customer's previous unpaid invoices, "
             "previous due and total due.")
    mt_wastage_mode = fields.Selection(
        WASTAGE_MODES, 'Cutting Wastage Goes To', default='cost', required=True,
        help="Default on new processing orders; every cutting can still be changed.")
    mt_wastage_product_id = fields.Many2one(
        'product.product', 'Default Scrap Product', check_company=True, domain="[('is_storable', '=', True)]")


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    mt_invoice_show_previous_due = fields.Boolean(
        related='company_id.mt_invoice_show_previous_due', readonly=False)
    mt_wastage_mode = fields.Selection(related='company_id.mt_wastage_mode', readonly=False)
    mt_wastage_product_id = fields.Many2one(related='company_id.mt_wastage_product_id', readonly=False)
    mt_new_users_all_features = fields.Boolean(
        'New users get all Metal Trade features', config_parameter='dotbd_metal_coil_trade.new_users_all_features',
        help="When ticked, every new internal user can use all Metal Trade features. Untick it to give features "
             "user by user (Settings → Users → Metal Trade).")

    def set_values(self):
        super().set_values()
        self.env['res.groups']._mt_sync_default_group(self.mt_new_users_all_features)

    def action_mt_grant_all_users(self):
        count = self.env['res.groups']._mt_grant_all_users()
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success', 'sticky': False, 'title': self.env._('Access given'),
                       'message': self.env._('%s internal users can now use every Metal Trade feature.', count)},
        }

    def action_mt_open_users(self):
        action = self.env['ir.actions.act_window']._for_xml_id('base.action_res_users')
        action['domain'] = [('share', '=', False)]
        return action
