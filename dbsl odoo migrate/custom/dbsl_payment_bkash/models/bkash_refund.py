"""
bKash Refund Management Model

Handles partial and multiple refunds for bKash transactions.
"""

import logging
from datetime import datetime, timedelta
from odoo import fields, models, api, _
from odoo.exceptions import ValidationError

_logger = logging.getLogger(__name__)


class BkashRefund(models.Model):
    """
    Model for managing bKash refunds.

    Supports:
    - Partial refunds
    - Multiple refunds per transaction (up to 10)
    - Refund status tracking
    - SKU and reason tracking
    """
    _name = 'bkash.refund'
    _description = 'bKash Refund'
    _order = 'create_date desc'
    _rec_name = 'refund_trx_id'
    _inherit = ['mail.thread', 'mail.activity.mixin']

    active = fields.Boolean(default=True)

    # Core Refund Data
    transaction_id = fields.Many2one(
        'payment.transaction',
        string="Transaction",
        domain=[('provider_code', '=', 'bkash')],
        help="Original bKash transaction to refund (for API refunds)"
    )

    refund_trx_id = fields.Char(
        string="Refund Transaction ID",
        help="bKash refund transaction ID"
    )

    original_trx_id = fields.Char(
        string="Original Transaction ID",
        help="Original bKash transaction ID (from bKash)"
    )

    manual_payment_id = fields.Char(
        string="Payment ID (Manual Entry)",
        help="Enter Payment ID manually for non-website transactions (QR/USSD/Bank). "
             "Get this from bKash Merchant Panel if not available in system."
    )

    # Refund Details
    amount = fields.Monetary(
        string="Refund Amount",
        currency_field='currency_id',
        required=True,
        help="Amount to refund"
    )

    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        default=lambda self: self.env.company.currency_id,
    )

    reason = fields.Text(
        string="Refund Reason",
        required=True,
        help="Reason for the refund"
    )

    sku = fields.Char(
        string="SKU/Product Code",
        help="Product SKU or code for tracking"
    )

    # Status and Timestamps
    state = fields.Selection([
        ('draft', 'Draft'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
    ], tracking=True,
        string="Status",
        default='draft',
        required=True,
        help="Current status of the refund"
    )

    is_manual = fields.Boolean(
        string="Manual Refund",
        default=False,
        help="True if this refund was created manually (not via API)"
    )

    completed_time = fields.Datetime(
        string="Completed Time",
        help="When the refund was completed"
    )

    # Provider Information
    provider_id = fields.Many2one(
        'payment.provider',
        string="Payment Provider",
        related='transaction_id.provider_id',
        store=True,
        help="bKash payment provider"
    )

    # Error Handling
    error_code = fields.Char(
        string="Error Code",
        help="Error code from bKash if refund failed"
    )

    error_message = fields.Text(
        string="Error Message",
        help="Error message from bKash if refund failed"
    )

    # Technical Fields
    internal_code = fields.Char(
        string="Internal Code",
        help="Internal tracking code from bKash"
    )

    external_code = fields.Char(
        string="External Code",
        help="External error code from bKash"
    )

    notes = fields.Text(
        string="Notes",
        help="Additional notes about this refund"
    )

    @api.onchange('transaction_id')
    def _onchange_transaction_id(self):
        """Auto-fill original_trx_id when transaction is selected."""
        if self.transaction_id and self.transaction_id.bkash_trx_id:
            self.original_trx_id = self.transaction_id.bkash_trx_id

    @api.constrains('is_manual', 'transaction_id', 'original_trx_id', 'manual_payment_id')
    def _check_required_fields(self):
        """Validate required fields based on refund type."""
        for refund in self:
            if not refund.is_manual and not refund.transaction_id:
                raise ValidationError(_("Transaction is required for API refunds"))
            if refund.is_manual and not refund.original_trx_id:
                raise ValidationError(_("Original Transaction ID is required for manual refunds"))

            # For manual refunds in processing state, check if payment ID is available
            if refund.is_manual and refund.state == 'processing':
                # Try to find payment ID from linked transaction or manual entry
                has_payment_id = False

                if refund.transaction_id and refund.transaction_id.bkash_payment_id:
                    has_payment_id = True
                elif refund.manual_payment_id:
                    has_payment_id = True
                elif refund.original_trx_id:
                    # Check if transaction exists with payment ID
                    transaction = self.env['payment.transaction'].search([
                        ('bkash_trx_id', '=', refund.original_trx_id),
                        ('provider_code', '=', 'bkash'),
                        ('bkash_payment_id', '!=', False)
                    ], limit=1)
                    if transaction:
                        has_payment_id = True

    @api.constrains('amount')
    def _check_refund_amount(self):
        """Validate refund amount."""
        for refund in self:
            if refund.amount <= 0:
                raise ValidationError(_("Refund amount must be greater than 0"))

            # Check if refund amount exceeds available refundable amount (only for API refunds)
            if not refund.is_manual and refund.transaction_id:
                available_amount = refund.transaction_id.bkash_refundable_amount
                if refund.amount > available_amount:
                    raise ValidationError(
                        _("Refund amount (%.2f) cannot exceed available refundable amount (%.2f)") %
                        (refund.amount, available_amount)
                    )

    @api.constrains('reason')
    def _check_reason_length(self):
        """Validate reason length."""
        for refund in self:
            if refund.reason and len(refund.reason) > 255:
                raise ValidationError(_("Refund reason cannot exceed 255 characters"))

    @api.constrains('sku')
    def _check_sku_length(self):
        """Validate SKU length."""
        for refund in self:
            if refund.sku and len(refund.sku) > 255:
                raise ValidationError(_("SKU cannot exceed 255 characters"))

    @api.model
    def create_refund(self, transaction_id, amount, reason, sku=None):
        """
        Create and process a new refund.

        Args:
            transaction_id: ID of the transaction to refund
            amount: Refund amount
            reason: Refund reason
            sku: Optional SKU/product code

        Returns:
            dict: Refund creation result
        """
        try:
            # Validate transaction
            transaction = self.env['payment.transaction'].browse(transaction_id)
            if not transaction.exists():
                return {'success': False, 'error': 'Transaction not found'}

            if transaction.provider_code != 'bkash':
                return {'success': False, 'error': 'Not a bKash transaction'}

            if transaction.state != 'done':
                return {'success': False, 'error': 'Transaction must be completed to refund'}

            # Check refund count limit
            existing_refunds = self.search([('transaction_id', '=', transaction_id)])
            if len(existing_refunds) >= 10:  # bKash allows max 10 refunds per transaction
                return {'success': False, 'error': 'Maximum refunds (10) reached for this transaction'}

            # Create refund record
            refund = self.create({
                'transaction_id': transaction_id,
                'amount': amount,
                'reason': reason,
                'sku': sku or '',
                'state': 'processing',
            })

            # Process refund with bKash
            result = refund._process_bkash_refund()

            if result['success']:
                return {
                    'success': True,
                    'refund_id': refund.id,
                    'refund_trx_id': refund.refund_trx_id,
                }
            else:
                return {
                    'success': False,
                    'error': result['error'],
                    'refund_id': refund.id,
                }

        except Exception as e:
            _logger.error(f"Error creating refund: {str(e)}")
            return {'success': False, 'error': str(e)}

    def _process_bkash_refund(self):
        """
        Process refund with bKash API.

        Returns:
            dict: Processing result
        """
        self.ensure_one()

        try:
            from odoo.addons.dbsl_payment_bkash.bkash.refund import BkashRefundAPI

            api_client = BkashRefundAPI(
                is_sandbox=self.provider_id.state == 'test',
                username=self.provider_id.bkash_username,
                password=self.provider_id.bkash_password,
                app_key=self.provider_id.bkash_app_key,
                app_secret=self.provider_id.bkash_app_secret
            )

            # Log transaction details for debugging
            _logger.info(f"Refund request - Payment ID: {self.transaction_id.bkash_payment_id}, TrxID: {self.transaction_id.bkash_trx_id}, Amount: {self.amount}")

            response = api_client.refund_transaction(
                payment_id=self.transaction_id.bkash_payment_id,
                trx_id=self.transaction_id.bkash_trx_id,
                refund_amount=self.amount,
                sku=self.sku or '',
                reason=self.reason
            )

            if response.get('refundTransactionStatus') == 'Completed':
                # Refund successful
                self.write({
                    'state': 'completed',
                    'refund_trx_id': response.get('refundTrxId'),
                    'completed_time': datetime.now(),
                })

                # Log success message in chatter
                self.message_post(
                    body=_(
                        "<b>Refund Completed Successfully</b><br/>"
                        "Refund TrxID: %(refund_trx_id)s<br/>"
                        "Original TrxID: %(original_trx_id)s<br/>"
                        "Refund Amount: %(amount)s %(currency)s<br/>"
                        "Completed Time: %(completed_time)s"
                    ) % {
                        'refund_trx_id': response.get('refundTrxId'),
                        'original_trx_id': response.get('originalTrxId'),
                        'amount': response.get('refundAmount'),
                        'currency': response.get('currency', 'BDT'),
                        'completed_time': response.get('completedTime'),
                    },
                    message_type='notification',
                )

                _logger.info(f"Refund {self.refund_trx_id} completed successfully")
                return {'success': True}

            else:
                # Refund failed
                error_msg = response.get('errorMessageEn', 'Unknown error')
                self.write({
                    'state': 'failed',
                    'error_code': response.get('externalCode'),
                    'error_message': error_msg,
                    'internal_code': response.get('internalCode'),
                })

                # Log error in chatter
                self.message_post(
                    body=_(
                        "<b>Refund Failed</b><br/>"
                        "Error Code: %(error_code)s<br/>"
                        "Error Message: %(error_message)s"
                    ) % {
                        'error_code': response.get('externalCode', 'N/A'),
                        'error_message': error_msg,
                    },
                    message_type='notification',
                )

                _logger.error(f"Refund processing failed: {error_msg}")
                return {'success': False, 'error': error_msg}

        except Exception as e:
            error_msg = str(e)
            self.write({
                'state': 'failed',
                'error_message': error_msg,
            })

            _logger.error(f"Exception during refund processing: {error_msg}")
            return {'success': False, 'error': error_msg}

    def check_refund_status(self):
        """Check refund status with bKash."""
        self.ensure_one()

        try:
            from odoo.addons.dbsl_payment_bkash.bkash.refund import BkashRefundAPI

            api_client = BkashRefundAPI(
                is_sandbox=self.provider_id.state == 'test',
                username=self.provider_id.bkash_username,
                password=self.provider_id.bkash_password,
                app_key=self.provider_id.bkash_app_key,
                app_secret=self.provider_id.bkash_app_secret
            )

            response = api_client.refund_status(
                payment_id=self.transaction_id.bkash_payment_id,
                trx_id=self.transaction_id.bkash_trx_id
            )

            if response.get('originalTrxId'):
                # Find our refund in the response
                refund_transactions = response.get('refundTransactions', [])
                for refund_tx in refund_transactions:
                    if refund_tx.get('refundTrxId') == self.refund_trx_id:
                        # Update status based on bKash response
                        bkash_status = refund_tx.get('refundTransactionStatus', '').lower()

                        if bkash_status == 'completed':
                            self.write({
                                'state': 'completed',
                                'completed_time': refund_tx.get('completedTime'),
                            })
                        elif bkash_status == 'failed':
                            self.write({'state': 'failed'})

                        _logger.info(f"Refund {self.refund_trx_id} status updated to {bkash_status}")
                        return True

                _logger.warning(f"Refund {self.refund_trx_id} not found in status response")
                return False
            else:
                error_msg = response.get('errorMessageEn', 'Unknown error')
                _logger.error(f"Refund status check failed: {error_msg}")
                return False

        except Exception as e:
            _logger.error(f"Exception during refund status check: {str(e)}")
            return False

    def action_retry_refund(self):
        """Retry failed refund."""
        self.ensure_one()

        if self.state != 'failed':
            raise ValidationError(_("Only failed refunds can be retried"))

        if self.is_manual:
            raise ValidationError(_("Manual refunds cannot be retried via API"))

        self.write({'state': 'processing'})
        result = self._process_bkash_refund()

        if result['success']:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Refund Retry'),
                    'message': _('Refund processed successfully'),
                    'type': 'success',
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Refund Retry'),
                    'message': _('Refund failed: %s') % result['error'],
                    'type': 'danger',
                }
            }

    def action_process_manual_refund(self):
        """Process manual refund via bKash API."""
        self.ensure_one()

        if not self.is_manual:
            raise ValidationError(_("This action is only for manual refunds"))

        if self.state == 'completed':
            raise ValidationError(_("Refund is already completed"))

        # Validate required fields
        if not self.original_trx_id:
            raise ValidationError(_("Please enter the Original Transaction ID"))

        if not self.amount or self.amount <= 0:
            raise ValidationError(_("Please enter a valid refund amount"))

        if not self.reason:
            raise ValidationError(_("Please enter the refund reason"))

        # Get payment_id - try multiple sources
        payment_id = None

        # Source 1: From linked transaction
        if self.transaction_id and self.transaction_id.bkash_payment_id:
            payment_id = self.transaction_id.bkash_payment_id
            _logger.info(f"Using Payment ID from linked transaction: {payment_id}")

        # Source 2: Try to find transaction by original_trx_id
        elif self.original_trx_id:
            transaction = self.env['payment.transaction'].search([
                ('bkash_trx_id', '=', self.original_trx_id),
                ('provider_code', '=', 'bkash')
            ], limit=1)

            if transaction and transaction.bkash_payment_id:
                payment_id = transaction.bkash_payment_id
                self.transaction_id = transaction.id
                _logger.info(f"Found Payment ID from transaction search: {payment_id}")

        # Source 3: Use manual payment ID
        if not payment_id and self.manual_payment_id:
            payment_id = self.manual_payment_id.strip()
            _logger.info(f"Using manually entered Payment ID: {payment_id}")

        # No payment ID found - provide helpful error message
        if not payment_id:
            raise ValidationError(_(
                "❌ Payment ID Required for Refund\n\n"
                "Transaction ID: %s\n\n"
                "⚠️ This transaction was not created via website (likely QR/USSD/Bank payment), "
                "so the Payment ID is not stored in the system.\n\n"
                "📋 How to find Payment ID:\n"
                "1. Login to bKash Merchant Panel (https://merchant.bka.sh)\n"
                "2. Go to 'Transaction History' or 'Reports'\n"
                "3. Search for Transaction ID: %s\n"
                "4. Copy the 'Payment ID' from transaction details\n"
                "5. Paste it in the 'Payment ID (Manual Entry)' field above\n\n"
                "💡 Payment ID format: TR0001xxxxxxxxxxxxxxx\n\n"
                "Note: Both Transaction ID and Payment ID are required by bKash API for refunds."
            ) % (self.original_trx_id, self.original_trx_id))

        # Set state to processing
        self.write({'state': 'processing'})

        # Process via bKash API
        try:
            from odoo.addons.dbsl_payment_bkash.bkash.refund import BkashRefundAPI

            # Get provider - either from linked transaction or default bKash provider
            if self.transaction_id:
                provider = self.transaction_id.provider_id
            else:
                provider = self.env['payment.provider'].search([
                    ('code', '=', 'bkash'),
                    ('state', 'in', ['enabled', 'test'])
                ], limit=1)

                if not provider:
                    raise ValidationError(_("No active bKash payment provider found"))

                self.provider_id = provider.id

            api_client = BkashRefundAPI(
                is_sandbox=provider.state == 'test',
                username=provider.bkash_username,
                password=provider.bkash_password,
                app_key=provider.bkash_app_key,
                app_secret=provider.bkash_app_secret
            )

            response = api_client.refund_transaction(
                payment_id=payment_id,
                trx_id=self.original_trx_id,
                refund_amount=self.amount,
                sku=self.sku or '',
                reason=self.reason
            )

            if response.get('refundTransactionStatus') == 'Completed':
                # Refund successful
                self.write({
                    'state': 'completed',
                    'refund_trx_id': response.get('refundTrxId'),
                    'completed_time': datetime.now(),
                })

                # Log success in chatter
                self.message_post(
                    body=_(
                        "<b>Manual Refund Processed Successfully</b><br/>"
                        "Refund TrxID: %(refund_trx_id)s<br/>"
                        "Original TrxID: %(original_trx_id)s<br/>"
                        "Refund Amount: %(amount)s %(currency)s<br/>"
                        "Completed Time: %(completed_time)s"
                    ) % {
                        'refund_trx_id': response.get('refundTrxId'),
                        'original_trx_id': response.get('originalTrxId'),
                        'amount': response.get('refundAmount'),
                        'currency': response.get('currency', 'BDT'),
                        'completed_time': response.get('completedTime'),
                    },
                    message_type='notification',
                )

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Refund Processed'),
                        'message': _('Refund TrxID: %s') % response.get('refundTrxId'),
                        'type': 'success',
                    }
                }
            else:
                # Refund failed
                error_msg = response.get('errorMessageEn', 'Unknown error')
                self.write({
                    'state': 'failed',
                    'error_code': response.get('externalCode'),
                    'error_message': error_msg,
                })

                # Log error in chatter
                self.message_post(
                    body=_(
                        "<b>Manual Refund Failed</b><br/>"
                        "Error Code: %(error_code)s<br/>"
                        "Error Message: %(error_message)s"
                    ) % {
                        'error_code': response.get('externalCode', 'N/A'),
                        'error_message': error_msg,
                    },
                    message_type='notification',
                )

                raise ValidationError(_("Refund failed: %s") % error_msg)

        except Exception as e:
            error_msg = str(e)
            self.write({
                'state': 'failed',
                'error_message': error_msg,
            })
            raise ValidationError(_("Refund processing failed: %s") % error_msg)

    @api.model
    def cleanup_old_refunds(self):
        """Cleanup old failed refund records (to be called by cron)."""
        # Delete failed refunds older than 30 days
        thirty_days_ago = datetime.now() - timedelta(days=30)

        old_refunds = self.search([
            ('state', '=', 'failed'),
            ('create_date', '<', thirty_days_ago),
        ])

        count = len(old_refunds)
        old_refunds.unlink()

        _logger.info(f"Cleaned up {count} old failed refund records")


class BkashRefundWizard(models.TransientModel):
    """Wizard for creating bKash refunds."""
    _name = 'bkash.refund.wizard'
    _description = 'bKash Refund Wizard'

    transaction_id = fields.Many2one(
        'payment.transaction',
        string="Transaction",
        required=True,
        domain=[('provider_code', '=', 'bkash')]
    )

    amount = fields.Monetary(
        string="Refund Amount",
        currency_field='currency_id',
        required=True
    )

    max_amount = fields.Monetary(
        string="Maximum Refundable Amount",
        currency_field='currency_id',
        readonly=True
    )

    currency_id = fields.Many2one(
        'res.currency',
        string="Currency",
        default=lambda self: self.env.company.currency_id,
    )

    reason = fields.Text(
        string="Refund Reason",
        required=True
    )

    sku = fields.Char(
        string="SKU/Product Code"
    )

    @api.constrains('amount', 'max_amount')
    def _check_amount(self):
        """Validate refund amount."""
        for wizard in self:
            if wizard.amount > wizard.max_amount:
                raise ValidationError(
                    _("Refund amount cannot exceed maximum refundable amount")
                )

    def action_process_refund(self):
        """Process the refund."""
        self.ensure_one()

        result = self.env['bkash.refund'].create_refund(
            transaction_id=self.transaction_id.id,
            amount=self.amount,
            reason=self.reason,
            sku=self.sku
        )

        if result['success']:
            # Refresh transaction view and show notification
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Refund Processed'),
                    'message': _('Refund TrxID: %s - Amount: %s BDT') % (
                        result.get('refund_trx_id', 'N/A'),
                        self.amount
                    ),
                    'type': 'success',
                    'next': {
                        'type': 'ir.actions.act_window_close',
                    }
                }
            }
        else:
            raise ValidationError(_("Refund failed: %s") % result['error'])


class BkashRefundStatusWizard(models.TransientModel):
    """Wizard for displaying bKash refund status."""
    _name = 'bkash.refund.status.wizard'
    _description = 'bKash Refund Status Display'

    transaction_id = fields.Many2one(
        'payment.transaction',
        string="Transaction",
        readonly=True
    )

    original_trx_id = fields.Char(
        string="Original Transaction ID",
        readonly=True
    )

    original_amount = fields.Float(
        string="Original Amount",
        readonly=True
    )

    original_completed_time = fields.Char(
        string="Original Completed Time",
        readonly=True
    )

    refund_status_html = fields.Html(
        string="Refund Status",
        compute='_compute_refund_status_html'
    )

    @api.depends('transaction_id')
    def _compute_refund_status_html(self):
        """Build HTML display for refund transactions."""
        for wizard in self:
            # Get refund data from context
            refund_transactions = self.env.context.get('refund_transactions_data', [])

            html_lines = []

            if refund_transactions:
                # Use CSS classes for theme-aware styling
                html_lines.append("<style>")
                html_lines.append(".refund_table { width: 100%; border-collapse: collapse; margin-top: 10px; }")
                html_lines.append(".refund_table th { background-color: var(--o-view-background-color, #875A7B); color: var(--o-view-color, white); padding: 12px; text-align: left; border: 1px solid var(--border-color, #dee2e6); }")
                html_lines.append(".refund_table td { padding: 10px; border: 1px solid var(--border-color, #dee2e6); }")
                html_lines.append(".refund_table tbody tr { background-color: var(--o-view-background-color, transparent); }")
                html_lines.append(".refund_table tbody tr:hover { background-color: var(--o-list-hover-bg, rgba(0,0,0,0.05)); }")
                html_lines.append(".status_badge { padding: 4px 8px; border-radius: 4px; font-weight: bold; display: inline-block; }")
                html_lines.append(".status_completed { background-color: #28a745; color: white; }")
                html_lines.append(".status_failed { background-color: #dc3545; color: white; }")
                html_lines.append(".status_other { background-color: #ffc107; color: #000; }")
                html_lines.append(".refund_summary { margin-top: 15px; opacity: 0.8; font-size: 0.9em; }")
                html_lines.append(".no_refunds_box { padding: 20px; background-color: #fff3cd; border: 1px solid #ffc107; border-radius: 4px; }")
                html_lines.append(".no_refunds_text { margin: 0; color: #856404; }")
                html_lines.append("</style>")

                html_lines.append("<table class='refund_table'>")
                html_lines.append("<thead>")
                html_lines.append("<tr>")
                html_lines.append("<th>Refund TrxID</th>")
                html_lines.append("<th>Status</th>")
                html_lines.append("<th style='text-align: right;'>Amount</th>")
                html_lines.append("<th>Completed Time</th>")
                html_lines.append("</tr>")
                html_lines.append("</thead>")
                html_lines.append("<tbody>")

                for refund in refund_transactions:
                    status = refund.get('refundTransactionStatus', 'N/A')
                    # Color code the status with CSS classes
                    if status == 'Completed':
                        status_class = 'status_completed'
                    elif status == 'Failed':
                        status_class = 'status_failed'
                    else:
                        status_class = 'status_other'

                    status_badge = f'<span class="status_badge {status_class}">{status}</span>'

                    html_lines.append("<tr>")
                    html_lines.append(f"<td><strong>{refund.get('refundTrxId', 'N/A')}</strong></td>")
                    html_lines.append(f"<td>{status_badge}</td>")
                    html_lines.append(f"<td style='text-align: right;'><strong>{refund.get('refundAmount', 'N/A')} BDT</strong></td>")
                    html_lines.append(f"<td>{refund.get('completedTime', 'N/A')}</td>")
                    html_lines.append("</tr>")

                html_lines.append("</tbody>")
                html_lines.append("</table>")
                html_lines.append(f"<p class='refund_summary'><strong>Total Refunds:</strong> {len(refund_transactions)}</p>")
            else:
                html_lines.append("<div class='no_refunds_box'>")
                html_lines.append("<p class='no_refunds_text'><strong>ℹ️ No refund transactions found</strong></p>")
                html_lines.append("<p class='no_refunds_text' style='margin-top: 5px; font-size: 0.9em;'>This transaction has not been refunded yet.</p>")
                html_lines.append("</div>")

            wizard.refund_status_html = ''.join(html_lines)