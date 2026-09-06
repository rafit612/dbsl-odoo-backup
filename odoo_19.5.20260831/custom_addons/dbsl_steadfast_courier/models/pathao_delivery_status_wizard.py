from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
import logging

_logger = logging.getLogger(__name__)


class PathaoDeliveryStatusWizard(models.TransientModel):
    _name = 'pathao.delivery.status.wizard'
    _description = 'Pathao Delivery Status Checker'

    consignment_id = fields.Char(string='Consignment ID', required=True,
                                help='Enter the Pathao consignment ID to check status')

    pathao_config_id = fields.Many2one('pathao.configuration', string='Pathao Configuration',
                                      default=lambda self: self._get_default_config(),
                                      required=True)

    # Results fields
    search_performed = fields.Boolean(string='Search Performed', default=False)
    consignment_found = fields.Boolean(string='Consignment Found', default=False)

    # API Response Data
    order_status = fields.Char(string='Order Status', readonly=True)
    order_status_slug = fields.Char(string='Status Slug', readonly=True)
    merchant_order_id = fields.Char(string='Merchant Order ID', readonly=True)
    api_updated_at = fields.Char(string='Last Updated', readonly=True)
    invoice_id = fields.Char(string='Invoice ID', readonly=True)

    # Error handling
    error_message = fields.Text(string='Error Message', readonly=True)

    def _get_default_config(self):
        """Get default Pathao configuration"""
        return self.env['pathao.configuration'].search([
            ('is_active', '=', True),
            ('company_id', '=', self.env.company.id)
        ], limit=1)

    def action_search_status(self):
        """Search for consignment status using Pathao API"""
        self.ensure_one()

        if not self.consignment_id:
            raise UserError(_("Please enter a consignment ID"))

        if not self.pathao_config_id:
            raise UserError(_("No active Pathao configuration found"))

        try:
            # Clear previous results
            self.write({
                'search_performed': False,
                'consignment_found': False,
                'order_status': False,
                'order_status_slug': False,
                'merchant_order_id': False,
                'api_updated_at': False,
                'invoice_id': False,
                'error_message': False,
            })

            # Get API data
            config = self.pathao_config_id
            if not config.access_token:
                config.issue_access_token()

            import requests
            url = f"{config.get_base_url()}/aladdin/api/v1/orders/{self.consignment_id}/info"

            response = requests.get(url, headers=config.get_headers())
            response.raise_for_status()

            data = response.json()
            result_data = data.get('data', {})

            if result_data:
                # Update wizard with found data
                self.write({
                    'search_performed': True,
                    'consignment_found': True,
                    'order_status': result_data.get('order_status', ''),
                    'order_status_slug': result_data.get('order_status_slug', ''),
                    'merchant_order_id': result_data.get('merchant_order_id', ''),
                    'api_updated_at': result_data.get('updated_at', ''),
                    'invoice_id': result_data.get('invoice_id', ''),
                })

                # Log successful search
                _logger.info("External Consignment Search Successful for ID: %s, Status: %s",
                           self.consignment_id, result_data.get('order_status', 'N/A'))

            else:
                self.write({
                    'search_performed': True,
                    'consignment_found': False,
                    'error_message': 'No data found for this consignment ID'
                })

                # Log unsuccessful search
                _logger.info("External Consignment Search - No Data found for ID: %s", self.consignment_id)

        except requests.exceptions.RequestException as e:
            error_msg = f"API Request Failed: {str(e)}"
            self.write({
                'search_performed': True,
                'consignment_found': False,
                'error_message': error_msg
            })

            # Log error
            _logger.error("Pathao API request failed for %s: %s", self.consignment_id, str(e))

        except Exception as e:
            error_msg = f"Unexpected Error: {str(e)}"
            self.write({
                'search_performed': True,
                'consignment_found': False,
                'error_message': error_msg
            })

            _logger.error(f"Unexpected error in Pathao status search: {str(e)}")

        # Return action to stay in wizard
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'pathao.delivery.status.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'context': self.env.context,
        }

    def action_save_as_log_entry(self):
        """Save the found consignment as a log entry for automatic tracking"""
        self.ensure_one()

        if not self.consignment_found:
            raise UserError(_("No consignment data found to save"))

        # Check if log entry already exists
        existing_log = self.env['pathao.log.consignment'].search([
            ('consignment_id', '=', self.consignment_id)
        ], limit=1)

        if existing_log:
            # Update existing log entry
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

            mapped_status = status_mapping.get(self.order_status_slug, 'unknown')

            existing_log.write({
                'order_status': self.order_status,
                'order_status_slug': mapped_status,
                'merchant_order_id': self.merchant_order_id,
                'api_updated_at': self.api_updated_at,
                'invoice_id': self.invoice_id,
                'last_status_update': fields.Datetime.now(),
                'source_type': 'api_search',
                'auto_check_enabled': True,
            })

            existing_log.message_post(
                body=_("📋 Log Entry Updated from Wizard\n"
                      "Updated from external search\n"
                      "Order Status: %s\n"
                      "Status Slug: %s\n"
                      "API Updated At: %s\n"
                      "Update Time: %s") % (
                          self.order_status or 'N/A',
                          self.order_status_slug or 'N/A',
                          self.api_updated_at or 'N/A',
                          fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                      ),
                message_type='notification'
            )

            message = _("Log entry updated successfully!")
            log_entry = existing_log

        else:
            # Create new log entry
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

            mapped_status = status_mapping.get(self.order_status_slug, 'unknown')

            log_entry = self.env['pathao.log.consignment'].create({
                'consignment_id': self.consignment_id,
                'order_status': self.order_status,
                'order_status_slug': mapped_status,
                'merchant_order_id': self.merchant_order_id,
                'api_updated_at': self.api_updated_at,
                'invoice_id': self.invoice_id,
                'pathao_config_id': self.pathao_config_id.id,
                'last_status_update': fields.Datetime.now(),
                'source_type': 'api_search',
                'auto_check_enabled': True,
                'notes': 'Created from external consignment search wizard',
            })

            log_entry.message_post(
                body=_("📋 Log Entry Created from Wizard\n"
                      "Created from external search\n"
                      "Consignment ID: %s\n"
                      "Order Status: %s\n"
                      "Status Slug: %s\n"
                      "Merchant Order ID: %s\n"
                      "API Updated At: %s\n"
                      "Auto Check: Enabled\n"
                      "Creation Time: %s") % (
                          self.consignment_id,
                          self.order_status or 'N/A',
                          self.order_status_slug or 'N/A',
                          self.merchant_order_id or 'N/A',
                          self.api_updated_at or 'N/A',
                          fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                      ),
                message_type='notification'
            )

            message = _("Log entry created successfully!")

        # Log save action
        _logger.info("Log Entry %s from External Search: %s, Status: %s",
                    "Updated" if existing_log else "Created",
                    self.consignment_id,
                    self.order_status or 'N/A')

        # Show success notification using bus messaging
        self.env['bus.bus']._sendone(self.env.user.partner_id, 'simple_notification', {
            'title': _('Success'),
            'message': message,
            'type': 'success'
        })

        # Return action to open the log entry
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'pathao.log.consignment',
            'res_id': log_entry.id,
            'view_mode': 'form',
            'target': 'current',
        }