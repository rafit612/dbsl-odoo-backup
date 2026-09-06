from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class SteadfastBalanceChecker(models.Model):
    _name = 'steadfast.balance.checker'
    _description = 'Steadfast Balance Checker'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'name'

    name = fields.Char(string='Name', compute='_compute_name', store=True)
    steadfast_config_id = fields.Many2one('steadfast.configuration', string='Steadfast Configuration',
                                         default=lambda self: self._get_default_config(), required=True)

    # Balance Information
    current_balance = fields.Char(string='Current Balance', readonly=True, tracking=True)
    last_check_date = fields.Datetime(string='Last Check Date', readonly=True)
    balance_currency = fields.Char(string='Currency', default='BDT', readonly=True)

    # Balance History
    balance_history_ids = fields.One2many('steadfast.balance.history', 'balance_checker_id',
                                         string='Balance History')

    # Settings
    auto_check_enabled = fields.Boolean(string='Auto Check Enabled', default=True, tracking=True)
    check_interval_hours = fields.Integer(string='Check Interval (Hours)', default=6,
                                         help="How often to check balance automatically")
    low_balance_threshold = fields.Char(string='Low Balance Alert Threshold', default='1000',
                                        help="Alert when balance falls below this amount")

    # Alert Settings
    send_low_balance_alerts = fields.Boolean(string='Send Low Balance Alerts', default=True)
    alert_user_ids = fields.Many2many('res.users', string='Alert Users',
                                     help="Users to notify when balance is low")

    # Status
    status = fields.Selection([
        ('healthy', 'Healthy Balance'),
        ('low', 'Low Balance'),
        ('critical', 'Critical Balance'),
        ('error', 'Check Error')
    ], string='Balance Status', default='healthy', readonly=True, tracking=True)

    last_error_message = fields.Text(string='Last Error Message', readonly=True)

    # Company
    company_id = fields.Many2one('res.company', string='Company',
                                default=lambda self: self.env.company, required=True)

    @api.depends('steadfast_config_id')
    def _compute_name(self):
        for record in self:
            if record.steadfast_config_id:
                record.name = f"Balance Checker - {record.steadfast_config_id.name}"
            else:
                record.name = "Balance Checker"

    def _get_default_config(self):
        """Get default Steadfast configuration"""
        return self.env['steadfast.configuration'].search([
            ('active', '=', True),
            ('company_id', '=', self.env.company.id)
        ], limit=1)

    def action_check_balance_now(self):
        """Manually check balance"""
        try:
            self._check_balance()

            # Log to chatter
            self.message_post(
                body=_("💰 Balance Check Completed\n"
                      "Current Balance: %s %s\n"
                      "Status: %s\n"
                      "Configuration: %s") % (
                          self.current_balance,
                          self.balance_currency,
                          self.status.title(),
                          self.steadfast_config_id.name
                      ),
                message_type='notification'
            )

            return {
                'type': 'ir.actions.act_window',
                'res_model': 'steadfast.balance.checker',
                'res_id': self.id,
                'view_mode': 'form',
                'target': 'current',
                'context': {
                    'show_notification': True,
                    'notification_message': _("Current balance: %s %s") % (self.current_balance, self.balance_currency),
                    'notification_type': 'success'
                }
            }
        except Exception as e:
            # Log error to chatter
            self.message_post(
                body=_("❌ Balance Check Failed\n"
                      "Error: %s\n"
                      "Configuration: %s") % (str(e), self.steadfast_config_id.name),
                message_type='notification'
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("Balance Check Failed"),
                    'message': str(e),
                    'type': 'danger',
                }
            }

    def _check_balance(self):
        """Check balance from API and update record"""
        if not self.steadfast_config_id:
            raise UserError(_("No Steadfast configuration found"))

        try:
            from .steadfast_api import SteadfastAPI
            api = SteadfastAPI(self.steadfast_config_id)
            balance_data = api.get_balance()
            _logger.info(f"Balance API response: {balance_data}")

            if balance_data and balance_data.get('status') == 200:
                old_balance = self.current_balance or '0'

                # Packzy returns simple format: {"status": 200, "current_balance": 0}
                new_balance = balance_data.get('current_balance')

                if new_balance is not None:
                    # Ensure it's not a dict before converting to string
                    if isinstance(new_balance, dict):
                        new_balance = '0'
                    else:
                        new_balance = str(new_balance)

                    # Update balance
                    self.current_balance = new_balance
                    self.last_check_date = fields.Datetime.now()
                    self.last_error_message = False

                    # Create balance history record
                    self._create_balance_history(old_balance, new_balance)

                    # Update configuration balance
                    self.steadfast_config_id.write({
                        'current_balance': new_balance,
                        'last_balance_update': fields.Datetime.now()
                    })

                    # Update status and check alerts
                    self._update_balance_status(new_balance)
                    self._check_balance_alerts(new_balance)

                    # Log automatic balance update to chatter
                    if old_balance != new_balance:
                        change_amount = float(new_balance or '0') - float(old_balance or '0')
                        change_text = f"(+{change_amount:.2f})" if change_amount > 0 else f"({change_amount:.2f})" if change_amount < 0 else "(No change)"
                        self.message_post(
                            body=_("🔄 Automatic Balance Update\n"
                                  "Previous: %s BDT\n"
                                  "Current: %s BDT\n"
                                  "Change: %s\n"
                                  "Status: %s") % (old_balance, new_balance, change_text, self.status.title()),
                            message_type='comment'
                        )

                    _logger.info(f"Balance updated for {self.name}: {new_balance} {self.balance_currency}")
                else:
                    raise UserError(_("Balance information not found in API response"))
            else:
                error_msg = balance_data.get('message', 'Unknown error') if balance_data else 'No response'
                raise UserError(_("Unable to retrieve balance: %s") % error_msg)

        except Exception as e:
            self.status = 'error'
            self.last_error_message = str(e)

            # Log error to chatter
            self.message_post(
                body=_("⚠️ Balance Check Error\n"
                      "Error: %s\n"
                      "Configuration: %s\n"
                      "Time: %s") % (str(e), self.steadfast_config_id.name, fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')),
                message_type='comment'
            )

            _logger.error(f"Balance check failed for {self.name}: {str(e)}")
            raise

    def _create_balance_history(self, old_balance, new_balance):
        """Create balance history record"""
        try:
            # Ensure values are not dicts before converting
            if isinstance(old_balance, dict):
                old_balance = '0'
            if isinstance(new_balance, dict):
                new_balance = '0'

            old_float = float(old_balance or '0')
            new_float = float(new_balance or '0')
            change_amount = str(new_float - old_float)
        except (ValueError, TypeError):
            change_amount = '0'

        self.env['steadfast.balance.history'].create({
            'balance_checker_id': self.id,
            'previous_balance': str(old_balance or '0'),
            'current_balance': str(new_balance or '0'),
            'change_amount': change_amount,
            'check_date': fields.Datetime.now(),
        })

    def _update_balance_status(self, balance):
        """Update balance status based on threshold"""
        try:
            # Ensure balance is not a dict before converting
            if isinstance(balance, dict):
                balance = '0'

            balance_float = float(balance)
            threshold_float = float(self.low_balance_threshold or '1000')

            if balance_float >= threshold_float:
                self.status = 'healthy'
            elif balance_float >= (threshold_float * 0.5):
                self.status = 'low'
            else:
                self.status = 'critical'
        except (ValueError, TypeError):
            self.status = 'error'

    def _check_balance_alerts(self, balance):
        """Check if balance alerts should be sent"""
        if not self.send_low_balance_alerts:
            return

        try:
            # Ensure balance is not a dict before converting
            if isinstance(balance, dict):
                balance = '0'

            balance_float = float(balance)
            threshold_float = float(self.low_balance_threshold or '1000')

            if balance_float < threshold_float and self.status in ['low', 'critical']:
                self._send_low_balance_alert(balance)
        except (ValueError, TypeError):
            pass

    def _send_low_balance_alert(self, balance):
        """Send low balance alert to users"""
        if not self.alert_user_ids:
            return

        subject = _("⚠️ Low Balance Alert - Steadfast Account")

        status_emoji = "🟡" if self.status == 'low' else "🔴"

        body = f"""
        <p>{status_emoji} <strong>Low Balance Alert</strong></p>
        <p>Your Steadfast account balance has fallen below the threshold:</p>
        <ul>
            <li><strong>Current Balance:</strong> {balance} {self.balance_currency}</li>
            <li><strong>Threshold:</strong> {self.low_balance_threshold} {self.balance_currency}</li>
            <li><strong>Status:</strong> {self.status.title()}</li>
            <li><strong>Configuration:</strong> {self.steadfast_config_id.name}</li>
        </ul>
        <p>Please top up your account to avoid service interruption.</p>
        """

        # Log alert to chatter
        self.message_post(
            body=_("🚨 Low Balance Alert Sent\n"
                  "Current Balance: %s %s\n"
                  "Threshold: %s %s\n"
                  "Status: %s\n"
                  "Alert sent to: %s users") % (
                      balance,
                      self.balance_currency,
                      self.low_balance_threshold,
                      self.balance_currency,
                      self.status.title(),
                      len(self.alert_user_ids)
                  ),
            message_type='comment'
        )

        # Create activity for each alert user
        for user in self.alert_user_ids:
            self.activity_schedule(
                'mail.mail_activity_data_todo',
                user_id=user.id,
                summary=subject,
                note=body
            )

        # Also send email notification
        mail_values = {
            'subject': subject,
            'body_html': body,
            'email_to': ','.join(self.alert_user_ids.mapped('email')),
            'auto_delete': True,
        }
        self.env['mail.mail'].create(mail_values).send()

    @api.model
    def cron_check_all_balances(self):
        """Cron job to check all active balance checkers"""
        checkers = self.search([
            ('auto_check_enabled', '=', True),
            ('steadfast_config_id.active', '=', True)
        ])

        _logger.info(f"Checking balance for {len(checkers)} configurations")

        for checker in checkers:
            try:
                # Check if it's time to check based on interval
                if checker.last_check_date:
                    hours_since_check = (fields.Datetime.now() - checker.last_check_date).total_seconds() / 3600
                    if hours_since_check < checker.check_interval_hours:
                        continue

                checker._check_balance()
                checker.env.cr.commit()  # Commit each checker to avoid losing progress

            except Exception as e:
                _logger.error(f"Failed to check balance for {checker.name}: {str(e)}")
                continue

    def action_view_balance_history(self):
        """Open balance history view"""
        return {
            'type': 'ir.actions.act_window',
            'name': _('Balance History'),
            'res_model': 'steadfast.balance.history',
            'view_mode': 'tree,form',
            'domain': [('balance_checker_id', '=', self.id)],
            'context': {'default_balance_checker_id': self.id},
        }


class SteadfastBalanceHistory(models.Model):
    _name = 'steadfast.balance.history'
    _description = 'Steadfast Balance History'
    _order = 'check_date desc'

    balance_checker_id = fields.Many2one('steadfast.balance.checker', string='Balance Checker',
                                        required=True, ondelete='cascade')

    previous_balance = fields.Char(string='Previous Balance')
    current_balance = fields.Char(string='Current Balance')
    change_amount = fields.Char(string='Change Amount', compute='_compute_change_amount', store=True)
    change_type = fields.Selection([
        ('increase', 'Increase'),
        ('decrease', 'Decrease'),
        ('no_change', 'No Change')
    ], string='Change Type', compute='_compute_change_type', store=True)

    check_date = fields.Datetime(string='Check Date', required=True)

    # Display fields
    balance_currency = fields.Char(string='Currency', default='BDT')

    @api.depends('previous_balance', 'current_balance')
    def _compute_change_amount(self):
        for record in self:
            try:
                # Ensure values are not dicts before converting
                prev_balance = record.previous_balance or '0'
                curr_balance = record.current_balance or '0'

                if isinstance(prev_balance, dict):
                    prev_balance = '0'
                if isinstance(curr_balance, dict):
                    curr_balance = '0'

                prev_float = float(prev_balance)
                curr_float = float(curr_balance)
                record.change_amount = str(curr_float - prev_float)
            except (ValueError, TypeError):
                record.change_amount = '0'

    @api.depends('change_amount')
    def _compute_change_type(self):
        for record in self:
            try:
                change_amount = record.change_amount or '0'

                # Ensure value is not a dict before converting
                if isinstance(change_amount, dict):
                    change_amount = '0'

                change_float = float(change_amount)
                if change_float > 0:
                    record.change_type = 'increase'
                elif change_float < 0:
                    record.change_type = 'decrease'
                else:
                    record.change_type = 'no_change'
            except (ValueError, TypeError):
                record.change_type = 'no_change'