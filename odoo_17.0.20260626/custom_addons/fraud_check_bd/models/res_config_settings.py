from odoo import fields, models, api, _
from odoo.exceptions import UserError


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    fraud_check_enabled = fields.Boolean(
        related='company_id.fraud_check_enabled', readonly=False,
    )
    fraud_check_provider = fields.Selection(
        related='company_id.fraud_check_provider', readonly=False,
    )
    fraud_check_api_key = fields.Char(
        related='company_id.fraud_check_api_key', readonly=False,
    )

    def action_fraud_check_test_connection(self):
        self.ensure_one()
        result = self.env['fraud.check.service'].test_connection(
            self.fraud_check_provider, self.fraud_check_api_key,
        )
        if result.get('success'):
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("Connection Successful"),
                    'message': _("The API key was accepted by the provider."),
                    'type': 'success',
                },
            }
        raise UserError(result.get('error_message') or _("Connection test failed."))

    def action_open_fraudchecker_website(self):
        return {
            'type': 'ir.actions.act_url',
            'url': 'https://fraudchecker.link/panel/developer-api/',
            'target': 'new',
        }

    def action_open_bdcourier_website(self):
        return {
            'type': 'ir.actions.act_url',
            'url': 'https://app.courier.com.bd/api',
            'target': 'new',
        }
