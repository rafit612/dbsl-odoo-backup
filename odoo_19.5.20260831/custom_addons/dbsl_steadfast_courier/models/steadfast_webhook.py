from odoo import models, fields, api, _
from odoo.http import request
import json
import logging
from datetime import timedelta

_logger = logging.getLogger(__name__)


class SteadfastWebhook(models.Model):
    _name = 'steadfast.webhook'
    _description = 'Steadfast Webhook Management'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    name = fields.Char(string='Webhook Name', required=True)
    webhook_type = fields.Selection([
        ('status_update', 'Status Update'),
        ('delivery_confirmation', 'Delivery Confirmation'),
        ('return_request', 'Return Request'),
        ('balance_update', 'Balance Update')
    ], string='Webhook Type', required=True, tracking=True)

    # Webhook data
    external_id = fields.Char(string='External ID', help="ID from external system")
    consignment_id = fields.Many2one('steadfast.consignment', string='Consignment')
    tracking_code = fields.Char(string='Tracking Code')
    invoice_reference = fields.Char(string='Invoice Reference')

    # Status information
    old_status = fields.Char(string='Old Status')
    new_status = fields.Char(string='New Status')
    status_message = fields.Text(string='Status Message')

    # Webhook metadata
    received_at = fields.Datetime(string='Received At', default=fields.Datetime.now)
    processed = fields.Boolean(string='Processed', default=False, tracking=True)
    processed_at = fields.Datetime(string='Processed At')
    error_message = fields.Text(string='Error Message')

    # Raw data
    raw_data = fields.Text(string='Raw Webhook Data')
    headers = fields.Text(string='Request Headers')

    # Configuration
    config_id = fields.Many2one('steadfast.configuration', string='Configuration')
    company_id = fields.Many2one('res.company', string='Company', required=True,
                                default=lambda self: self.env.company)

    def process_webhook(self):
        """Process the webhook data"""
        self.ensure_one()

        if self.processed:
            _logger.warning(f"Webhook {self.id} already processed")
            return

        try:
            if self.webhook_type == 'status_update':
                self._process_status_update()
            elif self.webhook_type == 'delivery_confirmation':
                self._process_delivery_confirmation()
            elif self.webhook_type == 'return_request':
                self._process_return_request()
            elif self.webhook_type == 'balance_update':
                self._process_balance_update()

            self.write({
                'processed': True,
                'processed_at': fields.Datetime.now()
            })

            self.message_post(
                body=_("Webhook processed successfully"),
                subject=_("Webhook Processed")
            )

        except Exception as e:
            error_msg = str(e)
            _logger.error(f"Failed to process webhook {self.id}: {error_msg}")

            self.write({
                'error_message': error_msg
            })

            self.message_post(
                body=_("Failed to process webhook: %s") % error_msg,
                subject=_("Webhook Error")
            )

            raise

    def _process_status_update(self):
        """Process status update webhook"""
        consignment = self._find_consignment()
        if not consignment:
            # Try to find and update log consignment instead
            self._process_log_consignment_update()
            return

        old_status = consignment.delivery_status
        new_status = self.new_status

        if old_status != new_status:
            consignment.write({
                'delivery_status': new_status,
                'last_status_sync': fields.Datetime.now(),
                'updated_at': fields.Datetime.now(),
            })

            # Update consignment state based on status
            if new_status in ['delivered', 'partial_delivered']:
                consignment.write({
                    'state': 'delivered',
                    'delivered_date': fields.Datetime.now()
                })
            elif new_status == 'cancelled':
                consignment.write({'state': 'cancelled'})
            elif new_status in ['pending', 'in_review', 'hold']:
                consignment.write({'state': 'in_transit'})

            # Notify customer if enabled
            if consignment.config_id.notify_customers:
                consignment._notify_customer_status_change(old_status, new_status)

            # Update sale order status
            if consignment.sale_order_id:
                consignment.sale_order_id.action_update_steadfast_status()

            _logger.info(f"Status updated for consignment {consignment.id}: {old_status} -> {new_status}")

    def _process_delivery_confirmation(self):
        """Process delivery confirmation webhook"""
        consignment = self._find_consignment()
        if not consignment:
            raise ValueError("Consignment not found for delivery confirmation")

        # Mark as delivered
        consignment.write({
            'delivery_status': 'delivered',
            'state': 'delivered',
            'delivered_date': fields.Datetime.now(),
            'last_status_sync': fields.Datetime.now(),
        })

        # Update sale order
        if consignment.sale_order_id:
            consignment.sale_order_id.steadfast_integration_status = 'delivered'

        # Create delivery confirmation activity
        consignment.activity_schedule(
            'mail.mail_activity_data_todo',
            summary=_("Delivery Confirmed"),
            note=_("Consignment %s has been delivered successfully") % consignment.display_name,
            user_id=self.env.user.id
        )

    def _process_return_request(self):
        """Process return request webhook"""
        consignment = self._find_consignment()
        if not consignment:
            raise ValueError("Consignment not found for return request")

        # Create return request record
        return_request = self.env['steadfast.return.request'].create({
            'consignment_id': consignment.id,
            'steadfast_consignment_id': consignment.consignment_id,
            'tracking_code': consignment.tracking_code,
            'invoice_reference': consignment.invoice_reference,
            'reason': self.status_message or 'Return request via webhook',
            'type': 'return',
            'status': 'pending',
            'config_id': consignment.config_id.id,
        })

        consignment.message_post(
            body=_("Return request created via webhook: %s") % return_request.name,
            subject=_("Return Request")
        )

    def _process_balance_update(self):
        """Process balance update webhook"""
        if not self.config_id:
            raise ValueError("Configuration not found for balance update")

        try:
            # Parse balance from raw data
            webhook_data = json.loads(self.raw_data) if self.raw_data else {}
            new_balance = webhook_data.get('current_balance', 0)

            old_balance = self.config_id.current_balance
            self.config_id.write({
                'current_balance': new_balance,
                'last_balance_update': fields.Datetime.now(),
            })

            # Log balance change
            self.config_id.message_post(
                body=_("Balance updated via webhook: %.2f -> %.2f") % (old_balance, new_balance),
                subject=_("Balance Update")
            )

        except Exception as e:
            raise ValueError(f"Failed to process balance update: {str(e)}")

    def _find_consignment(self):
        """Find consignment based on available identifiers"""
        domain = []

        if self.consignment_id:
            return self.consignment_id

        if self.tracking_code:
            domain = [('tracking_code', '=', self.tracking_code)]
        elif self.external_id:
            domain = [('consignment_id', '=', self.external_id)]
        elif self.invoice_reference:
            domain = [('invoice_reference', '=', self.invoice_reference)]

        if domain:
            return self.env['steadfast.consignment'].search(domain, limit=1)

        return None

    def _process_log_consignment_update(self):
        """Process webhook update for log consignments (external tracking)"""
        try:
            # Find log consignment by identifiers
            log_consignment = self._find_log_consignment()

            if not log_consignment:
                _logger.info(f"No log consignment found for webhook {self.id}, creating new one")
                # Create new log consignment from webhook data
                self._create_log_consignment_from_webhook()
                return

            # Update existing log consignment
            update_data = {
                'last_status_update': fields.Datetime.now(),
                'source_type': 'webhook'
            }

            if self.new_status:
                # Map webhook status to internal status
                mapped_status = self._map_webhook_status(self.new_status)
                update_data['status'] = mapped_status

            if self.status_message:
                update_data['tracking_message'] = self.status_message

            # Extract additional data from raw webhook data
            if self.raw_data:
                try:
                    raw_data = json.loads(self.raw_data)

                    # Update COD amount if provided
                    if 'cod_amount' in raw_data:
                        try:
                            update_data['cod_amount'] = float(raw_data['cod_amount'])
                        except (ValueError, TypeError):
                            pass

                    # Update delivery charge if provided
                    if 'delivery_charge' in raw_data:
                        try:
                            update_data['delivery_charge'] = float(raw_data['delivery_charge'])
                        except (ValueError, TypeError):
                            pass

                    # Fill missing identifiers
                    if 'consignment_id' in raw_data and not log_consignment.consignment_id:
                        update_data['consignment_id'] = str(raw_data['consignment_id'])

                    if 'invoice' in raw_data and not log_consignment.invoice_id:
                        update_data['invoice_id'] = raw_data['invoice']

                except json.JSONDecodeError:
                    pass

            # Write updates
            log_consignment.write(update_data)

            # Update stage based on new status
            if 'status' in update_data:
                log_consignment._update_stage_from_status()

            _logger.info(f"Updated log consignment {log_consignment.id} from webhook {self.id}")

        except Exception as e:
            _logger.error(f"Failed to process log consignment update for webhook {self.id}: {str(e)}")
            raise

    def _find_log_consignment(self):
        """Find log consignment based on available identifiers"""
        domain = []

        # Search by consignment ID
        if self.external_id:
            domain = [('consignment_id', '=', str(self.external_id))]
            log_consignment = self.env['steadfast.log.consignment'].search(domain, limit=1)
            if log_consignment:
                return log_consignment

        # Search by tracking code
        if self.tracking_code:
            domain = [('tracking_code', '=', self.tracking_code)]
            log_consignment = self.env['steadfast.log.consignment'].search(domain, limit=1)
            if log_consignment:
                return log_consignment

        # Search by invoice reference
        if self.invoice_reference:
            domain = [('invoice_id', '=', self.invoice_reference)]
            log_consignment = self.env['steadfast.log.consignment'].search(domain, limit=1)
            if log_consignment:
                return log_consignment

        return None

    def _create_log_consignment_from_webhook(self):
        """Create new log consignment from webhook data"""
        try:
            # Parse raw data for additional information
            additional_data = {}
            if self.raw_data:
                try:
                    raw_data = json.loads(self.raw_data)
                    additional_data = {
                        'cod_amount': float(raw_data.get('cod_amount', 0)),
                        'delivery_charge': float(raw_data.get('delivery_charge', 0)),
                    }
                except (json.JSONDecodeError, ValueError, TypeError):
                    pass

            # Create log consignment
            log_data = {
                'consignment_id': str(self.external_id) if self.external_id else '',
                'invoice_id': self.invoice_reference or '',
                'tracking_code': self.tracking_code or '',
                'status': self._map_webhook_status(self.new_status) if self.new_status else 'unknown',
                'tracking_message': self.status_message or 'Created from webhook',
                'last_status_update': fields.Datetime.now(),
                'source_type': 'webhook',
                'auto_check_enabled': True,
                **additional_data
            }

            # Get default configuration
            config = self.env['steadfast.configuration'].search([
                ('active', '=', True),
                ('company_id', '=', self.company_id.id)
            ], limit=1)

            if config:
                log_data['steadfast_config_id'] = config.id

            log_consignment = self.env['steadfast.log.consignment'].create(log_data)

            _logger.info(f"Created new log consignment {log_consignment.id} from webhook {self.id}")

            return log_consignment

        except Exception as e:
            _logger.error(f"Failed to create log consignment from webhook {self.id}: {str(e)}")
            raise

    def _map_webhook_status(self, webhook_status):
        """Map webhook status to internal log consignment status"""
        if not webhook_status:
            return 'unknown'

        status_mapping = {
            'pending': 'pending',
            'in_review': 'in_review',
            'approved': 'approved',
            'hold': 'hold',
            'partial_delivered': 'partial_delivered',
            'delivered': 'delivered',
            'cancelled': 'cancelled',
            'unknown': 'unknown'
        }

        return status_mapping.get(webhook_status.lower(), 'unknown')

    @api.model
    def create_from_webhook_data(self, webhook_data, headers=None):
        """Create webhook record from incoming webhook data"""
        try:
            # Parse webhook data
            if isinstance(webhook_data, str):
                webhook_data = json.loads(webhook_data)

            # Determine webhook type
            webhook_type = webhook_data.get('type', 'status_update')
            if 'status' in webhook_data:
                webhook_type = 'status_update'
            elif 'delivered' in webhook_data:
                webhook_type = 'delivery_confirmation'
            elif 'return' in webhook_data:
                webhook_type = 'return_request'
            elif 'balance' in webhook_data:
                webhook_type = 'balance_update'

            # Create webhook record
            webhook = self.create({
                'name': f"Webhook {webhook_type} - {fields.Datetime.now()}",
                'webhook_type': webhook_type,
                'external_id': webhook_data.get('consignment_id'),
                'tracking_code': webhook_data.get('tracking_code'),
                'invoice_reference': webhook_data.get('invoice'),
                'old_status': webhook_data.get('old_status'),
                'new_status': webhook_data.get('status') or webhook_data.get('delivery_status'),
                'status_message': webhook_data.get('message'),
                'raw_data': json.dumps(webhook_data, indent=2),
                'headers': json.dumps(headers or {}, indent=2),
            })

            # Process immediately
            webhook.process_webhook()

            return webhook

        except Exception as e:
            _logger.error(f"Failed to create webhook from data: {str(e)}")
            raise

    @api.model
    def create_from_webhook_data_v2(self, webhook_data, headers=None):
        """Create webhook record from incoming v2 webhook data (official API format)"""
        try:
            # Parse webhook data
            if isinstance(webhook_data, str):
                webhook_data = json.loads(webhook_data)

            # Determine webhook type based on notification_type
            notification_type = webhook_data.get('notification_type')
            webhook_type = 'status_update'  # Default

            if notification_type == 'delivery_status':
                webhook_type = 'status_update'
            elif notification_type == 'tracking_update':
                webhook_type = 'status_update'  # Both are treated as status updates

            # Extract cod_amount and delivery_charge as floats
            cod_amount = webhook_data.get('cod_amount', 0)
            delivery_charge = webhook_data.get('delivery_charge', 0)

            try:
                cod_amount = float(cod_amount) if cod_amount else 0.0
                delivery_charge = float(delivery_charge) if delivery_charge else 0.0
            except (ValueError, TypeError):
                cod_amount = 0.0
                delivery_charge = 0.0

            # Create webhook record
            webhook_name = f"Webhook v2 {notification_type} - {fields.Datetime.now()}"
            webhook = self.create({
                'name': webhook_name,
                'webhook_type': webhook_type,
                'external_id': str(webhook_data.get('consignment_id', '')),
                'tracking_code': webhook_data.get('tracking_code'),
                'invoice_reference': webhook_data.get('invoice'),
                'old_status': webhook_data.get('old_status'),
                'new_status': webhook_data.get('status'),
                'status_message': webhook_data.get('tracking_message', ''),
                'raw_data': json.dumps(webhook_data, indent=2),
                'headers': json.dumps(headers or {}, indent=2),
            })

            # Process immediately with v2 logic
            webhook._process_webhook_v2(webhook_data)

            return webhook

        except Exception as e:
            _logger.error(f"Failed to create v2 webhook from data: {str(e)}")
            raise

    def _process_webhook_v2(self, webhook_data):
        """Process v2 webhook data based on official API format"""
        try:
            notification_type = webhook_data.get('notification_type')

            if notification_type == 'delivery_status':
                self._process_delivery_status_v2(webhook_data)
            elif notification_type == 'tracking_update':
                self._process_tracking_update_v2(webhook_data)

            # Mark as processed
            self.write({
                'processed': True,
                'processed_at': fields.Datetime.now()
            })

            self.message_post(
                body=_("Webhook v2 processed successfully - Type: %s") % notification_type,
                subject=_("Webhook v2 Processed")
            )

        except Exception as e:
            error_msg = str(e)
            _logger.error(f"Failed to process v2 webhook {self.id}: {error_msg}")

            self.write({
                'error_message': error_msg
            })

            self.message_post(
                body=_("Failed to process v2 webhook: %s") % error_msg,
                subject=_("Webhook v2 Error")
            )
            raise

    def _process_delivery_status_v2(self, webhook_data):
        """Process delivery status update webhook v2"""
        consignment = self._find_consignment_v2(webhook_data)

        if not consignment:
            # Try to find and update log consignment instead
            self._process_log_consignment_update_v2(webhook_data)
            return

        old_status = consignment.delivery_status
        new_status = webhook_data.get('status')
        cod_amount = float(webhook_data.get('cod_amount', 0))
        delivery_charge = float(webhook_data.get('delivery_charge', 0))
        tracking_message = webhook_data.get('tracking_message', '')

        # Update consignment with new status and additional fields
        update_vals = {
            'delivery_status': new_status,
            'last_status_sync': fields.Datetime.now(),
            'updated_at': fields.Datetime.now(),
        }

        # Update COD amount if provided and different
        if cod_amount > 0 and consignment.cod_amount != cod_amount:
            update_vals['cod_amount'] = cod_amount

        # Update delivery charge if provided and different
        if delivery_charge > 0 and consignment.delivery_charge != delivery_charge:
            update_vals['delivery_charge'] = delivery_charge

        consignment.write(update_vals)

        # Update consignment state based on status
        if new_status in ['delivered', 'partial_delivered']:
            consignment.write({
                'state': 'delivered',
                'delivered_date': fields.Datetime.now()
            })
        elif new_status == 'cancelled':
            consignment.write({'state': 'cancelled'})
        elif new_status in ['pending', 'unknown']:
            consignment.write({'state': 'in_transit'})

        # Log the status change with tracking message
        consignment.message_post(
            body=_("Status updated via webhook v2: %s → %s<br/>Message: %s") % (old_status, new_status, tracking_message),
            subject=_("Delivery Status Update")
        )

        # Notify customer if enabled
        if consignment.config_id and consignment.config_id.notify_customers:
            consignment._notify_customer_status_change(old_status, new_status)

        # Update sale order status
        if consignment.sale_order_id:
            consignment.sale_order_id.action_update_steadfast_status()

        _logger.info(f"Status updated for consignment {consignment.id}: {old_status} -> {new_status} (COD: {cod_amount}, Delivery: {delivery_charge})")

    def _process_tracking_update_v2(self, webhook_data):
        """Process tracking update webhook v2"""
        consignment = self._find_consignment_v2(webhook_data)

        if not consignment:
            # Try to find and update log consignment instead
            self._process_log_consignment_tracking_update_v2(webhook_data)
            return

        tracking_message = webhook_data.get('tracking_message', '')

        # Update last sync time
        consignment.write({
            'last_status_sync': fields.Datetime.now(),
            'updated_at': fields.Datetime.now(),
        })

        # Log the tracking update
        consignment.message_post(
            body=_("Tracking update via webhook v2: %s") % tracking_message,
            subject=_("Tracking Update")
        )

        _logger.info(f"Tracking update for consignment {consignment.id}: {tracking_message}")

    def _process_log_consignment_tracking_update_v2(self, webhook_data):
        """Process tracking update for log consignments using v2 format"""
        try:
            # Find log consignment by identifiers
            log_consignment = self._find_log_consignment_v2(webhook_data)

            if not log_consignment:
                _logger.info(f"No log consignment found for tracking update webhook {self.id}, creating new one")
                # Create new log consignment from webhook data
                self._create_log_consignment_from_webhook_v2(webhook_data)
                return

            # Update tracking message and timestamp
            tracking_message = webhook_data.get('tracking_message', '')
            update_data = {
                'tracking_message': tracking_message,
                'last_status_update': fields.Datetime.now(),
                'source_type': 'webhook'
            }

            # Fill missing identifiers if provided
            consignment_id = webhook_data.get('consignment_id')
            if consignment_id and not log_consignment.consignment_id:
                update_data['consignment_id'] = str(consignment_id)

            invoice = webhook_data.get('invoice')
            if invoice and not log_consignment.invoice_id:
                update_data['invoice_id'] = invoice

            # Write updates
            log_consignment.write(update_data)

            _logger.info(f"Updated log consignment {log_consignment.id} tracking from webhook v2 {self.id}: {tracking_message}")

        except Exception as e:
            _logger.error(f"Failed to process log consignment tracking update v2 for webhook {self.id}: {str(e)}")
            raise

    def _process_log_consignment_update_v2(self, webhook_data):
        """Process webhook update for log consignments using v2 format"""
        try:
            # Find log consignment by identifiers
            log_consignment = self._find_log_consignment_v2(webhook_data)

            if not log_consignment:
                _logger.info(f"No log consignment found for webhook {self.id}, creating new one")
                # Create new log consignment from webhook data
                self._create_log_consignment_from_webhook_v2(webhook_data)
                return

            # Update existing log consignment
            update_data = {
                'last_status_update': fields.Datetime.now(),
                'source_type': 'webhook'
            }

            # Map webhook status to internal status
            new_status = webhook_data.get('status')
            if new_status:
                mapped_status = self._map_webhook_status(new_status)
                update_data['status'] = mapped_status

            # Update tracking message
            tracking_message = webhook_data.get('tracking_message')
            if tracking_message:
                update_data['tracking_message'] = tracking_message

            # Update COD amount if provided
            cod_amount = webhook_data.get('cod_amount', 0)
            try:
                cod_amount = float(cod_amount) if cod_amount else 0.0
                if cod_amount > 0:
                    update_data['cod_amount'] = cod_amount
            except (ValueError, TypeError):
                pass

            # Update delivery charge if provided
            delivery_charge = webhook_data.get('delivery_charge', 0)
            try:
                delivery_charge = float(delivery_charge) if delivery_charge else 0.0
                if delivery_charge > 0:
                    update_data['delivery_charge'] = delivery_charge
            except (ValueError, TypeError):
                pass

            # Fill missing identifiers
            consignment_id = webhook_data.get('consignment_id')
            if consignment_id and not log_consignment.consignment_id:
                update_data['consignment_id'] = str(consignment_id)

            invoice = webhook_data.get('invoice')
            if invoice and not log_consignment.invoice_id:
                update_data['invoice_id'] = invoice

            # Write updates
            log_consignment.write(update_data)

            # Update stage based on new status
            if 'status' in update_data:
                log_consignment._update_stage_from_status()

            _logger.info(f"Updated log consignment {log_consignment.id} from webhook v2 {self.id}")

        except Exception as e:
            _logger.error(f"Failed to process log consignment update v2 for webhook {self.id}: {str(e)}")
            raise

    def _find_log_consignment_v2(self, webhook_data):
        """Find log consignment based on v2 webhook data"""
        # Search by consignment ID
        consignment_id = webhook_data.get('consignment_id')
        if consignment_id:
            log_consignment = self.env['steadfast.log.consignment'].search([
                ('consignment_id', '=', str(consignment_id))
            ], limit=1)
            if log_consignment:
                return log_consignment

        # Search by invoice reference
        invoice = webhook_data.get('invoice')
        if invoice:
            log_consignment = self.env['steadfast.log.consignment'].search([
                ('invoice_id', '=', invoice)
            ], limit=1)
            if log_consignment:
                return log_consignment

        # Search by tracking code
        tracking_code = webhook_data.get('tracking_code')
        if tracking_code:
            log_consignment = self.env['steadfast.log.consignment'].search([
                ('tracking_code', '=', tracking_code)
            ], limit=1)
            if log_consignment:
                return log_consignment

        return None

    def _create_log_consignment_from_webhook_v2(self, webhook_data):
        """Create new log consignment from v2 webhook data"""
        try:
            # Extract financial data
            cod_amount = 0.0
            delivery_charge = 0.0

            try:
                cod_amount = float(webhook_data.get('cod_amount', 0))
            except (ValueError, TypeError):
                pass

            try:
                delivery_charge = float(webhook_data.get('delivery_charge', 0))
            except (ValueError, TypeError):
                pass

            # Create log consignment
            status = webhook_data.get('status', 'unknown')
            log_data = {
                'consignment_id': str(webhook_data.get('consignment_id', '')),
                'invoice_id': webhook_data.get('invoice', ''),
                'tracking_code': webhook_data.get('tracking_code', ''),
                'status': self._map_webhook_status(status),
                'tracking_message': webhook_data.get('tracking_message', 'Created from webhook'),
                'cod_amount': cod_amount,
                'delivery_charge': delivery_charge,
                'last_status_update': fields.Datetime.now(),
                'source_type': 'webhook',
                'auto_check_enabled': True,
            }

            # Get default configuration
            config = self.env['steadfast.configuration'].search([
                ('active', '=', True),
                ('company_id', '=', self.company_id.id)
            ], limit=1)

            if config:
                log_data['steadfast_config_id'] = config.id

            log_consignment = self.env['steadfast.log.consignment'].create(log_data)

            _logger.info(f"Created new log consignment {log_consignment.id} from webhook v2 {self.id}")

            return log_consignment

        except Exception as e:
            _logger.error(f"Failed to create log consignment from webhook v2 {self.id}: {str(e)}")
            raise

    def _find_consignment_v2(self, webhook_data):
        """Find consignment based on v2 webhook data"""
        # Try to find by consignment_id (external ID)
        consignment_id = webhook_data.get('consignment_id')
        if consignment_id:
            consignment = self.env['steadfast.consignment'].search([
                ('consignment_id', '=', str(consignment_id))
            ], limit=1)
            if consignment:
                return consignment

        # Try to find by invoice reference
        invoice = webhook_data.get('invoice')
        if invoice:
            consignment = self.env['steadfast.consignment'].search([
                ('invoice_reference', '=', invoice)
            ], limit=1)
            if consignment:
                return consignment

        # Try to find by tracking code if provided
        tracking_code = webhook_data.get('tracking_code')
        if tracking_code:
            consignment = self.env['steadfast.consignment'].search([
                ('tracking_code', '=', tracking_code)
            ], limit=1)
            if consignment:
                return consignment

        return None

    @api.model
    def cleanup_old_webhooks(self, days=30):
        """Clean up old processed webhooks"""
        cutoff_date = fields.Datetime.now() - timedelta(days=days)
        old_webhooks = self.search([
            ('processed', '=', True),
            ('create_date', '<', cutoff_date)
        ])

        count = len(old_webhooks)
        old_webhooks.unlink()

        _logger.info(f"Cleaned up {count} old webhook records")
        return count