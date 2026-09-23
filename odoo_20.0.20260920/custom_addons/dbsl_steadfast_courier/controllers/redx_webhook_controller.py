# -*- coding: utf-8 -*-

import json
import logging
import hmac
import hashlib
from odoo import http, _
from odoo.http import request

_logger = logging.getLogger(__name__)


class RedXWebhookController(http.Controller):
    """Controller to handle RedX webhook callbacks"""

    @http.route('/redx/webhook/status_update', type='jsonrpc', auth='public', methods=['POST'], csrf=False)
    def redx_status_webhook(self):
        """Handle RedX webhook status updates"""
        try:
            # Get JSON data from request
            data = request.jsonrequest

            _logger.info('RedX Webhook received: %s', json.dumps(data, indent=2))

            # Verify webhook secret if configured
            if not self._verify_webhook_signature():
                _logger.warning('Invalid RedX webhook signature')
                return {'status': 'error', 'message': 'Invalid webhook signature'}

            # Extract data
            tracking_id = data.get('tracking_id')
            parcel_status = data.get('parcel_status')
            updated_at = data.get('updated_at')

            if not tracking_id:
                _logger.warning('No tracking_id in RedX webhook data')
                return {'status': 'error', 'message': 'No tracking_id provided'}

            # Find the consignment
            consignment = request.env['redx.consignment'].sudo().search([
                ('tracking_id', '=', tracking_id)
            ], limit=1)

            if not consignment:
                _logger.warning('RedX consignment not found: %s', tracking_id)
                return {'status': 'error', 'message': 'Consignment not found'}

            # Map webhook status to internal states
            status_mapping = {
                'pickup_pending': 'pickup_pending',
                'pickup_cancelled': 'cancelled',
                'picked_up': 'picked_up',
                'in_transit': 'in_transit',
                'delivered': 'delivered',
                'partial_delivered': 'partial_delivered',
                'returned': 'returned',
                'cancelled': 'cancelled',
                'hold': 'hold',
                'lost_damage': 'lost_damage'
            }

            new_state = status_mapping.get(parcel_status, consignment.state)

            # Update consignment
            update_data = {
                'state': new_state,
                'last_status_sync': request.env.cr.now(),
            }

            # Handle delivered status
            if parcel_status == 'delivered' and not consignment.delivered_at:
                update_data['delivered_at'] = updated_at or request.env.cr.now()

            consignment.write(update_data)

            # Post message to chatter
            status_messages = {
                'pickup_pending': 'Parcel is waiting for pickup',
                'pickup_cancelled': 'Pickup has been cancelled',
                'picked_up': 'Parcel has been picked up',
                'in_transit': 'Parcel is in transit',
                'delivered': 'Parcel delivered successfully',
                'partial_delivered': 'Parcel partially delivered',
                'returned': 'Parcel is being returned',
                'cancelled': 'Parcel has been cancelled',
                'hold': 'Parcel is on hold',
                'lost_damage': 'Parcel lost or damaged'
            }

            message = status_messages.get(parcel_status, f'Status updated: {parcel_status}')
            consignment.message_post(
                body=message,
                subject='RedX Status Update'
            )

            _logger.info('RedX webhook processed successfully for tracking_id: %s', tracking_id)

            return {'status': 'success', 'message': 'Webhook processed successfully'}

        except Exception as e:
            _logger.error('Error processing RedX webhook: %s', str(e), exc_info=True)
            return {'status': 'error', 'message': str(e)}

    @http.route('/redx/webhook/test', type='http', auth='public', methods=['GET'], csrf=False)
    def redx_webhook_test(self):
        """Test endpoint for webhook verification"""
        return "RedX Webhook endpoint is working"

    def _verify_webhook_signature(self):
        """Verify webhook signature for security"""
        try:
            # Get signature from headers
            signature = request.httprequest.headers.get('X-RedX-Signature')
            if not signature:
                # If no signature required, allow through
                return True

            # Get webhook secret from configuration
            config = request.env['redx.configuration'].sudo().search([('active', '=', True)], limit=1)
            if not config or not config.webhook_secret:
                # If no webhook secret configured, allow through
                return True

            # Get request payload
            payload = request.httprequest.get_data()

            # Calculate expected signature
            expected_signature = hmac.new(
                config.webhook_secret.encode('utf-8'),
                payload,
                hashlib.sha256
            ).hexdigest()

            # Compare signatures
            expected_signature = f"sha256={expected_signature}"
            return hmac.compare_digest(signature, expected_signature)

        except Exception as e:
            _logger.error(f"RedX webhook signature verification error: {str(e)}")
            return False


