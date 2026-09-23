from odoo import http, _
from odoo.http import request
import json
import logging
import hmac
import hashlib

_logger = logging.getLogger(__name__)


class SteadfastWebhookController(http.Controller):
    """Controller to handle Steadfast webhook callbacks"""

    @http.route('/steadfast/webhook', type='http', auth='public', methods=['POST'], csrf=False)
    def steadfast_webhook(self, **kwargs):
        """Handle incoming Steadfast webhooks - Legacy endpoint"""
        try:
            # Get request data
            webhook_data = request.httprequest.get_data()
            headers = dict(request.httprequest.headers)

            # Parse JSON data
            try:
                data = json.loads(webhook_data.decode('utf-8'))
            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                _logger.error(f"Invalid webhook data format: {str(e)}")
                return request.make_response("Invalid data format", status=400)

            # Verify webhook signature if configured
            if not self._verify_webhook_signature(webhook_data, headers):
                _logger.warning("Webhook signature verification failed")
                return request.make_response("Unauthorized", status=401)

            # Process webhook
            webhook_record = request.env['steadfast.webhook'].sudo().create_from_webhook_data(data, headers)

            _logger.info(f"Webhook processed successfully: {webhook_record.id}")

            return request.make_response("OK", status=200)

        except Exception as e:
            _logger.error(f"Webhook processing failed: {str(e)}")
            return request.make_response("Internal Server Error", status=500)

    @http.route('/steadfast/webhook/v2', type='http', auth='public', methods=['POST'], csrf=False)
    def steadfast_webhook_v2(self, **kwargs):
        """Handle incoming Steadfast webhooks - Enhanced v2 endpoint based on official documentation"""
        try:
            # Get request data
            webhook_data = request.httprequest.get_data()
            headers = dict(request.httprequest.headers)

            # Parse JSON data
            try:
                data = json.loads(webhook_data.decode('utf-8'))
            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                _logger.error(f"Invalid webhook data format: {str(e)}")
                return self._error_response("Invalid data format", 400)

            # Verify Bearer token authentication
            if not self._verify_bearer_token(headers):
                _logger.warning("Webhook Bearer token authentication failed")
                return self._error_response("Unauthorized", 401)

            # Validate required webhook fields
            if not self._validate_webhook_data(data):
                _logger.error(f"Invalid webhook data structure: {data}")
                return self._error_response("Invalid webhook structure", 400)

            # Process webhook based on notification type
            webhook_record = request.env['steadfast.webhook'].sudo().create_from_webhook_data_v2(data, headers)

            _logger.info(f"Webhook v2 processed successfully: {webhook_record.id}")

            return self._success_response("Webhook received successfully.")

        except Exception as e:
            _logger.error(f"Webhook v2 processing failed: {str(e)}")
            return self._error_response("Internal Server Error", 500)

    @http.route('/steadfast/webhook/status/<string:tracking_code>', type='http', auth='public', methods=['POST'], csrf=False)
    def steadfast_status_webhook(self, tracking_code, **kwargs):
        """Handle status update webhooks with tracking code in URL"""
        try:
            # Get request data
            webhook_data = request.httprequest.get_data()
            headers = dict(request.httprequest.headers)

            # Parse JSON data
            try:
                data = json.loads(webhook_data.decode('utf-8'))
            except (json.JSONDecodeError, UnicodeDecodeError):
                data = {}

            # Add tracking code to data
            data['tracking_code'] = tracking_code
            data['type'] = 'status_update'

            # Process webhook
            webhook_record = request.env['steadfast.webhook'].sudo().create_from_webhook_data(data, headers)

            return request.make_response("OK", status=200)

        except Exception as e:
            _logger.error(f"Status webhook processing failed: {str(e)}")
            return request.make_response("Internal Server Error", status=500)

    @http.route('/steadfast/webhook/test', type='http', auth='user', methods=['GET', 'POST'])
    def test_webhook(self, **kwargs):
        """Test webhook endpoint for development"""
        if not request.env.user.has_group('dbsl_steadfast_courier.group_steadfast_manager'):
            return request.make_response("Forbidden", status=403)

        if request.httprequest.method == 'GET':
            # Return test form
            return request.render('dbsl_steadfast_courier.webhook_test_form')

        try:
            # Process test webhook
            test_data = {
                'type': 'status_update',
                'tracking_code': request.params.get('tracking_code', 'TEST123'),
                'status': request.params.get('status', 'delivered'),
                'old_status': 'in_transit',
                'message': 'Test webhook from development'
            }

            webhook_record = request.env['steadfast.webhook'].create_from_webhook_data(test_data)

            return request.make_response(f"Test webhook created: {webhook_record.id}", status=200)

        except Exception as e:
            return request.make_response(f"Test failed: {str(e)}", status=500)

    def _verify_webhook_signature(self, payload, headers):
        """Verify webhook signature for security"""
        try:
            # Get signature from headers
            signature = headers.get('X-Steadfast-Signature') or headers.get('x-steadfast-signature')
            if not signature:
                # If no signature required, allow through
                return True

            # Get webhook secret from configuration
            config = request.env['steadfast.configuration'].sudo().search([('active', '=', True)], limit=1)
            if not config or not hasattr(config, 'webhook_secret'):
                # If no webhook secret configured, allow through
                return True

            webhook_secret = getattr(config, 'webhook_secret', '')
            if not webhook_secret:
                return True

            # Calculate expected signature
            expected_signature = hmac.new(
                webhook_secret.encode('utf-8'),
                payload,
                hashlib.sha256
            ).hexdigest()

            # Compare signatures
            expected_signature = f"sha256={expected_signature}"
            return hmac.compare_digest(signature, expected_signature)

        except Exception as e:
            _logger.error(f"Webhook signature verification error: {str(e)}")
            return False

    def _verify_bearer_token(self, headers):
        """Verify Bearer token authentication for v2 webhooks"""
        try:
            # Get Authorization header
            auth_header = headers.get('Authorization') or headers.get('authorization')
            if not auth_header:
                _logger.warning("No Authorization header found in webhook request")
                return True  # Allow if no auth header (for backward compatibility)

            # Check if it's a Bearer token
            if not auth_header.startswith('Bearer '):
                _logger.warning(f"Invalid Authorization header format: {auth_header[:20]}...")
                return False

            # Extract token
            provided_token = auth_header[7:]  # Remove 'Bearer ' prefix

            # Get expected token from configuration
            config = request.env['steadfast.configuration'].sudo().search([('active', '=', True)], limit=1)
            if not config:
                _logger.warning("No active Steadfast configuration found")
                return True  # Allow if no config

            # Check if config has webhook_auth_token field
            expected_token = getattr(config, 'webhook_auth_token', '')
            if not expected_token:
                _logger.info("No webhook auth token configured, allowing request")
                return True  # Allow if no token configured

            # Compare tokens
            return hmac.compare_digest(provided_token.strip(), expected_token.strip())

        except Exception as e:
            _logger.error(f"Bearer token verification error: {str(e)}")
            return False

    def _validate_webhook_data(self, data):
        """Validate webhook data structure according to PDF documentation"""
        try:
            # Check notification_type
            notification_type = data.get('notification_type')
            if notification_type not in ['delivery_status', 'tracking_update']:
                return False

            # Check required common fields
            required_fields = ['consignment_id', 'invoice', 'updated_at']
            for field in required_fields:
                if field not in data:
                    return False

            # Validate specific fields based on notification type
            if notification_type == 'delivery_status':
                delivery_required = ['cod_amount', 'status', 'delivery_charge', 'tracking_message']
                for field in delivery_required:
                    if field not in data:
                        return False

                # Validate status values
                valid_statuses = ['pending', 'delivered', 'partial_delivered', 'cancelled', 'unknown']
                if data.get('status') not in valid_statuses:
                    return False

            elif notification_type == 'tracking_update':
                if 'tracking_message' not in data:
                    return False

            return True

        except Exception as e:
            _logger.error(f"Webhook data validation error: {str(e)}")
            return False

    def _success_response(self, message="Webhook received successfully."):
        """Return standardized success response"""
        response_data = {
            "status": "success",
            "message": message
        }
        return request.make_response(
            json.dumps(response_data),
            status=200,
            headers={'Content-Type': 'application/json'}
        )

    def _error_response(self, message, status_code):
        """Return standardized error response"""
        response_data = {
            "status": "error",
            "message": message
        }
        return request.make_response(
            json.dumps(response_data),
            status=status_code,
            headers={'Content-Type': 'application/json'}
        )


