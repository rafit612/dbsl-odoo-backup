import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class PaymentProvider(models.Model):
    _inherit = 'payment.provider'

    is_cash_on_delivery = fields.Boolean(
        string="This is a Cash on Delivery method",
        help="Mark this payment method as Cash on Delivery / Pay on Delivery. Orders "
             "paid through it automatically get a fraud check on confirmation.",
    )

    def _register_hook(self):
        """Ensure every company has an enabled Cash on Delivery method.

        Runs after every registry build while this module is installed, i.e. right
        after install, right after upgrade, and on every server restart - so it's
        always re-applied for new companies/websites without needing manual setup.
        """
        super()._register_hook()
        self.sudo()._ensure_cod_payment_method()

    @api.model
    def _ensure_cod_payment_method(self):
        for company in self.env['res.company'].sudo().search([]):
            existing_cod = self.sudo().search([
                ('company_id', '=', company.id), ('is_cash_on_delivery', '=', True),
            ], limit=1)
            if existing_cod:
                if not existing_cod.is_published:
                    existing_cod.is_published = True
                    _logger.info(
                        "fraud_check_bd: re-enabled existing Cash on Delivery provider "
                        "%s for company %s", existing_cod.id, company.id,
                    )
                continue

            # Odoo's built-in manual/offline provider (code 'custom', usually named
            # "Wire Transfer") needs no gateway integration, making it the natural fit
            # for Cash on Delivery: enable it and flag it, renaming it only if it still
            # has its default name (never clobber a provider the user already repurposed).
            manual_provider = self.sudo().search([
                ('company_id', '=', company.id), ('code', '=', 'custom'),
            ], limit=1)
            if not manual_provider:
                continue

            vals = {'is_cash_on_delivery': True, 'is_published': True}
            if manual_provider.name == 'Wire Transfer':
                vals['name'] = 'Cash on Delivery'
            manual_provider.write(vals)
            _logger.info(
                "fraud_check_bd: configured provider %s as Cash on Delivery for company %s",
                manual_provider.id, company.id,
            )
