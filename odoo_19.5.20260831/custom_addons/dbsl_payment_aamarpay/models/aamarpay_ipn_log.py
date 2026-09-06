"""
aamarPay IPN (Instant Payment Notification) Log Model

Stores IPN notifications from aamarPay webhook.
"""

import logging
import json
from odoo import fields, models, api, _

_logger = logging.getLogger(__name__)


class AamarpayIpnLog(models.Model):
    """Model to log aamarPay IPN notifications."""
    _name = 'aamarpay.ipn.log'
    _description = 'aamarPay IPN Notification Log'
    _order = 'create_date desc'

    name = fields.Char(
        string="IPN ID",
        required=True,
        default=lambda self: _('New'),
        readonly=True
    )

    transaction_id = fields.Many2one(
        'payment.transaction',
        string="Payment Transaction",
        help="Related Odoo payment transaction"
    )

    # aamarPay Fields
    pg_txnid = fields.Char(string="aamarPay Transaction ID", index=True)
    mer_txnid = fields.Char(string="Merchant Transaction ID", index=True)
    pay_status = fields.Char(string="Payment Status")
    status_code = fields.Char(string="Status Code")
    status_title = fields.Char(string="Status Title")

    amount = fields.Float(string="Amount")
    amount_bdt = fields.Float(string="Amount BDT")
    rec_amount = fields.Float(string="Received Amount")
    processing_charge = fields.Float(string="Processing Charge")
    processing_ratio = fields.Float(string="Processing Ratio")

    payment_type = fields.Char(string="Payment Type")
    payment_processor = fields.Char(string="Payment Processor")
    bank_trxid = fields.Char(string="Bank Transaction ID")
    cardnumber = fields.Char(string="Card Number")
    approval_code = fields.Char(string="Approval Code")

    # Customer Info
    cus_name = fields.Char(string="Customer Name")
    cus_email = fields.Char(string="Customer Email")
    cus_phone = fields.Char(string="Customer Phone")

    # Dates
    payment_date = fields.Datetime(string="Payment Date")
    date_processed = fields.Datetime(string="Processed Date")

    # Full Payload
    ipn_payload = fields.Text(
        string="Full IPN Payload",
        help="Complete JSON payload from aamarPay webhook"
    )

    # Processing
    is_processed = fields.Boolean(
        string="Processed",
        default=False,
        help="Whether this IPN has been processed"
    )

    error_message = fields.Text(string="Error Message")

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to generate sequence."""
        for vals in vals_list:
            if vals.get('name', _('New')) == _('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code('aamarpay.ipn.log') or _('New')
        return super().create(vals_list)

    @api.model
    def process_ipn_notification(self, data):
        """Process IPN notification from aamarPay webhook."""
        from datetime import datetime

        _logger.info(f"aamarPay IPN: Received notification: {data}")

        # Parse dates
        payment_date = None
        if data.get('date'):
            try:
                payment_date = datetime.strptime(data.get('date'), '%Y-%m-%d %H:%M:%S')
            except:
                pass

        date_processed = None
        if data.get('date_processed'):
            try:
                date_processed = datetime.strptime(data.get('date_processed'), '%Y-%m-%d %H:%M:%S')
            except:
                pass

        # Create IPN log
        ipn_log = self.create({
            'pg_txnid': data.get('pg_txnid'),
            'mer_txnid': data.get('mer_txnid'),
            'pay_status': data.get('pay_status'),
            'status_code': data.get('status_code'),
            'status_title': data.get('status_title'),
            'amount': float(data.get('amount', 0)),
            'amount_bdt': float(data.get('amount_bdt', 0)),
            'rec_amount': float(data.get('rec_amount', 0)),
            'processing_charge': float(data.get('processing_charge', 0)),
            'processing_ratio': float(data.get('processing_ratio', 0)),
            'payment_type': data.get('payment_type'),
            'payment_processor': data.get('payment_processor'),
            'bank_trxid': data.get('bank_trxid'),
            'cardnumber': data.get('cardnumber'),
            'approval_code': data.get('approval_code'),
            'cus_name': data.get('cus_name'),
            'cus_email': data.get('cus_email'),
            'cus_phone': data.get('cus_phone'),
            'payment_date': payment_date,
            'date_processed': date_processed,
            'ipn_payload': json.dumps(data, indent=2),
        })

        # Try to find and update transaction
        try:
            tx = self.env['payment.transaction'].sudo().search([
                ('reference', '=', data.get('mer_txnid')),
                ('provider_code', '=', 'aamarpay')
            ], limit=1)

            if tx:
                ipn_log.transaction_id = tx.id
                # Process the notification on the transaction
                tx._process_notification_data(data)
                ipn_log.is_processed = True
                _logger.info(f"aamarPay IPN: Processed for transaction {tx.reference}")
            else:
                _logger.warning(f"aamarPay IPN: No transaction found for {data.get('mer_txnid')}")

        except Exception as e:
            error_msg = f"Error processing IPN: {str(e)}"
            _logger.error(f"aamarPay IPN: {error_msg}")
            ipn_log.error_message = error_msg

        return ipn_log

    def action_reprocess(self):
        """Reprocess IPN notification."""
        self.ensure_one()

        if self.ipn_payload:
            try:
                data = json.loads(self.ipn_payload)

                # Find transaction
                tx = self.env['payment.transaction'].sudo().search([
                    ('reference', '=', data.get('mer_txnid')),
                    ('provider_code', '=', 'aamarpay')
                ], limit=1)

                if tx:
                    tx._process_notification_data(data)
                    self.write({
                        'transaction_id': tx.id,
                        'is_processed': True,
                        'error_message': False,
                    })
                    return {
                        'type': 'ir.actions.client',
                        'tag': 'display_notification',
                        'params': {
                            'title': _('IPN Reprocessed'),
                            'message': _('IPN notification has been reprocessed successfully.'),
                            'type': 'success',
                        }
                    }
                else:
                    raise Exception(f"No transaction found for {data.get('mer_txnid')}")

            except Exception as e:
                self.error_message = str(e)
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Reprocess Failed'),
                        'message': str(e),
                        'type': 'danger',
                    }
                }
