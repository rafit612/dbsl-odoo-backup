from odoo import models, fields, api, _
from odoo.exceptions import UserError
from .steadfast_api import SteadfastAPI
import logging

_logger = logging.getLogger(__name__)


class SteadfastReturnRequest(models.Model):
    _name = 'steadfast.return.request'
    _description = 'Steadfast Return Request'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc'

    name = fields.Char(string='Reference', readonly=True, copy=False, default='New')

    # Steadfast data
    steadfast_request_id = fields.Char(string='Steadfast Request ID', readonly=True, tracking=True)
    steadfast_consignment_id = fields.Char(string='Steadfast Consignment ID', required=True)

    # Local data
    consignment_id = fields.Many2one('steadfast.consignment', string='Consignment')
    tracking_code = fields.Char(string='Tracking Code')
    invoice_reference = fields.Char(string='Invoice Reference')

    # Request details
    type = fields.Selection([
        ('return', 'Return Request'),
        ('cancellation', 'Cancellation Request'),
        ('exchange', 'Exchange Request')
    ], string='Request Type', default='return', required=True, tracking=True)

    reason = fields.Text(string='Reason', tracking=True)

    # Status
    status = fields.Selection([
        ('draft', 'Draft'),
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled')
    ], string='Status', default='draft', tracking=True)

    # Timestamps
    request_date = fields.Datetime(string='Request Date', default=fields.Datetime.now)
    steadfast_created_at = fields.Datetime(string='Created at Steadfast', readonly=True)
    steadfast_updated_at = fields.Datetime(string='Updated at Steadfast', readonly=True)

    # Configuration
    config_id = fields.Many2one('steadfast.configuration', string='Configuration',
                               default=lambda self: self.env['steadfast.configuration'].get_default_config())

    # Company
    company_id = fields.Many2one('res.company', string='Company', required=True,
                                default=lambda self: self.env.company)

    @api.model
    def create(self, vals):
        if vals.get('name', 'New') == 'New':
            vals['name'] = self.env['ir.sequence'].next_by_code('steadfast.return.request') or 'New'
        return super(SteadfastReturnRequest, self).create(vals)

    def send_to_steadfast(self):
        """Send return request to Steadfast API"""
        self.ensure_one()

        if self.status != 'draft':
            raise UserError(_("Only draft return requests can be sent to Steadfast."))

        if not self.config_id:
            raise UserError(_("No Steadfast configuration found."))

        try:
            api = SteadfastAPI(self.config_id)

            # Prepare request data
            request_data = {}

            # Try different identifiers
            if self.steadfast_consignment_id:
                request_data['consignment_id'] = self.steadfast_consignment_id
            elif self.tracking_code:
                request_data['tracking_code'] = self.tracking_code
            elif self.invoice_reference:
                request_data['invoice'] = self.invoice_reference
            else:
                raise UserError(_("No valid identifier found for the consignment."))

            if self.reason:
                request_data['reason'] = self.reason

            # Send to API
            response = api.create_return_request(request_data, self.reason)

            # Update return request with response data
            self.write({
                'steadfast_request_id': response.get('id'),
                'status': response.get('status', 'pending'),
                'steadfast_created_at': response.get('created_at'),
                'steadfast_updated_at': response.get('updated_at'),
            })

            # Update related consignment
            if self.consignment_id:
                self.consignment_id.message_post(
                    body=_("Return request created. Request ID: %s") % self.steadfast_request_id,
                    subject=_("Return Request")
                )

            self.message_post(
                body=_("Return request successfully sent to Steadfast. Request ID: %s") % self.steadfast_request_id,
                subject=_("Sent to Steadfast")
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Success'),
                    'message': _('Return request sent successfully. Request ID: %s') % self.steadfast_request_id,
                    'type': 'success'
                }
            }

        except Exception as e:
            error_msg = str(e)
            _logger.error(f"Failed to send return request to Steadfast: {error_msg}")

            self.message_post(
                body=_("Failed to send return request to Steadfast: %s") % error_msg,
                subject=_("Steadfast Error")
            )

            raise UserError(_("Failed to send return request: %s") % error_msg)

    def sync_status(self):
        """Sync return request status from Steadfast"""
        self.ensure_one()

        if not self.steadfast_request_id:
            raise UserError(_("No Steadfast request ID found."))

        try:
            api = SteadfastAPI(self.config_id)
            response = api.get_return_request(self.steadfast_request_id)

            old_status = self.status
            new_status = response.get('status')

            if new_status and new_status != old_status:
                self.write({
                    'status': new_status,
                    'steadfast_updated_at': response.get('updated_at'),
                })

                # Log status change
                status_mapping = SteadfastAPI.get_return_status_mapping()
                old_status_name = status_mapping.get(old_status, old_status)
                new_status_name = status_mapping.get(new_status, new_status)

                self.message_post(
                    body=_("Return request status updated from '%s' to '%s'") % (old_status_name, new_status_name),
                    subject=_("Status Update")
                )

                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _('Status Updated'),
                        'message': _('Status updated to: %s') % new_status_name,
                        'type': 'success'
                    }
                }

        except Exception as e:
            error_msg = str(e)
            _logger.error(f"Failed to sync return request status: {error_msg}")

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Sync Failed'),
                    'message': _('Failed to sync status: %s') % error_msg,
                    'type': 'warning'
                }
            }

    @api.model
    def auto_sync_all_statuses(self):
        """Cron method to sync all active return request statuses"""
        requests = self.search([
            ('status', 'in', ['pending', 'approved', 'processing']),
            ('steadfast_request_id', '!=', False)
        ])

        _logger.info(f"Starting auto sync for {len(requests)} return requests")

        success_count = 0
        error_count = 0

        for request in requests:
            try:
                request.sync_status()
                success_count += 1
            except Exception as e:
                error_count += 1
                _logger.error(f"Auto sync failed for return request {request.id}: {str(e)}")

        _logger.info(f"Return request auto sync completed. Success: {success_count}, Errors: {error_count}")

    @api.onchange('consignment_id')
    def _onchange_consignment_id(self):
        if self.consignment_id:
            self.steadfast_consignment_id = self.consignment_id.consignment_id
            self.tracking_code = self.consignment_id.tracking_code
            self.invoice_reference = self.consignment_id.invoice_reference
            self.config_id = self.consignment_id.config_id