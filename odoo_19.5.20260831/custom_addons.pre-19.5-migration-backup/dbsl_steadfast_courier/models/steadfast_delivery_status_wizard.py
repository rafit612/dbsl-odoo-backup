from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError
import logging

_logger = logging.getLogger(__name__)


class SteadfastDeliveryStatusWizard(models.TransientModel):
    _name = 'steadfast.delivery.status.wizard'
    _description = 'Check Delivery Status Wizard'

    # Search Parameters
    search_type = fields.Selection([
        ('consignment_id', 'Consignment ID'),
        ('invoice_id', 'Invoice ID'),
        ('tracking_code', 'Tracking Code')
    ], string='Search By', required=True, default='consignment_id')

    search_value = fields.Char(string='Search Value', required=True,
                              help="Enter the ID/Code to search for")

    # Configuration
    steadfast_config_id = fields.Many2one('steadfast.configuration', string='Steadfast Configuration',
                                         default=lambda self: self._get_default_config(), required=True)

    # Results
    search_executed = fields.Boolean(string='Search Executed', default=False)
    result_found = fields.Boolean(string='Result Found', default=False)
    error_message = fields.Text(string='Error Message')

    # Retrieved Data
    consignment_id = fields.Char(string='Consignment ID', readonly=True)
    invoice_id = fields.Char(string='Invoice ID', readonly=True)
    tracking_code = fields.Char(string='Tracking Code', readonly=True)
    status = fields.Char(string='Current Status', readonly=True)
    tracking_message = fields.Text(string='Tracking Message', readonly=True)
    delivery_charge = fields.Float(string='Delivery Charge', readonly=True)
    cod_amount = fields.Float(string='COD Amount', readonly=True)
    last_update = fields.Char(string='Last Update', readonly=True)

    # Save Options
    can_save = fields.Boolean(string='Can Save', compute='_compute_can_save')
    save_as_log = fields.Boolean(string='Save as Log Entry', default=True,
                                help="Save this consignment as a log entry for automatic tracking")

    def _get_default_config(self):
        """Get default Steadfast configuration"""
        return self.env['steadfast.configuration'].search([
            ('active', '=', True),
            ('company_id', '=', self.env.company.id)
        ], limit=1)

    @api.depends('result_found', 'search_executed')
    def _compute_can_save(self):
        for record in self:
            record.can_save = record.search_executed and record.result_found

    @api.onchange('search_type')
    def _onchange_search_type(self):
        """Clear search value when search type changes"""
        self.search_value = ''
        self._reset_results()

    def _reset_results(self):
        """Reset all result fields"""
        self.search_executed = False
        self.result_found = False
        self.error_message = ''
        self.consignment_id = ''
        self.invoice_id = ''
        self.tracking_code = ''
        self.status = ''
        self.tracking_message = ''
        self.delivery_charge = 0.0
        self.cod_amount = 0.0
        self.last_update = ''

    def action_search_status(self):
        """Search for delivery status using API"""
        self.ensure_one()

        if not self.search_value:
            raise UserError(_("Please enter a search value"))

        if not self.steadfast_config_id:
            raise UserError(_("No Steadfast configuration found"))

        self._reset_results()

        try:
            from .steadfast_api import SteadfastAPI
            api = SteadfastAPI(self.steadfast_config_id)

            # Log the search attempt
            _logger.info(f"Searching {self.search_type}: {self.search_value}")

            # Search based on type
            tracking_data = None

            if self.search_type == 'consignment_id':
                tracking_data = api.check_status_by_consignment(self.search_value)
            elif self.search_type == 'invoice_id':
                tracking_data = api.check_status_by_invoice(self.search_value)
            elif self.search_type == 'tracking_code':
                tracking_data = api.check_status_by_tracking(self.search_value)

            _logger.info(f"API response: {tracking_data}")

            if tracking_data:
                self._process_search_results(tracking_data)
                self.result_found = True
                _logger.info("Search successful - results processed")
            else:
                self.error_message = _("No data found for the provided search value. Please check the ID/Code and try again.")
                self.result_found = False
                _logger.warning(f"No data found for {self.search_type}: {self.search_value}")

            self.search_executed = True

        except Exception as e:
            _logger.error(f"Search failed for {self.search_type}: {self.search_value} - Error: {str(e)}")
            self.error_message = f"Search failed: {str(e)}"
            self.result_found = False
            self.search_executed = True

        # Return the same wizard to show results
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'steadfast.delivery.status.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
            'context': {'search_results': True}
        }

    def _process_search_results(self, data):
        """Process API response and populate wizard fields"""
        if isinstance(data, dict):
            # Map API response to wizard fields
            self.consignment_id = str(data.get('consignment_id', ''))
            self.invoice_id = data.get('invoice', '')
            self.tracking_code = data.get('tracking_code', '')
            self.status = data.get('status', 'Unknown')
            self.tracking_message = data.get('tracking_message', '')
            self.delivery_charge = float(data.get('delivery_charge', 0.0))
            self.cod_amount = float(data.get('cod_amount', 0.0))
            self.last_update = data.get('updated_at', '')

        elif isinstance(data, list) and data:
            # If multiple results, take the first one
            first_result = data[0]
            self._process_search_results(first_result)

    def action_save_as_log(self):
        """Save the found consignment as a log entry"""
        self.ensure_one()

        if not self.can_save:
            raise UserError(_("No valid data to save"))

        # Check if already exists
        existing = self.env['steadfast.log.consignment'].search([
            '|', '|',
            ('consignment_id', '=', self.consignment_id),
            ('invoice_id', '=', self.invoice_id),
            ('tracking_code', '=', self.tracking_code)
        ], limit=1)

        if existing:
            # Update existing record
            existing.write({
                'status': self._map_status(self.status),
                'tracking_message': self.tracking_message,
                'delivery_charge': self.delivery_charge,
                'cod_amount': self.cod_amount,
                'last_status_update': fields.Datetime.now(),
                'source_type': 'api_search'
            })
            log_record = existing
            action_text = _("Updated existing log entry")
        else:
            # Create new log entry
            log_data = {
                'consignment_id': self.consignment_id,
                'invoice_id': self.invoice_id,
                'tracking_code': self.tracking_code,
                'status': self._map_status(self.status),
                'tracking_message': self.tracking_message,
                'delivery_charge': self.delivery_charge,
                'cod_amount': self.cod_amount,
                'last_status_update': fields.Datetime.now(),
                'steadfast_config_id': self.steadfast_config_id.id,
                'source_type': 'api_search',
                'auto_check_enabled': True
            }
            log_record = self.env['steadfast.log.consignment'].create(log_data)
            action_text = _("Created new log entry")

        # Show success message and open the created/updated record
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("Success"),
                'message': f"{action_text}: {log_record.display_name}",
                'type': 'success',
                'next': {
                    'type': 'ir.actions.act_window',
                    'res_model': 'steadfast.log.consignment',
                    'res_id': log_record.id,
                    'view_mode': 'form',
                    'target': 'current',
                }
            }
        }

    def _map_status(self, api_status):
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

    def action_check_balance(self):
        """Check current balance in Steadfast account"""
        self.ensure_one()

        if not self.steadfast_config_id:
            raise UserError(_("No Steadfast configuration found"))

        try:
            from .steadfast_api import SteadfastAPI
            api = SteadfastAPI(self.steadfast_config_id)
            balance_data = api.get_balance()
            _logger.info(f"Balance API response: {balance_data}")

            if balance_data and balance_data.get('status') == 200:
                # Packzy returns simple format: {"status": 200, "current_balance": 0}
                current_balance = balance_data.get('current_balance')

                if current_balance is not None:
                    # Ensure it's not a dict before converting to string
                    if isinstance(current_balance, dict):
                        current_balance = '0'
                    else:
                        current_balance = str(current_balance)

                    # Update configuration with current balance
                    self.steadfast_config_id.write({
                        'current_balance': current_balance,
                        'last_balance_update': fields.Datetime.now()
                    })

                    return {
                        'type': 'ir.actions.client',
                        'tag': 'display_notification',
                        'params': {
                            'title': _("Current Balance"),
                            'message': _("Current balance: %s BDT") % current_balance,
                            'type': 'success',
                        }
                    }
                else:
                    raise UserError(_("Balance information not found in API response"))
            else:
                error_msg = balance_data.get('message', 'Unknown error') if balance_data else 'No response'
                raise UserError(_("Unable to retrieve balance: %s") % error_msg)

        except Exception as e:
            _logger.error(f"Balance check failed: {str(e)}")
            raise UserError(_("Failed to check balance: %s") % str(e))

    def action_test_api_connection(self):
        """Test API connection and show configuration details"""
        self.ensure_one()

        if not self.steadfast_config_id:
            raise UserError(_("No Steadfast configuration found"))

        config = self.steadfast_config_id
        message_parts = [
            f"Configuration: {config.name}",
            f"Base URL: {config.base_url}",
            f"API Key: {'✓ Set' if config.api_key else '✗ Not Set'}",
            f"Secret Key: {'✓ Set' if config.secret_key else '✗ Not Set'}",
            f"Active: {'✓ Yes' if config.active else '✗ No'}",
        ]

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _("API Configuration"),
                'message': "\n".join(message_parts),
                'type': 'info',
            }
        }

    def action_open_tracking_portal(self):
        """Open tracking in external portal"""
        if self.tracking_code:
            url = f"https://steadfast.com.bd/t/{self.tracking_code}"
            return {
                'type': 'ir.actions.act_url',
                'url': url,
                'target': 'new',
            }
        else:
            raise UserError(_("No tracking code available"))

    def action_reset_search(self):
        """Reset wizard to start a new search"""
        self.search_value = ''
        self._reset_results()

        return {
            'type': 'ir.actions.act_window',
            'res_model': 'steadfast.delivery.status.wizard',
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }