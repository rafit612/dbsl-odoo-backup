from odoo import fields, models

from .metal_process_order import WASTAGE_MODES


class ResCompany(models.Model):
    _inherit = 'res.company'

    mt_invoice_show_previous_due = fields.Boolean(
        'Print Previous Due on Quotations and Invoices', default=True,
        help="Quotations, pro-forma invoices and customer invoices print the customer's previous unpaid invoices, "
             "previous due and total due.")
    mt_use_customer_price = fields.Boolean(
        "Start Quotation Lines at the Customer's Last Price", default=True,
        help="A product the customer bought before starts at the price they last paid for it, instead of the "
             "product price. The salesperson can still change it.")
    mt_wastage_mode = fields.Selection(
        WASTAGE_MODES, 'Cutting Wastage Goes To', default='cost', required=True,
        help="Default on new processing orders; every cutting can still be changed.")
    mt_wastage_product_id = fields.Many2one(
        'product.product', 'Default Scrap Product', check_company=True, domain="[('is_storable', '=', True)]")
    # scrapped cutting waste: normal waste is a cost of sales, abnormal waste an operating loss; each scrap location
    # carries its own account (stock_account/models/stock_move.py:221-226)
    mt_scrap_normal_location_id = fields.Many2one(
        'stock.location', 'Normal Wastage Goes To', check_company=True, domain="[('usage', '=', 'inventory')]",
        help="Scrap location for the usual cutting waste. Give it a direct cost / COGS account.")
    mt_scrap_abnormal_location_id = fields.Many2one(
        'stock.location', 'Abnormal Wastage Goes To', check_company=True, domain="[('usage', '=', 'inventory')]",
        help="Scrap location for unexpected waste. Give it an operating expense account.")
    # optional journal entries for LC charges (03 AD-23); off by default, the accountant maps the accounts first
    mt_lc_post_entries = fields.Boolean(
        'Book LC Charges in Accounting', default=False,
        help="Confirming an LC charge books a journal entry; the landed cost then moves the charges from the "
             "clearing account into the stock value. Leave off when the charges are booked by vendor bills.")
    mt_lc_journal_id = fields.Many2one('account.journal', 'LC Journal', check_company=True,
                                       domain="[('type', '=', 'general')]")
    mt_lc_clearing_account_id = fields.Many2one(
        'account.account', 'LC Charges Clearing Account', check_company=True,
        help="Charges that will go into the goods wait here until the landed cost is validated.")
    mt_lc_bank_account_id = fields.Many2one('account.account', 'Paid by Bank From', check_company=True)
    mt_lc_cash_account_id = fields.Many2one('account.account', 'Paid in Cash From', check_company=True)
    mt_lc_loan_account_id = fields.Many2one('account.account', 'Paid by Loan From', check_company=True)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    mt_invoice_show_previous_due = fields.Boolean(
        related='company_id.mt_invoice_show_previous_due', readonly=False)
    mt_use_customer_price = fields.Boolean(related='company_id.mt_use_customer_price', readonly=False)
    mt_wastage_mode = fields.Selection(related='company_id.mt_wastage_mode', readonly=False)
    mt_wastage_product_id = fields.Many2one(related='company_id.mt_wastage_product_id', readonly=False)
    mt_scrap_normal_location_id = fields.Many2one(related='company_id.mt_scrap_normal_location_id', readonly=False)
    mt_scrap_abnormal_location_id = fields.Many2one(related='company_id.mt_scrap_abnormal_location_id', readonly=False)
    mt_lc_post_entries = fields.Boolean(related='company_id.mt_lc_post_entries', readonly=False)
    mt_lc_journal_id = fields.Many2one(related='company_id.mt_lc_journal_id', readonly=False)
    mt_lc_clearing_account_id = fields.Many2one(related='company_id.mt_lc_clearing_account_id', readonly=False)
    mt_lc_bank_account_id = fields.Many2one(related='company_id.mt_lc_bank_account_id', readonly=False)
    mt_lc_cash_account_id = fields.Many2one(related='company_id.mt_lc_cash_account_id', readonly=False)
    mt_lc_loan_account_id = fields.Many2one(related='company_id.mt_lc_loan_account_id', readonly=False)
    mt_new_users_all_features = fields.Boolean(
        'New users get all Metal Trade features', config_parameter='dotbd_metal_trade.new_users_all_features',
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
