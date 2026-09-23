from odoo import fields, models

DEFAULT_ENABLED_PARAM = 'fraud_check_bd.default_enabled_applied'


class ResCompany(models.Model):
    _inherit = 'res.company'

    fraud_check_enabled = fields.Boolean(
        string="Enable Fraud Check",
        default=True,
        help="Automatically check a customer's courier delivery/cancellation history "
             "before confirming Cash on Delivery orders, and allow manual checks.",
    )
    fraud_check_provider = fields.Selection(
        [('fraudchecker', "FraudChecker.link"), ('bdcourier', "BD Courier")],
        string="Fraud Check Provider",
    )
    fraud_check_api_key = fields.Char(
        string="Fraud Check API Key",
        groups='base.group_system',
    )

    def _get_fraud_check_config(self):
        self.ensure_one()
        return {
            'enabled': self.fraud_check_enabled,
            'provider': self.fraud_check_provider,
            'api_key': self.fraud_check_api_key,
        }

    def _register_hook(self):
        """Turn fraud check ON by default the first time this module is installed/
        upgraded, for every existing company and website (the `default=True` on the
        field above only applies to companies/websites created afterward).

        This runs exactly once, tracked via an ir.config_parameter marker, so that an
        admin who later disables it isn't fought on every subsequent server restart -
        unlike the Cash on Delivery setup, this one is a real, persistent on/off toggle.
        """
        super()._register_hook()
        param = self.env['ir.config_parameter'].sudo()
        if param.get_str(DEFAULT_ENABLED_PARAM, False):
            return
        self.sudo().search([]).write({'fraud_check_enabled': True})
        websites = self.env['website'].sudo().search([])
        if websites:
            websites.write({'fraud_check_enabled': True})
        param.set_str(DEFAULT_ENABLED_PARAM, 'true')