class SteadfastTrackingController(http.Controller):
    """Public tracking controller for customers"""

    @http.route('/track/<string:tracking_code>', type='http', auth='public', website=True)
    def track_consignment(self, tracking_code, **kwargs):
        """Public tracking page for customers"""
        try:
            # Find consignment by tracking code
            consignment = request.env['steadfast.consignment'].sudo().search([
                ('tracking_code', '=', tracking_code)
            ], limit=1)

            if not consignment:
                return request.render('dbsl_steadfast_courier.tracking_not_found', {
                    'tracking_code': tracking_code
                })

            # Sync status before displaying
            try:
                consignment.sync_status()
            except Exception as e:
                _logger.warning(f"Failed to sync status for tracking: {str(e)}")

            # Prepare tracking data
            tracking_data = {
                'consignment': consignment,
                'tracking_code': tracking_code,
                'status_history': self._get_status_history(consignment),
                'estimated_delivery': self._get_estimated_delivery(consignment),
            }

            return request.render('dbsl_steadfast_courier.tracking_page', tracking_data)

        except Exception as e:
            _logger.error(f"Tracking page error: {str(e)}")
            return request.render('dbsl_steadfast_courier.tracking_error')

    @http.route('/track/api/<string:tracking_code>', type='jsonrpc', auth='public')
    def track_consignment_api(self, tracking_code, **kwargs):
        """API endpoint for tracking information"""
        try:
            consignment = request.env['steadfast.consignment'].sudo().search([
                ('tracking_code', '=', tracking_code)
            ], limit=1)

            if not consignment:
                return {
                    'success': False,
                    'error': 'Consignment not found'
                }

            # Sync status
            try:
                consignment.sync_status()
            except Exception:
                pass  # Don't fail if sync fails

            return {
                'success': True,
                'data': {
                    'tracking_code': consignment.tracking_code,
                    'status': consignment.delivery_status,
                    'recipient_name': consignment.recipient_name,
                    'recipient_address': consignment.recipient_address,
                    'created_at': consignment.created_at.isoformat() if consignment.created_at else None,
                    'last_updated': consignment.last_status_sync.isoformat() if consignment.last_status_sync else None,
                    'delivered_date': consignment.delivered_date.isoformat() if consignment.delivered_date else None,
                }
            }

        except Exception as e:
            _logger.error(f"Tracking API error: {str(e)}")
            return {
                'success': False,
                'error': 'Internal server error'
            }

    def _get_status_history(self, consignment):
        """Get status history for consignment"""
        # This could be enhanced to track detailed history
        history = []

        if consignment.created_at:
            history.append({
                'status': 'Created',
                'date': consignment.created_at,
                'description': 'Consignment created'
            })

        if consignment.state == 'sent' and consignment.tracking_code:
            history.append({
                'status': 'Sent to Courier',
                'date': consignment.last_status_sync or consignment.created_at,
                'description': 'Sent to Steadfast courier'
            })

        if consignment.delivery_status != 'in_review':
            history.append({
                'status': consignment.delivery_status.title(),
                'date': consignment.last_status_sync or consignment.created_at,
                'description': f'Status: {consignment.delivery_status}'
            })

        if consignment.delivered_date:
            history.append({
                'status': 'Delivered',
                'date': consignment.delivered_date,
                'description': 'Package delivered successfully'
            })

        return history

    def _get_estimated_delivery(self, consignment):
        """Get estimated delivery date"""
        if consignment.delivered_date:
            return None

        # Simple estimation based on delivery type
        from datetime import timedelta

        if consignment.delivery_type == '0':  # Home delivery
            days = 3
        else:  # Hub pickup
            days = 2

        if consignment.created_at:
            estimated = consignment.created_at + timedelta(days=days)
            return estimated

        return None