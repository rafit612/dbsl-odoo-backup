from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    # payment methods ready on upgrade too: cash, bank, cheque and the country's usual mobile wallets
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['res.company'].sudo().search([])._mt_setup_payment_methods()
