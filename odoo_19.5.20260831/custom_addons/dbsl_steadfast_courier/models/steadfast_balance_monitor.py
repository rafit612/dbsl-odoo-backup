from odoo import models, fields, api, _
from odoo.exceptions import UserError
from datetime import datetime, timedelta
import logging

_logger = logging.getLogger(__name__)


class SteadfastBalanceMonitor(models.Model):
    _name = 'steadfast.balance.monitor'
    _description = 'Steadfast Balance Monitoring'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    name = fields.Char(string='Monitor Name', required=True, default='Balance Monitor')
    config_id = fields.Many2one('steadfast.configuration', string='Configuration', required=True)

    # Balance tracking
    current_balance = fields.Float(string='Current Balance', tracking=True)
    previous_balance = fields.Float(string='Previous Balance')
    balance_change = fields.Float(string='Balance Change', compute='_compute_balance_change', store=True)
    balance_change_percent = fields.Float(string='Change (%)', compute='_compute_balance_change', store=True)

    # Thresholds and alerts
    low_balance_threshold = fields.Float(string='Low Balance Threshold', default=1000.0,
                                        help="Alert when balance goes below this amount")
    critical_balance_threshold = fields.Float(string='Critical Balance Threshold', default=500.0,
                                             help="Critical alert when balance goes below this amount")

    # Alert settings
    enable_alerts = fields.Boolean(string='Enable Alerts', default=True)
    alert_email = fields.Char(string='Alert Email', help="Email to send balance alerts")
    alert_phone = fields.Char(string='Alert Phone', help="Phone number for SMS alerts")

    # Monitoring status
    last_check = fields.Datetime(string='Last Check', default=fields.Datetime.now)
    alert_status = fields.Selection([
        ('normal', 'Normal'),
        ('low', 'Low Balance'),
        ('critical', 'Critical Balance')
    ], string='Alert Status', default='normal', tracking=True)

    # Financial tracking
    total_cod_pending = fields.Float(string='Total COD Pending', compute='_compute_financial_summary')
    total_cod_delivered = fields.Float(string='Total COD Delivered', compute='_compute_financial_summary')
    estimated_balance_after_delivery = fields.Float(string='Estimated Balance After Delivery',
                                                    compute='_compute_financial_summary')

    # Company
    company_id = fields.Many2one('res.company', string='Company', required=True,
                                default=lambda self: self.env.company)

    @api.depends('current_balance', 'previous_balance')
    def _compute_balance_change(self):
        for monitor in self:
            monitor.balance_change = monitor.current_balance - monitor.previous_balance

            if monitor.previous_balance != 0:
                monitor.balance_change_percent = (monitor.balance_change / monitor.previous_balance) * 100
            else:
                monitor.balance_change_percent = 0.0

    @api.depends('config_id')
    def _compute_financial_summary(self):
        for monitor in self:
            if not monitor.config_id:
                monitor.total_cod_pending = 0.0
                monitor.total_cod_delivered = 0.0
                monitor.estimated_balance_after_delivery = 0.0
                continue

            # Calculate COD amounts
            consignments = self.env['steadfast.consignment'].search([
                ('config_id', '=', monitor.config_id.id),
                ('cod_amount', '>', 0)
            ])

            pending_consignments = consignments.filtered(lambda c: c.state != 'delivered')
            delivered_consignments = consignments.filtered(lambda c: c.state == 'delivered')

            monitor.total_cod_pending = sum(pending_consignments.mapped('cod_amount'))
            monitor.total_cod_delivered = sum(delivered_consignments.mapped('cod_amount'))

            # Estimate balance after all pending deliveries
            monitor.estimated_balance_after_delivery = monitor.current_balance + monitor.total_cod_pending

    def update_balance_from_api(self):
        """Update balance from Steadfast API"""
        self.ensure_one()

        try:
            from .steadfast_api import SteadfastAPI
            api = SteadfastAPI(self.config_id)
            new_balance = api.get_balance()

            # Store previous balance
            self.previous_balance = self.current_balance
            self.current_balance = new_balance
            self.last_check = fields.Datetime.now()

            # Update configuration balance
            self.config_id.write({
                'current_balance': new_balance,
                'last_balance_update': fields.Datetime.now(),
            })

            # Check alert conditions
            self._check_balance_alerts()

            self.message_post(
                body=_("Balance updated from API: %.2f BDT") % new_balance,
                subject=_("Balance Update")
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Balance Updated'),
                    'message': _('Current balance: %.2f BDT') % new_balance,
                    'type': 'success'
                }
            }

        except Exception as e:
            error_msg = str(e)
            _logger.error(f"Failed to update balance: {error_msg}")

            self.message_post(
                body=_("Failed to update balance: %s") % error_msg,
                subject=_("Balance Update Error")
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Update Failed'),
                    'message': _('Failed to update balance: %s') % error_msg,
                    'type': 'danger'
                }
            }

    def _check_balance_alerts(self):
        """Check balance against thresholds and send alerts"""
        self.ensure_one()

        if not self.enable_alerts:
            return

        old_status = self.alert_status
        new_status = 'normal'

        # Determine alert status
        if self.current_balance <= self.critical_balance_threshold:
            new_status = 'critical'
        elif self.current_balance <= self.low_balance_threshold:
            new_status = 'low'

        # Update status and send alerts if changed
        if old_status != new_status:
            self.alert_status = new_status

            if new_status != 'normal':
                self._send_balance_alert(new_status)

    def _send_balance_alert(self, alert_type):
        """Send balance alert notification"""
        self.ensure_one()

        # Prepare alert message
        if alert_type == 'critical':
            subject = _("🚨 CRITICAL: Steadfast Balance Alert")
            message = _(
                "CRITICAL BALANCE ALERT!\n\n"
                "Your Steadfast balance has dropped to %.2f BDT, which is below the critical threshold of %.2f BDT.\n\n"
                "Please add funds immediately to avoid delivery service interruption."
            ) % (self.current_balance, self.critical_balance_threshold)
        else:  # low
            subject = _("⚠️ LOW: Steadfast Balance Alert")
            message = _(
                "Low Balance Alert\n\n"
                "Your Steadfast balance is %.2f BDT, which is below the threshold of %.2f BDT.\n\n"
                "Please consider adding funds to ensure uninterrupted delivery service."
            ) % (self.current_balance, self.low_balance_threshold)

        # Send email alert
        if self.alert_email:
            self._send_email_alert(subject, message)

        # Send SMS alert (if configured)
        if self.alert_phone:
            self._send_sms_alert(message)

        # Create activity for users
        self._create_balance_activity(subject, message)

        # Log alert
        self.message_post(
            body=message,
            subject=subject
        )

    def _send_email_alert(self, subject, message):
        """Send email alert"""
        try:
            mail_values = {
                'subject': subject,
                'body_html': message.replace('\n', '<br/>'),
                'email_to': self.alert_email,
                'email_from': self.env.company.email or self.env.user.email,
            }

            mail = self.env['mail.mail'].create(mail_values)
            mail.send()

            _logger.info(f"Balance alert email sent to {self.alert_email}")

        except Exception as e:
            _logger.error(f"Failed to send balance alert email: {str(e)}")

    def _send_sms_alert(self, message):
        """Send SMS alert (placeholder for SMS integration)"""
        # This would integrate with SMS service provider
        # For now, just log the attempt
        _logger.info(f"SMS alert would be sent to {self.alert_phone}: {message}")

    def _create_balance_activity(self, subject, message):
        """Create activity for balance alert"""
        # Create activity for finance users
        finance_users = self.env.ref('account.group_account_manager').user_ids

        for user in finance_users:
            self.activity_schedule(
                'mail.mail_activity_data_todo',
                summary=subject,
                note=message,
                user_id=user.id
            )

    @api.model
    def _cron_monitor_all_balances(self):
        """Cron job to monitor all active balance monitors"""
        monitors = self.search([
            ('enable_alerts', '=', True),
            ('config_id.active', '=', True)
        ])

        _logger.info(f"Monitoring {len(monitors)} balance monitors")

        success_count = 0
        error_count = 0

        for monitor in monitors:
            try:
                monitor.update_balance_from_api()
                success_count += 1
            except Exception as e:
                error_count += 1
                _logger.error(f"Balance monitoring failed for {monitor.name}: {str(e)}")

        _logger.info(f"Balance monitoring completed. Success: {success_count}, Errors: {error_count}")

    def action_create_recharge_activity(self):
        """Create activity to recharge balance"""
        self.ensure_one()

        self.activity_schedule(
            'mail.mail_activity_data_todo',
            summary=_("Recharge Steadfast Balance"),
            note=_(
                "Current balance is %.2f BDT. Please recharge the Steadfast account to ensure "
                "uninterrupted delivery service.\n\n"
                "Estimated balance after pending deliveries: %.2f BDT"
            ) % (self.current_balance, self.estimated_balance_after_delivery),
            user_id=self.env.user.id
        )

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Activity Created'),
                'message': _('Recharge activity has been scheduled.'),
                'type': 'success'
            }
        }

    def action_view_cod_pending(self):
        """View pending COD consignments"""
        self.ensure_one()

        action = self.env.ref('dbsl_steadfast_courier.action_steadfast_consignment').read()[0]
        action['domain'] = [
            ('config_id', '=', self.config_id.id),
            ('cod_amount', '>', 0),
            ('state', '!=', 'delivered')
        ]
        action['context'] = {'search_default_cod_orders': 1}

        return action

    def action_view_financial_summary(self):
        """View financial summary report"""
        self.ensure_one()

        return {
            'type': 'ir.actions.act_window',
            'name': _('Financial Summary'),
            'res_model': 'steadfast.consignment',
            'view_mode': 'graph,pivot',
            'domain': [('config_id', '=', self.config_id.id)],
            'context': {
                'search_default_cod_orders': 1,
                'group_by': ['state', 'delivery_status']
            }
        }