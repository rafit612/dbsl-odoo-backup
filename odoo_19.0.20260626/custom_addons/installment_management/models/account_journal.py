# -*- coding: utf-8 -*-

from odoo import fields, models


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    # Bangladesh Mobile Financial Services (bKash / Nagad / Rocket / Upay /
    # Bangla QR) are set up as type='bank' journals so they get Odoo's normal
    # Bank Setup wizard and reconciliation, but the money-receipt paperwork is
    # different from a real bank transfer: there is no branch or account
    # holder, there IS a transaction ID and a sender wallet number. This flag
    # is what drives which set of payment-detail fields the funding screens
    # ask for, instead of hard-coding journal codes all over the module.
    is_mfs = fields.Boolean(
        string='Mobile Financial Service (MFS)',
        help='Tick for bKash / Nagad / Rocket / Upay / Bangla QR style wallets. '
             'Funding and payment screens then ask for Transaction ID and Sender '
             'Number instead of Account Number / Branch / Account Holder.',
    )
