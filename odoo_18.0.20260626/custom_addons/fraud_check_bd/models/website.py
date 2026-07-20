from odoo import fields, models


class Website(models.Model):
    _inherit = 'website'

    fraud_check_use_company_config = fields.Boolean(
        string="Use Company Fraud Check Settings",
        default=True,
        help="If enabled, this website uses its company's fraud check provider and API "
             "key. Disable to configure a different provider/API key for this website.",
    )
    fraud_check_enabled = fields.Boolean(string="Enable Fraud Check (this website)", default=True)
    fraud_check_provider = fields.Selection(
        [('fraudchecker', "FraudChecker.link"), ('bdcourier', "BD Courier")],
        string="Fraud Check Provider (this website)",
    )
    fraud_check_api_key = fields.Char(
        string="Fraud Check API Key (this website)",
        groups='base.group_system',
    )

    def _get_fraud_check_config(self):
        self.ensure_one()
        if self.fraud_check_use_company_config:
            return self.company_id._get_fraud_check_config()
        return {
            'enabled': self.fraud_check_enabled,
            'provider': self.fraud_check_provider,
            'api_key': self.fraud_check_api_key,
        }
