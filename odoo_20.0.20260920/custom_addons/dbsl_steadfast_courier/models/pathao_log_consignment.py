from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
from datetime import datetime, timedelta
import logging

_logger = logging.getLogger(__name__)


class PathaoLogConsignment(models.Model):
    _name = 'pathao.log.consignment'
    _description = 'Pathao External Consignment Logs'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _rec_name = 'display_name'
    _order = 'create_date desc'

    # Basic Information
    display_name = fields.Char(string='Display Name', compute='_compute_display_name', store=True)
    consignment_id = fields.Char(string='Consignment ID', tracking=True, index=True, required=True)
    merchant_order_id = fields.Char(string='Merchant Order ID', tracking=True, index=True)

    # Status Information
    order_status = fields.Char(string='Order Status', tracking=True)
    order_status_slug = fields.Selection([
        ('pending', 'Pending'),
        ('pickup_cancelled', 'Pickup Cancelled'),
        ('at_sorting_hub', 'At Sorting Hub'),
        ('in_transit', 'In Transit'),
        ('received_at_last_mile', 'Received at Last Mile Hub'),
        ('assigned_for_delivery', 'Assigned for Delivery'),
        ('delivered', 'Delivered'),
        ('partial_delivery', 'Partial Delivery'),
        ('returned', 'Return'),
        ('delivery_failed', 'Delivery Failed'),
        ('unknown', 'Unknown')
    ], string='Status Slug', default='unknown', tracking=True)

    stage_id = fields.Many2one('pathao.log.stage', string='Stage', tracking=True,
                              ondelete='restrict', index=True,
                              default=lambda self: self._get_default_stage())

    # API Response Data
    api_updated_at = fields.Char(string='API Updated At', tracking=True)
    invoice_id = fields.Char(string='Invoice ID', tracking=True)

    # Dates
    last_status_update = fields.Datetime(string='Last Status Update', tracking=True)
    next_check_date = fields.Datetime(string='Next Automatic Check',
                                     default=lambda self: datetime.now() + timedelta(hours=1))

    # Configuration
    pathao_config_id = fields.Many2one('pathao.configuration', string='Pathao Configuration',
                                      default=lambda self: self._get_default_config())

    # Auto Check Settings
    auto_check_enabled = fields.Boolean(string='Auto Check Enabled', default=True, tracking=True)
    check_interval_hours = fields.Integer(string='Check Interval (Hours)', default=1)

    # Metadata
    source_type = fields.Selection([
        ('manual', 'Manual Entry'),
        ('api_search', 'API Search'),
        ('webhook', 'Webhook Update')
    ], string='Source Type', default='manual')

    notes = fields.Text(string='Notes')
    active = fields.Boolean(string='Active', default=True)
    color = fields.Integer(string='Color', default=0)

    # Company
    company_id = fields.Many2one('res.company', string='Company',
                                default=lambda self: self.env.company, required=True)

    @api.depends('consignment_id', 'merchant_order_id', 'order_status')
    def _compute_display_name(self):
        for record in self:
            name_parts = []
            if record.consignment_id:
                name_parts.append(f"CN: {record.consignment_id}")
            if record.merchant_order_id:
                name_parts.append(f"MOI: {record.merchant_order_id}")

            if name_parts:
                record.display_name = " | ".join(name_parts)
            else:
                record.display_name = f"Pathao Log #{record.id or 'New'}"

    def _get_default_config(self):
        """Get default Pathao configuration"""
        return self.env['pathao.configuration'].search([
            ('is_active', '=', True),
            ('company_id', '=', self.env.company.id)
        ], limit=1)

    def _get_default_stage(self):
        """Get default stage for new consignments"""
        return self.env['pathao.log.stage'].search([
            ('status_mapping', '=', 'unknown')
        ], limit=1)

    @api.constrains('consignment_id')
    def _check_consignment_id(self):
        for record in self:
            if not record.consignment_id:
                raise ValidationError(_("Consignment ID is required."))

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to assign stage based on status"""
        records = super().create(vals_list)
        for record in records:
            # Assign stage based on status if not already set
            if not record.stage_id and record.order_status:
                record._update_stage_from_status()
        return records

    def action_check_status(self):
        """Manually check delivery status"""
        for record in self:
            try:
                old_status = record.order_status_slug
                old_order_status = record.order_status
                old_api_updated = record.api_updated_at

                record._update_status_from_api()
                record.next_check_date = datetime.now() + timedelta(hours=record.check_interval_hours)

                # Log manual status check to chatter
                record.message_post(
                    body=_("🔍 Manual Status Check Completed\n"
                          "Previous Status: %s\n"
                          "Current Status: %s\n"
                          "Order Status: %s\n"
                          "Consignment ID: %s\n"
                          "Merchant Order ID: %s\n"
                          "API Updated At: %s\n"
                          "Configuration: %s\n"
                          "Check Time: %s") % (
                              old_status.title() if old_status else 'Unknown',
                              record.order_status_slug.title() if record.order_status_slug else 'Unknown',
                              record.order_status or 'N/A',
                              record.consignment_id or 'N/A',
                              record.merchant_order_id or 'N/A',
                              record.api_updated_at or 'N/A',
                              record.pathao_config_id.name if record.pathao_config_id else 'Default',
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
                              record.consignment_id or 'Unknown',
                              fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                          ),
                    message_type='notification'
                )

                _logger.error(f"Failed to check status for {record.display_name}: {str(e)}")
                raise UserError(_("Failed to check status: %s") % str(e))

    def _update_status_from_api(self):
        """Update status from Pathao API using Get Order Short Info endpoint"""
        if not self.pathao_config_id:
            raise UserError(_("No Pathao configuration found"))

        config = self.pathao_config_id
        if not config.access_token:
            config.issue_access_token()

        import requests
        url = f"{config.get_base_url()}/aladdin/api/v1/orders/{self.consignment_id}/info"

        try:
            response = requests.get(url, headers=config.get_headers())
            response.raise_for_status()

            data = response.json()
            result_data = data.get('data', {})

            if result_data:
                self._process_api_data(result_data)
            else:
                _logger.warning(f"No data found for consignment {self.consignment_id}")

        except requests.exceptions.RequestException as e:
            _logger.error(f"API request failed for {self.consignment_id}: {str(e)}")
            raise UserError(_("Failed to fetch status from Pathao API: %s") % str(e))

    def _process_api_data(self, data):
        """Process API data and update record"""
        if isinstance(data, dict):
            # Store old values for comparison
            old_status_slug = self.order_status_slug
            old_order_status = self.order_status
            old_merchant_order_id = self.merchant_order_id
            old_api_updated = self.api_updated_at

            # Map Pathao status to internal status
            status_mapping = {
                'Pending': 'pending',
                'Pickup Cancelled': 'pickup_cancelled',
                'At the Sorting Hub': 'at_sorting_hub',
                'In Transit': 'in_transit',
                'Received at Last Mile Hub': 'received_at_last_mile',
                'Assigned for Delivery': 'assigned_for_delivery',
                'Delivered': 'delivered',
                'Partial Delivery': 'partial_delivery',
                'Return': 'returned',
                'Delivery Failed': 'delivery_failed'
            }

            # Update fields
            if 'order_status' in data:
                self.order_status = data['order_status']

            if 'order_status_slug' in data:
                mapped_status = status_mapping.get(data['order_status_slug'], 'unknown')
                self.order_status_slug = mapped_status

            if 'merchant_order_id' in data and data['merchant_order_id']:
                self.merchant_order_id = data['merchant_order_id']

            if 'updated_at' in data:
                self.api_updated_at = data['updated_at']

            if 'invoice_id' in data and data['invoice_id']:
                self.invoice_id = data['invoice_id']

            self.last_status_update = fields.Datetime.now()

            # Update stage based on status
            self._update_stage_from_status()

            # Log detailed tracking update to chatter
            changes = []
            if old_status_slug != self.order_status_slug:
                changes.append(f"Status Slug: {old_status_slug} → {self.order_status_slug}")
            if old_order_status != self.order_status:
                changes.append(f"Order Status: {old_order_status} → {self.order_status}")
            if old_merchant_order_id != self.merchant_order_id:
                changes.append(f"Merchant Order ID: {old_merchant_order_id} → {self.merchant_order_id}")
            if old_api_updated != self.api_updated_at:
                changes.append(f"API Updated At: {old_api_updated} → {self.api_updated_at}")

            change_text = "\n".join(changes) if changes else "No changes detected"

            self.message_post(
                body=_("📦 Pathao API Data Update\n"
                      "API Response:\n"
                      "Consignment ID: %s\n"
                      "Order Status: %s\n"
                      "Status Slug: %s\n"
                      "Merchant Order ID: %s\n"
                      "API Updated At: %s\n"
                      "Invoice ID: %s\n"
                      "Changes Made:\n%s\n"
                      "Update Time: %s") % (
                          data.get('consignment_id', 'N/A'),
                          data.get('order_status', 'N/A'),
                          data.get('order_status_slug', 'N/A'),
                          data.get('merchant_order_id', 'N/A'),
                          data.get('updated_at', 'N/A'),
                          data.get('invoice_id', 'N/A'),
                          change_text,
                          fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                      ),
                message_type='comment'
            )

    def _update_stage_from_status(self):
        """Update stage based on current status"""
        stage = self.env['pathao.log.stage'].search([
            ('status_mapping', '=', self.order_status)
        ], limit=1)

        if stage:
            self.stage_id = stage

    @api.model
    def cron_auto_check_status(self):
        """Cron job to automatically check status of active records every hour"""
        records_to_check = self.search([
            ('active', '=', True),
            ('auto_check_enabled', '=', True),
            ('next_check_date', '<=', fields.Datetime.now()),
            ('order_status', 'not in', ['Delivered', 'Return'])  # Don't check completed orders
        ])

        _logger.info(f"Auto-checking Pathao status for {len(records_to_check)} records")

        for record in records_to_check:
            try:
                old_status = record.order_status_slug
                record._update_status_from_api()
                record.next_check_date = datetime.now() + timedelta(hours=record.check_interval_hours)

                # Log automatic status check to chatter
                record.message_post(
                    body=_("🔄 Automatic Status Check (Cron)\n"
                          "Previous Status: %s\n"
                          "Current Status: %s\n"
                          "Next Check: %s\n"
                          "Check Interval: %s hours\n"
                          "Auto Check Time: %s") % (
                              old_status.title() if old_status else 'Unknown',
                              record.order_status_slug.title() if record.order_status_slug else 'Unknown',
                              record.next_check_date.strftime('%Y-%m-%d %H:%M:%S') if record.next_check_date else 'Not Set',
                              record.check_interval_hours,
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
                              (datetime.now() + timedelta(hours=record.check_interval_hours)).strftime('%Y-%m-%d %H:%M:%S'),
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
                record.next_check_date = datetime.now() + timedelta(hours=record.check_interval_hours)

            # Log auto check toggle to chatter
            action_text = "enabled" if record.auto_check_enabled else "disabled"
            next_check_text = record.next_check_date.strftime('%Y-%m-%d %H:%M:%S') if record.next_check_date else 'Not scheduled'

            record.message_post(
                body=_("⚙️ Auto Check %s\n"
                      "Previous Setting: %s\n"
                      "Current Setting: %s\n"
                      "Check Interval: %s hours\n"
                      "Next Check: %s\n"
                      "Changed At: %s") % (
                          action_text.title(),
                          "Enabled" if old_auto_check else "Disabled",
                          "Enabled" if record.auto_check_enabled else "Disabled",
                          record.check_interval_hours,
                          next_check_text,
                          fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                      ),
                message_type='notification'
            )

    def action_open_tracking_url(self):
        """Open tracking URL in new tab"""
        if self.consignment_id:
            url = f"https://pathao.com/track/{self.consignment_id}"
            return {
                'type': 'ir.actions.act_url',
                'url': url,
                'target': 'new',
            }
        else:
            raise UserError(_("No consignment ID available"))

    def write(self, vals):
        """Override write to update stage and next check date when needed"""
        result = super().write(vals)

        # Update stage when order status changes
        if 'order_status' in vals:
            for record in self:
                record._update_stage_from_status()

        # Update next check date when interval changes
        if 'check_interval_hours' in vals:
            for record in self:
                if record.auto_check_enabled:
                    record.next_check_date = datetime.now() + timedelta(hours=record.check_interval_hours)
        return result