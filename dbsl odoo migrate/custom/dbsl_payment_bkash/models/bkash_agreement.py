"""
bKash Agreement Management Model

Handles customer agreements for tokenized payments.
"""

import logging
from datetime import datetime, timedelta
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class BkashAgreement(models.Model):
    """
    Model for managing bKash customer agreements.

    Agreements allow customers to save their bKash account for future payments,
    enabling PIN-only checkout for better user experience.
    """
    _name = 'bkash.agreement'
    _description = 'bKash Customer Agreement'
    _order = 'create_date desc'
    _rec_name = 'agreement_id'

    # Core Agreement Data
    agreement_id = fields.Char(
        string="Agreement ID",
        required=True,
        index=True,
        help="Unique agreement ID from bKash"
    )

    payment_id = fields.Char(
        string="Payment ID",
        help="bKash payment ID used during agreement creation"
    )

    # Customer Information
    partner_id = fields.Many2one(
        'res.partner',
        string="Customer",
        required=True,
        index=True,
        help="Customer who created this agreement"
    )

    customer_msisdn = fields.Char(
        string="Customer Phone",
        help="Customer's bKash wallet number"
    )

    payer_reference = fields.Char(
        string="Payer Reference",
        help="Reference provided during agreement creation"
    )

    # Provider Information
    provider_id = fields.Many2one(
        'payment.provider',
        string="Payment Provider",
        required=True,
        domain=[('code', '=', 'bkash')],
        help="bKash payment provider"
    )

    # Agreement Status
    state = fields.Selection([
        ('draft', 'Draft'),
        ('initiated', 'Initiated'),
        ('active', 'Active'),
        ('cancelled', 'Cancelled'),
        ('expired', 'Expired'),
        ('error', 'Error'),
    ],
        string="Status",
        default='draft',
        required=True,
        help="Current status of the agreement"
    )

    # Timestamps
    create_time = fields.Datetime(
        string="Created At",
        help="When the agreement creation was initiated"
    )

    execute_time = fields.Datetime(
        string="Executed At",
        help="When the agreement was successfully executed"
    )

    void_time = fields.Datetime(
        string="Voided At",
        help="When the agreement was cancelled/voided"
    )

    last_used_time = fields.Datetime(
        string="Last Used",
        help="When this agreement was last used for a payment"
    )

    # Usage Statistics
    usage_count = fields.Integer(
        string="Usage Count",
        default=0,
        help="Number of times this agreement has been used"
    )

    total_amount = fields.Monetary(
        string="Total Amount Processed",
        currency_field='currency_id',
        default=0.0,
        help="Total amount processed using this agreement"
    )

    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        default=lambda self: self.env.company.currency_id,
    )

    # Related Transactions
    transaction_ids = fields.One2many(
        'payment.transaction',
        'bkash_agreement_id',
        string="Transactions",
        help="Payments made using this agreement"
    )

    transaction_count = fields.Integer(
        string="Transaction Count",
        compute='_compute_transaction_count',
        help="Number of transactions using this agreement"
    )

    # Technical Fields
    bkash_callback_url = fields.Char(
        string="Callback URL",
        help="Base callback URL used during agreement creation"
    )

    error_message = fields.Text(
        string="Error Message",
        help="Error message if agreement creation failed"
    )

    notes = fields.Text(
        string="Notes",
        help="Additional notes about this agreement"
    )

    @api.depends('transaction_ids')
    def _compute_transaction_count(self):
        """Compute the number of transactions for this agreement."""
        for agreement in self:
            agreement.transaction_count = len(agreement.transaction_ids)

    @api.model
    def create_agreement(self, partner_id, provider_id, payer_reference=None):
        """
        Create a new bKash agreement for a customer.

        Args:
            partner_id: Customer partner ID
            provider_id: bKash payment provider ID
            payer_reference: Optional payer reference

        Returns:
            dict: Agreement creation response from bKash
        """
        try:
            # Create agreement record
            agreement = self.create({
                'partner_id': partner_id,
                'provider_id': provider_id,
                'payer_reference': payer_reference or '',
                'state': 'initiated',
                'create_time': datetime.now(),
            })

            # Call bKash API to create agreement
            from odoo.addons.dbsl_payment_bkash.bkash.agreement import BkashAgreementAPI

            provider = self.env['payment.provider'].browse(provider_id)
            api_client = BkashAgreementAPI(
                is_sandbox=provider.state == 'test',
                username=provider.bkash_username,
                password=provider.bkash_password,
                app_key=provider.bkash_app_key,
                app_secret=provider.bkash_app_secret
            )

            callback_urls = provider._get_bkash_urls()
            response = api_client.create_agreement(
                payer_reference=payer_reference or partner.phone or '',
                callback_url=callback_urls['success_url']
            )

            if response.get('statusCode') == '0000':
                # Update agreement with bKash response
                agreement.write({
                    'payment_id': response.get('paymentID'),
                    'bkash_callback_url': response.get('callbackURL'),
                })

                _logger.info(f"Agreement creation initiated for partner {partner_id}")
                return {
                    'success': True,
                    'agreement_id': agreement.id,
                    'bkash_url': response.get('bkashURL'),
                    'payment_id': response.get('paymentID'),
                }
            else:
                # Agreement creation failed
                error_msg = response.get('statusMessage', 'Unknown error')
                agreement.write({
                    'state': 'error',
                    'error_message': error_msg,
                })

                _logger.error(f"Agreement creation failed for partner {partner_id}: {error_msg}")
                return {
                    'success': False,
                    'error': error_msg,
                }

        except Exception as e:
            _logger.error(f"Exception during agreement creation: {str(e)}")
            return {
                'success': False,
                'error': str(e),
            }

    def execute_agreement(self):
        """Execute the agreement after customer verification."""
        self.ensure_one()

        if self.state != 'initiated':
            raise ValidationError(_("Agreement must be in 'initiated' state to execute."))

        try:
            from odoo.addons.dbsl_payment_bkash.bkash.agreement import BkashAgreementAPI

            api_client = BkashAgreementAPI(
                is_sandbox=self.provider_id.state == 'test',
                username=self.provider_id.bkash_username,
                password=self.provider_id.bkash_password,
                app_key=self.provider_id.bkash_app_key,
                app_secret=self.provider_id.bkash_app_secret
            )

            response = api_client.execute_agreement(self.payment_id)

            if response.get('statusCode') == '0000':
                # Agreement executed successfully
                self.write({
                    'state': 'active',
                    'agreement_id': response.get('agreementID'),
                    'customer_msisdn': response.get('customerMsisdn'),
                    'execute_time': datetime.now(),
                })

                _logger.info(f"Agreement {self.agreement_id} executed successfully")
                return True
            else:
                # Agreement execution failed
                error_msg = response.get('statusMessage', 'Unknown error')
                self.write({
                    'state': 'error',
                    'error_message': error_msg,
                })

                _logger.error(f"Agreement execution failed: {error_msg}")
                return False

        except Exception as e:
            error_msg = str(e)
            self.write({
                'state': 'error',
                'error_message': error_msg,
            })

            _logger.error(f"Exception during agreement execution: {error_msg}")
            return False

    def cancel_agreement(self):
        """Cancel the agreement."""
        self.ensure_one()

        if self.state not in ['active', 'initiated']:
            raise ValidationError(_("Only active or initiated agreements can be cancelled."))

        try:
            from odoo.addons.dbsl_payment_bkash.bkash.agreement import BkashAgreementAPI

            api_client = BkashAgreementAPI(
                is_sandbox=self.provider_id.state == 'test',
                username=self.provider_id.bkash_username,
                password=self.provider_id.bkash_password,
                app_key=self.provider_id.bkash_app_key,
                app_secret=self.provider_id.bkash_app_secret
            )

            response = api_client.cancel_agreement(self.agreement_id)

            if response.get('statusCode') == '0000':
                # Agreement cancelled successfully
                self.write({
                    'state': 'cancelled',
                    'void_time': datetime.now(),
                })

                _logger.info(f"Agreement {self.agreement_id} cancelled successfully")
                return True
            else:
                # Agreement cancellation failed
                error_msg = response.get('statusMessage', 'Unknown error')
                self.write({
                    'error_message': error_msg,
                })

                _logger.error(f"Agreement cancellation failed: {error_msg}")
                return False

        except Exception as e:
            error_msg = str(e)
            self.write({
                'error_message': error_msg,
            })

            _logger.error(f"Exception during agreement cancellation: {error_msg}")
            return False

    def query_agreement_status(self):
        """Query agreement status from bKash."""
        self.ensure_one()

        try:
            from odoo.addons.dbsl_payment_bkash.bkash.agreement import BkashAgreementAPI

            api_client = BkashAgreementAPI(
                is_sandbox=self.provider_id.state == 'test',
                username=self.provider_id.bkash_username,
                password=self.provider_id.bkash_password,
                app_key=self.provider_id.bkash_app_key,
                app_secret=self.provider_id.bkash_app_secret
            )

            response = api_client.query_agreement(self.agreement_id)

            if response.get('statusCode') == '0000':
                # Update agreement status based on bKash response
                bkash_status = response.get('agreementStatus', '').lower()

                if bkash_status == 'completed':
                    state = 'active'
                elif bkash_status == 'cancelled':
                    state = 'cancelled'
                elif bkash_status == 'initiated':
                    state = 'initiated'
                else:
                    state = self.state  # Keep current state

                self.write({
                    'state': state,
                    'customer_msisdn': response.get('customerMsisdn'),
                })

                _logger.info(f"Agreement {self.agreement_id} status updated to {state}")
                return True
            else:
                error_msg = response.get('statusMessage', 'Unknown error')
                _logger.error(f"Agreement status query failed: {error_msg}")
                return False

        except Exception as e:
            _logger.error(f"Exception during agreement status query: {str(e)}")
            return False

    def record_usage(self, amount=0.0):
        """Record usage of this agreement for a payment."""
        self.ensure_one()
        self.write({
            'usage_count': self.usage_count + 1,
            'total_amount': self.total_amount + amount,
            'last_used_time': datetime.now(),
        })

    @api.model
    def cleanup_expired_agreements(self):
        """Cleanup expired or inactive agreements (to be called by cron)."""
        # Find agreements that haven't been used in 6 months
        six_months_ago = datetime.now() - timedelta(days=180)

        expired_agreements = self.search([
            ('state', '=', 'active'),
            '|',
            ('last_used_time', '<', six_months_ago),
            ('last_used_time', '=', False),
            ('create_date', '<', six_months_ago),
        ])

        for agreement in expired_agreements:
            agreement.write({'state': 'expired'})

        _logger.info(f"Marked {len(expired_agreements)} agreements as expired")

    def action_view_transactions(self):
        """View transactions for this agreement."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Agreement Transactions'),
            'res_model': 'payment.transaction',
            'view_mode': 'list,form',
            'domain': [('bkash_agreement_id', '=', self.id)],
            'context': {'default_bkash_agreement_id': self.id},
        }