class RedXTrackingController(http.Controller):
    """Public tracking controller for RedX consignments"""

    @http.route(['/redx/track/<string:tracking_id>'], type='http', auth='public', website=True)
    def redx_track_consignment(self, tracking_id, **kwargs):
        """Public tracking page for RedX consignments"""
        try:
            consignment = request.env['redx.consignment'].sudo().search([
                ('tracking_id', '=', tracking_id)
            ], limit=1)

            if not consignment:
                return request.render('dbsl_steadfast_courier.redx_tracking_not_found', {
                    'tracking_id': tracking_id
                })

            # Sync latest status
            try:
                consignment.sync_status()
            except Exception as e:
                _logger.warning(f"Failed to sync RedX status: {e}")

            # Get tracking history
            tracking_events = self._get_tracking_history(consignment)

            return request.render('dbsl_steadfast_courier.redx_tracking_page', {
                'consignment': consignment,
                'tracking_events': tracking_events,
                'tracking_id': tracking_id
            })

        except Exception as e:
            _logger.error('Error in RedX tracking page: %s', str(e))
            return request.render('dbsl_steadfast_courier.redx_tracking_error', {
                'error_message': str(e)
            })

    @http.route('/redx/api/track', type='jsonrpc', auth='public', methods=['POST'])
    def redx_api_track(self):
        """API endpoint for tracking RedX consignments"""
        try:
            data = request.jsonrequest
            tracking_id = data.get('tracking_id')

            if not tracking_id:
                return {'error': 'Tracking ID is required'}

            consignment = request.env['redx.consignment'].sudo().search([
                ('tracking_id', '=', tracking_id)
            ], limit=1)

            if not consignment:
                return {'error': 'Consignment not found'}

            # Try to sync latest status
            try:
                consignment.sync_status()
            except:
                pass  # Continue even if sync fails

            return {
                'success': True,
                'data': {
                    'tracking_id': consignment.tracking_id,
                    'merchant_invoice_id': consignment.merchant_invoice_id,
                    'customer_name': consignment.customer_name,
                    'customer_phone': consignment.customer_phone,
                    'status': consignment.state,
                    'pickup_area': consignment.pickup_area_id.area_name,
                    'delivery_area': consignment.delivery_area_id.area_name,
                    'parcel_weight': consignment.parcel_weight,
                    'collection_amount': consignment.collection_amount,
                    'delivery_charge': consignment.delivery_charge,
                    'created_at': consignment.created_at.isoformat() if consignment.created_at else None,
                    'sent_at': consignment.sent_at.isoformat() if consignment.sent_at else None,
                    'delivered_at': consignment.delivered_at.isoformat() if consignment.delivered_at else None,
                    'last_status_sync': consignment.last_status_sync.isoformat() if consignment.last_status_sync else None
                }
            }

        except Exception as e:
            _logger.error('Error in RedX API tracking: %s', str(e))
            return {'error': str(e)}

    def _get_tracking_history(self, consignment):
        """Get tracking history for consignment"""
        history = []

        if consignment.created_at:
            history.append({
                'status': 'Created',
                'description': 'Consignment created',
                'timestamp': consignment.created_at
            })

        if consignment.sent_at:
            history.append({
                'status': 'Sent to RedX',
                'description': 'Sent to RedX courier',
                'timestamp': consignment.sent_at
            })

        # Add current status if different from sent
        if consignment.state not in ['draft', 'sent']:
            status_labels = dict(consignment._fields['state'].selection)
            history.append({
                'status': status_labels.get(consignment.state, consignment.state.title()),
                'description': f'Status: {status_labels.get(consignment.state, consignment.state)}',
                'timestamp': consignment.last_status_sync or consignment.sent_at
            })

        if consignment.delivered_at:
            history.append({
                'status': 'Delivered',
                'description': 'Parcel delivered successfully',
                'timestamp': consignment.delivered_at
            })

        return history


class RedXUtilityController(http.Controller):
    """Utility controller for RedX operations"""

    @http.route('/redx/api/areas', type='jsonrpc', auth='user', methods=['GET'])
    def get_redx_areas(self):
        """Get list of RedX delivery areas"""
        try:
            config = request.env['redx.configuration'].search([('active', '=', True)], limit=1)
            if not config:
                return {'error': 'No active RedX configuration found'}

            areas = request.env['redx.area'].search([('config_id', '=', config.id)])

            areas_data = [{
                'area_id': area.area_id,
                'area_name': area.area_name,
                'area_type': area.area_type,
                'postcode': area.postcode,
                'home_delivery_charge': area.home_delivery_charge,
                'office_delivery_charge': area.office_delivery_charge
            } for area in areas]

            return {'success': True, 'areas': areas_data}

        except Exception as e:
            _logger.error('Error fetching RedX areas: %s', str(e))
            return {'error': str(e)}

    @http.route('/redx/api/calculate-charge', type='jsonrpc', auth='user', methods=['POST'])
    def calculate_redx_charge(self):
        """Calculate RedX delivery charge"""
        try:
            data = request.jsonrequest
            pickup_area_id = data.get('pickup_area_id')
            delivery_area_id = data.get('delivery_area_id')
            weight = data.get('weight', 1.0)
            collection_amount = data.get('collection_amount', 0)

            config = request.env['redx.configuration'].search([('active', '=', True)], limit=1)
            if not config:
                return {'error': 'No active RedX configuration found'}

            from ..models.redx_api import RedXAPI
            api = RedXAPI(config)

            charge_data = api.calculate_charge(
                pickup_area=pickup_area_id,
                delivery_area=delivery_area_id,
                weight=weight,
                collection_amount=collection_amount
            )

            return {'success': True, 'charge': charge_data}

        except Exception as e:
            _logger.error('Error calculating RedX charge: %s', str(e))
            return {'error': str(e)}