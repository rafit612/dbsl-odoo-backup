"""
bKash Wallet Balance Model

Stores historical balance data for collection and disbursement wallets.
"""

import logging
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class BkashWalletBalance(models.Model):
    """
    Model for storing bKash wallet balance history.

    Tracks:
    - Collection wallet balances
    - Disbursement wallet balances
    - Balance check timestamps
    """
    _name = 'bkash.wallet.balance'
    _description = 'bKash Wallet Balance History'
    _order = 'check_time desc'
    _rec_name = 'account_type_name'

    # Provider Information
    provider_id = fields.Many2one(
        'payment.provider',
        string="Payment Provider",
        required=True,
        domain=[('code', '=', 'bkash')],
        help="bKash payment provider"
    )

    # Wallet Type
    account_type_name = fields.Selection([
        ('collection', 'Collection Wallet'),
        ('disbursement', 'Disbursement Wallet'),
    ],
        string="Wallet Type",
        required=True,
        help="Type of bKash wallet"
    )

    # Account Details
    account_status = fields.Selection([
        ('active', 'Active'),
        ('inactive', 'Inactive'),
    ],
        string="Account Status",
        help="Status of the wallet account"
    )

    account_holder_name = fields.Char(
        string="Account Holder",
        help="Merchant name from bKash"
    )

    # Balance Information
    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        default=lambda self: self.env['res.currency'].search([('name', '=', 'BDT')], limit=1),
    )

    current_balance = fields.Monetary(
        string="Current Balance",
        currency_field='currency_id',
        help="Total current balance in the wallet"
    )

    available_balance = fields.Monetary(
        string="Available Balance",
        currency_field='currency_id',
        help="Balance available for transactions"
    )

    # Timestamps
    check_time = fields.Datetime(
        string="Check Time",
        default=fields.Datetime.now,
        required=True,
        help="When this balance was checked"
    )

    update_time = fields.Char(
        string="bKash Update Time",
        help="Last update time from bKash"
    )

    # Computed Fields
    balance_difference = fields.Monetary(
        string="Balance Change",
        currency_field='currency_id',
        compute='_compute_balance_difference',
        store=True,
        help="Difference from previous balance check"
    )

    @api.depends('current_balance', 'provider_id', 'account_type_name')
    def _compute_balance_difference(self):
        """Compute balance change from previous check."""
        for record in self:
            # Find previous balance record
            previous = self.search([
                ('provider_id', '=', record.provider_id.id),
                ('account_type_name', '=', record.account_type_name),
                ('check_time', '<', record.check_time),
            ], limit=1, order='check_time desc')

            if previous:
                record.balance_difference = record.current_balance - previous.current_balance
            else:
                record.balance_difference = 0.0

    @api.model
    def create_from_api_response(self, provider_id, api_response):
        """
        Create balance records from bKash API response.

        Args:
            provider_id: ID of the payment provider
            api_response: Response from bKash organization balance API

        Returns:
            recordset: Created balance records
        """
        if api_response.get('error'):
            raise ValidationError(
                _("Failed to get balance: %s") % api_response.get('errorMessage', 'Unknown error')
            )

        balances = api_response.get('organizationBalance', [])
        if not balances:
            raise ValidationError(_("No balance information received from bKash"))

        created_records = self.env['bkash.wallet.balance']

        for account in balances:
            # Determine account type
            account_type_name = account.get('accountTypeName', '')
            if 'Disbursement' in account_type_name:
                wallet_type = 'disbursement'
            else:
                wallet_type = 'collection'

            # Determine account status
            status = account.get('accountStatus', '').lower()
            account_status = 'active' if status == 'active' else 'inactive'

            # Create balance record
            record = self.create({
                'provider_id': provider_id,
                'account_type_name': wallet_type,
                'account_status': account_status,
                'account_holder_name': account.get('accountHolderName', ''),
                'current_balance': float(account.get('currentBalance', 0)),
                'available_balance': float(account.get('availableBalance', 0)),
                'update_time': account.get('updateTime', ''),
            })

            created_records |= record

        return created_records

    def action_refresh_balance(self):
        """Refresh balance by checking current balance from bKash."""
        self.ensure_one()

        # Read the provider_id to ensure it's loaded
        provider = self.provider_id

        if not provider or not provider.exists():
            raise ValidationError(_("No provider associated with this balance record. Please check balance from the provider form."))

        # Call the provider's balance check method
        return provider.action_check_bkash_balance()


