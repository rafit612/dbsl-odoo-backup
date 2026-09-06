from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from datetime import datetime, timedelta
import logging

_logger = logging.getLogger(__name__)


class SteadfastLogConsignment(models.Model):
    _name = 'steadfast.log.consignment'
    _description = 'Steadfast External Consignment Logs'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'display_name'
    _order = 'create_date desc'

    # Basic Information
    display_name = fields.Char(string='Display Name', compute='_compute_display_name', store=True)
    consignment_id = fields.Char(string='Consignment ID', tracking=True, index=True)
    invoice_id = fields.Char(string='Invoice ID', tracking=True, index=True)
    tracking_code = fields.Char(string='Tracking Code', tracking=True, index=True)

    # Status Information
    status = fields.Selection([
        ('pending', 'Pending'),
        ('in_review', 'In Review'),
        ('approved', 'Approved'),
        ('hold', 'Hold'),
        ('partial_delivered', 'Partial Delivered'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
        ('unknown', 'Unknown')
    ], string='Delivery Status', default='unknown', tracking=True)

    stage_id = fields.Many2one('steadfast.log.stage', string='Stage', tracking=True,
                              ondelete='restrict', index=True)

    # Tracking Information
    tracking_message = fields.Text(string='Latest Tracking Message', tracking=True)
    delivery_charge = fields.Float(string='Delivery Charge', tracking=True)
    cod_amount = fields.Float(string='COD Amount', tracking=True)

    # Dates
    last_status_update = fields.Datetime(string='Last Status Update', tracking=True)
    next_check_date = fields.Datetime(string='Next Automatic Check',
                                     default=lambda self: datetime.now() + timedelta(minutes=30))

    # Configuration
    steadfast_config_id = fields.Many2one('steadfast.configuration', string='Steadfast Configuration',
                                         default=lambda self: self._get_default_config())

    # Auto Check Settings
    auto_check_enabled = fields.Boolean(string='Auto Check Enabled', default=True, tracking=True)
    check_interval_minutes = fields.Integer(string='Check Interval (Minutes)', default=30)

    # Metadata
    source_type = fields.Selection([
        ('manual', 'Manual Entry'),
        ('api_search', 'API Search'),
        ('webhook', 'Webhook Update')
    ], string='Source Type', default='manual')

    notes = fields.Text(string='Notes')
    active = fields.Boolean(string='Active', default=True)

    # Company
    company_id = fields.Many2one('res.company', string='Company',
                                default=lambda self: self.env.company, required=True)

    @api.depends('consignment_id', 'invoice_id', 'tracking_code', 'status')
    def _compute_display_name(self):
        for record in self:
            name_parts = []
            if record.consignment_id:
                name_parts.append(f"CN: {record.consignment_id}")
            if record.invoice_id:
                name_parts.append(f"INV: {record.invoice_id}")
            if record.tracking_code:
                name_parts.append(f"TR: {record.tracking_code}")

            if name_parts:
                record.display_name = " | ".join(name_parts)
            else:
                record.display_name = f"Log Entry #{record.id or 'New'}"

    def _get_default_config(self):
        """Get default Steadfast configuration"""
        return self.env['steadfast.configuration'].search([
            ('active', '=', True),
            ('company_id', '=', self.env.company.id)
        ], limit=1)

    @api.constrains('consignment_id', 'invoice_id', 'tracking_code')
    def _check_at_least_one_id(self):
        for record in self:
            if not (record.consignment_id or record.invoice_id or record.tracking_code):
                raise ValidationError(_("At least one ID field (Consignment ID, Invoice ID, or Tracking Code) must be filled."))

    def action_check_status(self):
        """Manually check delivery status"""
        for record in self:
            try:
                old_status = record.status
                old_message = record.tracking_message
                old_charge = record.delivery_charge

                record._update_status_from_api()
                record.next_check_date = datetime.now() + timedelta(minutes=record.check_interval_minutes)

                # Log manual status check to chatter
                record.message_post(
                    body=_("🔍 Manual Status Check Completed\n"
                          "Previous Status: %s\n"
                          "Current Status: %s\n"
                          "Consignment ID: %s\n"
                          "Invoice ID: %s\n"
                          "Tracking Code: %s\n"
                          "Configuration: %s\n"
                          "Check Time: %s") % (
                              old_status.title() if old_status else 'Unknown',
                              record.status.title() if record.status else 'Unknown',
                              record.consignment_id or 'N/A',
                              record.invoice_id or 'N/A',
                              record.tracking_code or 'N/A',
                              record.steadfast_config_id.name,
                              fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                          ),
                    message_type='notification'
                )

            except Exception as e:
                # Log error to chatter
                record.message_post(
                    body=_("❌ Status Check Failed\n"
                          "Error: %s\n"
                          "Consignment ID: %s\n"
                          "Time: %s") % (
                              str(e),
                              record.consignment_id or record.invoice_id or record.tracking_code or 'Unknown',
                              fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                          ),
                    message_type='notification'
                )

                _logger.error(f"Failed to check status for {record.display_name}: {str(e)}")
                raise UserError(_("Failed to check status: %s") % str(e))

    def _update_status_from_api(self):
        """Update status from Steadfast API"""
        if not self.steadfast_config_id:
            raise UserError(_("No Steadfast configuration found"))

        from .steadfast_api import SteadfastAPI
        api = SteadfastAPI(self.steadfast_config_id)

        # Try different tracking methods based on available IDs
        tracking_data = None

        if self.consignment_id:
            try:
                tracking_data = api.check_status_by_consignment(self.consignment_id)
            except:
                pass

        if not tracking_data and self.invoice_id:
            try:
                tracking_data = api.check_status_by_invoice(self.invoice_id)
            except:
                pass

        if not tracking_data and self.tracking_code:
            try:
                tracking_data = api.check_status_by_tracking(self.tracking_code)
            except:
                pass

        if tracking_data:
            self._process_tracking_data(tracking_data)
        else:
            _logger.warning(f"No tracking data found for {self.display_name}")

    def _process_tracking_data(self, data):
        """Process tracking data and update record"""
        if isinstance(data, dict):
            # Store old values for comparison
            old_status = self.status
            old_delivery_charge = self.delivery_charge
            old_cod_amount = self.cod_amount

            # Update basic fields
            if 'status' in data:
                self.status = self._map_api_status(data['status'])

            if 'tracking_message' in data:
                self.tracking_message = data['tracking_message']

            if 'delivery_charge' in data:
                self.delivery_charge = data['delivery_charge']

            if 'cod_amount' in data:
                self.cod_amount = data['cod_amount']

            # Fill missing IDs if provided in response
            if 'consignment_id' in data and not self.consignment_id:
                self.consignment_id = str(data['consignment_id'])

            if 'invoice' in data and not self.invoice_id:
                self.invoice_id = data['invoice']

            self.last_status_update = fields.Datetime.now()

            # Update stage based on status
            self._update_stage_from_status()

            # Log detailed tracking update to chatter
            changes = []
            if old_status != self.status:
                changes.append(f"Status: {old_status} → {self.status}")
            if old_delivery_charge != self.delivery_charge:
                changes.append(f"Delivery Charge: {old_delivery_charge} → {self.delivery_charge}")
            if old_cod_amount != self.cod_amount:
                changes.append(f"COD Amount: {old_cod_amount} → {self.cod_amount}")

            change_text = "\n".join(changes) if changes else "No changes detected"

            self.message_post(
                body=_("📦 API Data Update Received\n"
                      "API Response Status: %s\n"
                      "Delivery Status: %s\n"
                      "Tracking Message: %s\n"
                      "Delivery Charge: %s\n"
                      "COD Amount: %s\n"
                      "Changes Made:\n%s\n"
                      "Update Time: %s") % (
                          data.get('status', 'Unknown'),
                          data.get('delivery_status', 'Unknown'),
                          data.get('tracking_message', 'N/A'),
                          data.get('delivery_charge', 'N/A'),
                          data.get('cod_amount', 'N/A'),
                          change_text,
                          fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                      ),
                message_type='comment'
            )

    def _map_api_status(self, api_status):
        """Map API status to internal status"""
        status_mapping = {
            'pending': 'pending',
            'in_review': 'in_review',
            'approved': 'approved',
            'hold': 'hold',
            'partial_delivered': 'partial_delivered',
            'delivered': 'delivered',
            'cancelled': 'cancelled',
        }
        return status_mapping.get(api_status.lower(), 'unknown')

    def _update_stage_from_status(self):
        """Update stage based on current status"""
        stage = self.env['steadfast.log.stage'].search([
            ('status_mapping', '=', self.status)
        ], limit=1)

        if stage:
            self.stage_id = stage

    @api.model
    def cron_auto_check_status(self):
        """Cron job to automatically check status of active records"""
        records_to_check = self.search([
            ('active', '=', True),
            ('auto_check_enabled', '=', True),
            ('next_check_date', '<=', fields.Datetime.now()),
            ('status', 'not in', ['delivered', 'cancelled'])  # Don't check completed orders
        ])

        _logger.info(f"Auto-checking status for {len(records_to_check)} records")

        for record in records_to_check:
            try:
                old_status = record.status
                record._update_status_from_api()
                record.next_check_date = datetime.now() + timedelta(minutes=record.check_interval_minutes)

                # Log automatic status check to chatter
                record.message_post(
                    body=_("🔄 Automatic Status Check (Cron)\n"
                          "Previous Status: %s\n"
                          "Current Status: %s\n"
                          "Next Check: %s\n"
                          "Check Interval: %s minutes\n"
                          "Auto Check Time: %s") % (
                              old_status.title() if old_status else 'Unknown',
                              record.status.title() if record.status else 'Unknown',
                              record.next_check_date.strftime('%Y-%m-%d %H:%M:%S') if record.next_check_date else 'Not Set',
                              record.check_interval_minutes,
                              fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                          ),
                    message_type='comment'
                )

                record.env.cr.commit()  # Commit each record to avoid losing progress
            except Exception as e:
                # Log error to chatter
                record.message_post(
                    body=_("❌ Automatic Status Check Failed\n"
                          "Error: %s\n"
                          "Next Retry: %s\n"
                          "Time: %s") % (
                              str(e),
                              (datetime.now() + timedelta(minutes=record.check_interval_minutes)).strftime('%Y-%m-%d %H:%M:%S'),
                              fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                          ),
                    message_type='comment'
                )

                _logger.error(f"Failed auto-check for {record.display_name}: {str(e)}")
                # Don't raise exception to continue with other records
                continue

    def action_toggle_auto_check(self):
        """Toggle auto check for selected records"""
        for record in self:
            old_auto_check = record.auto_check_enabled
            record.auto_check_enabled = not record.auto_check_enabled
            if record.auto_check_enabled:
                record.next_check_date = datetime.now() + timedelta(minutes=record.check_interval_minutes)

            # Log auto check toggle to chatter
            action_text = "enabled" if record.auto_check_enabled else "disabled"
            next_check_text = record.next_check_date.strftime('%Y-%m-%d %H:%M:%S') if record.next_check_date else 'Not scheduled'

            record.message_post(
                body=_("⚙️ Auto Check %s\n"
                      "Previous Setting: %s\n"
                      "Current Setting: %s\n"
                      "Check Interval: %s minutes\n"
                      "Next Check: %s\n"
                      "Changed At: %s") % (
                          action_text.title(),
                          "Enabled" if old_auto_check else "Disabled",
                          "Enabled" if record.auto_check_enabled else "Disabled",
                          record.check_interval_minutes,
                          next_check_text,
                          fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                      ),
                message_type='notification'
            )

    def action_open_tracking_url(self):
        """Open tracking URL in new tab"""
        if self.tracking_code:
            url = f"https://steadfast.com.bd/t/{self.tracking_code}"
            return {
                'type': 'ir.actions.act_url',
                'url': url,
                'target': 'new',
            }
        else:
            raise UserError(_("No tracking code available"))

    def write(self, vals):
        """Override write to update next check date when interval changes"""
        result = super().write(vals)
        if 'check_interval_minutes' in vals:
            for record in self:
                if record.auto_check_enabled:
                    record.next_check_date = datetime.now() + timedelta(minutes=record.check_interval_minutes)
        return result


class SteadfastLogStage(models.Model):
    _name = 'steadfast.log.stage'
    _description = 'Steadfast Log Consignment Stages'
    _order = 'sequence, name'

    name = fields.Char(string='Stage Name', required=True, translate=True)
    description = fields.Text(string='Description')
    sequence = fields.Integer(string='Sequence', default=10)
    color = fields.Integer(string='Color', default=0)

    # Status mapping
    status_mapping = fields.Selection([
        ('pending', 'Pending'),
        ('in_review', 'In Review'),
        ('approved', 'Approved'),
        ('hold', 'Hold'),
        ('partial_delivered', 'Partial Delivered'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
        ('unknown', 'Unknown')
    ], string='Maps to Status')

    # Stage properties
    fold = fields.Boolean(string='Folded in Kanban',
                         help='This stage is folded in the kanban view when there are no records in that stage to display.')

    active = fields.Boolean(string='Active', default=True)

    # Company
    company_id = fields.Many2one('res.company', string='Company',
                                default=lambda self: self.env.company)