class BkashWalletBalanceWizard(models.TransientModel):
    """Wizard for displaying current wallet balances."""
    _name = 'bkash.wallet.balance.wizard'
    _description = 'bKash Wallet Balance Display'

    provider_id = fields.Many2one(
        'payment.provider',
        string="Provider",
        readonly=True
    )

    # Collection Wallet
    collection_status = fields.Char(
        string="Collection Status",
        readonly=True
    )

    collection_current_balance = fields.Float(
        string="Collection Current Balance",
        readonly=True
    )

    collection_available_balance = fields.Float(
        string="Collection Available Balance",
        readonly=True
    )

    collection_update_time = fields.Char(
        string="Collection Last Update",
        readonly=True
    )

    # Disbursement Wallet
    disbursement_status = fields.Char(
        string="Disbursement Status",
        readonly=True
    )

    disbursement_current_balance = fields.Float(
        string="Disbursement Current Balance",
        readonly=True
    )

    disbursement_available_balance = fields.Float(
        string="Disbursement Available Balance",
        readonly=True
    )

    disbursement_update_time = fields.Char(
        string="Disbursement Last Update",
        readonly=True
    )

    # Summary
    check_time = fields.Datetime(
        string="Checked At",
        default=fields.Datetime.now,
        readonly=True
    )

    balance_html = fields.Html(
        string="Balance Summary",
        compute='_compute_balance_html'
    )

    @api.depends('collection_current_balance', 'disbursement_current_balance')
    def _compute_balance_html(self):
        """Build HTML display for wallet balances."""
        for wizard in self:
            html_lines = []

            # Add CSS
            html_lines.append("<style>")
            html_lines.append(".balance_container { margin: 20px 0; }")
            html_lines.append(".wallet_card { background-color: var(--o-view-background-color, #f8f9fa); border: 1px solid var(--border-color, #dee2e6); border-radius: 8px; padding: 20px; margin-bottom: 20px; }")
            html_lines.append(".wallet_title { font-size: 1.2em; font-weight: bold; margin-bottom: 15px; color: var(--o-brand-primary, #875A7B); }")
            html_lines.append(".wallet_icon { font-size: 1.5em; margin-right: 10px; }")
            html_lines.append(".balance_row { display: flex; justify-content: space-between; padding: 8px 0; border-bottom: 1px solid var(--border-color, #e9ecef); }")
            html_lines.append(".balance_label { font-weight: 500; }")
            html_lines.append(".balance_value { font-weight: bold; color: var(--o-brand-primary, #875A7B); }")
            html_lines.append(".balance_amount { font-size: 1.8em; color: #28a745; font-weight: bold; }")
            html_lines.append(".status_active { color: #28a745; font-weight: bold; }")
            html_lines.append(".status_inactive { color: #dc3545; font-weight: bold; }")
            html_lines.append("</style>")

            # Collection Wallet Card
            html_lines.append("<div class='balance_container'>")
            html_lines.append("<div class='wallet_card'>")
            html_lines.append("<div class='wallet_title'>")
            html_lines.append("<span class='wallet_icon'>💰</span>Collection Wallet")
            html_lines.append("</div>")

            collection_status_class = 'status_active' if wizard.collection_status == 'Active' else 'status_inactive'
            html_lines.append(f"<div class='balance_row'>")
            html_lines.append(f"<span class='balance_label'>Status:</span>")
            html_lines.append(f"<span class='{collection_status_class}'>{wizard.collection_status or 'N/A'}</span>")
            html_lines.append(f"</div>")

            html_lines.append(f"<div class='balance_row'>")
            html_lines.append(f"<span class='balance_label'>Current Balance:</span>")
            html_lines.append(f"<span class='balance_amount'>{wizard.collection_current_balance:,.2f} BDT</span>")
            html_lines.append(f"</div>")

            html_lines.append(f"<div class='balance_row'>")
            html_lines.append(f"<span class='balance_label'>Available Balance:</span>")
            html_lines.append(f"<span class='balance_value'>{wizard.collection_available_balance:,.2f} BDT</span>")
            html_lines.append(f"</div>")

            html_lines.append(f"<div class='balance_row' style='border-bottom: none;'>")
            html_lines.append(f"<span class='balance_label'>Last Update:</span>")
            html_lines.append(f"<span>{wizard.collection_update_time or 'N/A'}</span>")
            html_lines.append(f"</div>")

            html_lines.append("</div>")  # Close collection card

            # Disbursement Wallet Card
            html_lines.append("<div class='wallet_card'>")
            html_lines.append("<div class='wallet_title'>")
            html_lines.append("<span class='wallet_icon'>💳</span>Disbursement Wallet")
            html_lines.append("</div>")

            disbursement_status_class = 'status_active' if wizard.disbursement_status == 'Active' else 'status_inactive'
            html_lines.append(f"<div class='balance_row'>")
            html_lines.append(f"<span class='balance_label'>Status:</span>")
            html_lines.append(f"<span class='{disbursement_status_class}'>{wizard.disbursement_status or 'N/A'}</span>")
            html_lines.append(f"</div>")

            html_lines.append(f"<div class='balance_row'>")
            html_lines.append(f"<span class='balance_label'>Current Balance:</span>")
            html_lines.append(f"<span class='balance_amount'>{wizard.disbursement_current_balance:,.2f} BDT</span>")
            html_lines.append(f"</div>")

            html_lines.append(f"<div class='balance_row'>")
            html_lines.append(f"<span class='balance_label'>Available Balance:</span>")
            html_lines.append(f"<span class='balance_value'>{wizard.disbursement_available_balance:,.2f} BDT</span>")
            html_lines.append(f"</div>")

            html_lines.append(f"<div class='balance_row' style='border-bottom: none;'>")
            html_lines.append(f"<span class='balance_label'>Last Update:</span>")
            html_lines.append(f"<span>{wizard.disbursement_update_time or 'N/A'}</span>")
            html_lines.append(f"</div>")

            html_lines.append("</div>")  # Close disbursement card
            html_lines.append("</div>")  # Close container

            wizard.balance_html = ''.join(html_lines)
