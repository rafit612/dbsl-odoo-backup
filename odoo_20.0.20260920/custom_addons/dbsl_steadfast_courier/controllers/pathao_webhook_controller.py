# -*- coding: utf-8 -*-

import json
import logging
from odoo import http, _, fields
from odoo.http import request
from werkzeug.wrappers import Response

_logger = logging.getLogger(__name__)


class PathaoWebhookController(http.Controller):

    @http.route('/pathao/webhook/status_update', type='jsonrpc', auth='public', methods=['POST'], csrf=False)
    def pathao_status_webhook(self):
        """Handle Pathao webhook status updates"""
        import time
        start_time = time.time()
        config = None
        webhook_log = None

        # Prepare request information for logging
        request_headers = dict(request.httprequest.headers)
        request_ip = request.httprequest.environ.get('REMOTE_ADDR', 'unknown')
        user_agent = request_headers.get('User-Agent', 'unknown')

        try:
            # Get JSON data from request
            if hasattr(request, 'jsonrequest'):
                data = request.jsonrequest
            elif hasattr(request, 'get_json_data'):
                data = request.get_json_data()
            else:
                # Fallback for different Odoo versions
                data = json.loads(request.httprequest.data.decode('utf-8'))

            _logger.info('Pathao Webhook received: %s', json.dumps(data, indent=2))

            # Verify webhook secret - Pathao SENDS X-PATHAO-Signature header or X-Pathao-Merchant-Webhook-Integration-Secret
            headers = request.httprequest.headers
            webhook_signature = headers.get('X-PATHAO-Signature')
            merchant_webhook_secret = headers.get('X-Pathao-Merchant-Webhook-Integration-Secret')

            # Get configuration to verify secret
            config = request.env['pathao.configuration'].sudo().search([('is_active', '=', True)], limit=1)

            # Extract data for logging
            consignment_id = data.get('consignment_id')
            merchant_order_id = data.get('merchant_order_id')
            event = data.get('event')
            updated_at = data.get('updated_at')
            timestamp = data.get('timestamp')
            store_id = data.get('store_id')
            collected_amount = data.get('collected_amount', 0)
            reason = data.get('reason', '')

            # Validate webhook secret - check both possible headers
            is_valid_signature = False
            if config and config.webhook_secret:
                # Check X-PATHAO-Signature header
                if webhook_signature == config.webhook_secret:
                    is_valid_signature = True
                # Check X-Pathao-Merchant-Webhook-Integration-Secret header
                elif merchant_webhook_secret == config.webhook_secret:
                    is_valid_signature = True

            if config and config.webhook_secret and not is_valid_signature:
                _logger.warning('Invalid webhook signature received. Expected: %s, Got X-PATHAO-Signature: %s, Got X-Pathao-Merchant-Webhook-Integration-Secret: %s',
                               config.webhook_secret, webhook_signature, merchant_webhook_secret)
                response_time = time.time() - start_time

                # Create log entry for invalid signature
                webhook_log = request.env['webhook.log'].sudo().create_webhook_log(
                    provider='pathao',
                    endpoint='/pathao/webhook/status_update',
                    method='POST',
                    request_headers=request_headers,
                    request_body=data,
                    request_ip=request_ip,
                    user_agent=user_agent,
                    status_code=401,
                    response_body={'status': 'error', 'message': 'Invalid webhook signature'},
                    response_time=response_time,
                    processing_status='error',
                    error_message=f'Invalid X-PATHAO-Signature header. Expected: {config.webhook_secret}, Got: {webhook_signature}',
                    consignment_id=consignment_id,
                    merchant_order_id=merchant_order_id,
                    event_type=event,
                )

                # Return error response with 401 status
                return Response(
                    json.dumps({
                        'status': 'error',
                        'message': 'Invalid webhook signature',
                        'timestamp': fields.Datetime.now().isoformat()
                    }),
                    status=401,
                    mimetype='application/json'
                )

            if not consignment_id:
                _logger.warning('No consignment_id in webhook data')
                response_time = time.time() - start_time

                # Create log entry for missing consignment_id
                webhook_log = request.env['webhook.log'].sudo().create_webhook_log(
                    provider='pathao',
                    endpoint='/pathao/webhook/status_update',
                    method='POST',
                    request_headers=request_headers,
                    request_body=data,
                    request_ip=request_ip,
                    user_agent=user_agent,
                    status_code=400,
                    response_body={'status': 'error', 'message': 'No consignment_id provided'},
                    response_time=response_time,
                    processing_status='error',
                    error_message='Missing consignment_id in webhook payload',
                    merchant_order_id=merchant_order_id,
                    event_type=event,
                )

                # Return error response with 400 status
                return Response(
                    json.dumps({
                        'status': 'error',
                        'message': 'No consignment_id provided',
                        'timestamp': fields.Datetime.now().isoformat()
                    }),
                    status=400,
                    mimetype='application/json'
                )

            # Find the consignment
            consignment = request.env['pathao.consignment'].sudo().search([
                ('consignment_id', '=', consignment_id)
            ], limit=1)

            if not consignment:
                _logger.info('Internal consignment not found: %s, trying log consignment', consignment_id)

                # Try to find or create log consignment
                log_consignment = request.env['pathao.log.consignment'].sudo().search([
                    ('consignment_id', '=', consignment_id)
                ], limit=1)

                if not log_consignment:
                    _logger.info('Creating new log consignment for webhook: %s', consignment_id)

                    # Map webhook events to internal states
                    status_mapping = {
                        'order.pickup-cancelled': 'pickup_cancelled',
                        'order.at-sorting-hub': 'at_sorting_hub',
                        'order.in-transit': 'in_transit',
                        'order.received-at-last-mile-hub': 'received_at_last_mile',
                        'order.assigned-for-delivery': 'assigned_for_delivery',
                        'order.delivered': 'delivered',
                        'order.partial-delivery': 'partial_delivery',
                        'order.return': 'returned',
                        'order.delivery-failed': 'delivery_failed'
                    }

                    mapped_status = status_mapping.get(event, 'unknown')

                    # Create log consignment
                    log_consignment = request.env['pathao.log.consignment'].sudo().create({
                        'consignment_id': consignment_id,
                        'merchant_order_id': merchant_order_id,
                        'order_status_slug': mapped_status,
                        'api_updated_at': updated_at,
                        'pathao_config_id': config.id if config else False,
                        'source_type': 'webhook',
                        'auto_check_enabled': True,
                        'notes': f'Auto-created from webhook event: {event}',
                    })

                    # Log creation message
                    log_consignment.message_post(
                        body=_("📦 Auto-Created from Pathao Webhook\n"
                              "Event: %s\n"
                              "Consignment ID: %s\n"
                              "Merchant Order ID: %s\n"
                              "Initial Status: %s\n"
                              "API Updated At: %s\n"
                              "Auto Check: Enabled\n"
                              "Creation Time: %s") % (
                                  event,
                                  consignment_id,
                                  merchant_order_id or 'N/A',
                                  mapped_status,
                                  updated_at or 'N/A',
                                  fields.Datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                              ),
                        message_type='notification'
                    )

                    action_taken = 'created'
                else:
                    # Update existing log consignment
                    status_mapping = {
                        'order.pickup-cancelled': 'pickup_cancelled',
                        'order.at-sorting-hub': 'at_sorting_hub',
                        'order.in-transit': 'in_transit',
                        'order.received-at-last-mile-hub': 'received_at_last_mile',
                        'order.assigned-for-delivery': 'assigned_for_delivery',
                        'order.delivered': 'delivered',
                        'order.partial-delivery': 'partial_delivery',
                        'order.return': 'returned',
                        'order.delivery-failed': 'delivery_failed'
                    }

                    old_status = log_consignment.order_status_slug
                    new_status = status_mapping.get(event, log_consignment.order_status_slug)

                    update_data = {
                        'order_status_slug': new_status,
                        'api_updated_at': updated_at,
                        'last_status_update': request.env.cr.now(),
                    }

                    if merchant_order_id and not log_consignment.merchant_order_id:
                        update_data['merchant_order_id'] = merchant_order_id

                    log_consignment.write(update_data)

                    # Update stage based on status
                    log_consignment._update_stage_from_status()

                    action_taken = 'updated'

                # Post webhook update message to log consignment
                event_messages = {
                    'order.pickup-cancelled': 'Pickup has been cancelled',
                    'order.at-sorting-hub': 'Package has arrived at sorting hub',
                    'order.in-transit': 'Package is in transit',
                    'order.received-at-last-mile-hub': 'Package received at last mile hub',
                    'order.assigned-for-delivery': 'Package assigned for delivery',
                    'order.delivered': f'Package delivered successfully. Collected amount: ৳{collected_amount}',
                    'order.partial-delivery': f'Partial delivery completed. Collected: ৳{collected_amount}. Reason: {reason}',
                    'order.return': 'Package is being returned',
                    'order.delivery-failed': f'Delivery failed. Reason: {reason}'
                }

                message = event_messages.get(event, f'Status updated: {event}')
                log_consignment.message_post(
                    body=f"🪝 Pathao Webhook Update\n{message}",
                    subject='Pathao Webhook Status Update'
                )

                _logger.info('Pathao webhook processed successfully for log consignment: %s (%s)', consignment_id, action_taken)

                # Calculate response time and create success log entry
                response_time = time.time() - start_time
                response_body = {'status': 'success', 'message': f'Webhook processed successfully (log consignment {action_taken})'}

                webhook_log = request.env['webhook.log'].sudo().create_webhook_log(
                    provider='pathao',
                    endpoint='/pathao/webhook/status_update',
                    method='POST',
                    request_headers=request_headers,
                    request_body=data,
                    request_ip=request_ip,
                    user_agent=user_agent,
                    status_code=202,
                    response_body=response_body,
                    response_time=response_time,
                    processing_status='success',
                    processing_details=f'Successfully {action_taken} log consignment {consignment_id} with event {event}',
                    consignment_id=consignment_id,
                    merchant_order_id=merchant_order_id,
                    event_type=event,
                    related_record=log_consignment,
                )

                # Return success response
                webhook_secret = config.webhook_secret if config else 'f3992ecc-59da-4cbe-a049-a13da2018d51'

                response_data = {
                    'status': 'success',
                    'message': f'Webhook processed successfully (log consignment {action_taken})',
                    'timestamp': fields.Datetime.now().isoformat()
                }

                response = Response(
                    json.dumps(response_data),
                    status=202,
                    mimetype='application/json'
                )

                if webhook_secret:
                    response.headers['X-Pathao-Merchant-Webhook-Integration-Secret'] = webhook_secret

                return response

            # Map webhook events to internal states
            event_state_mapping = {
                'order.pickup-cancelled': 'pickup_cancelled',
                'order.at-sorting-hub': 'at_sorting_hub',
                'order.in-transit': 'in_transit',
                'order.received-at-last-mile-hub': 'received_at_last_mile',
                'order.assigned-for-delivery': 'assigned_for_delivery',
                'order.delivered': 'delivered',
                'order.partial-delivery': 'partial_delivery',
                'order.return': 'returned',
                'order.delivery-failed': 'delivery_failed'
            }

            new_state = event_state_mapping.get(event, consignment.state)

            # Update consignment
            update_data = {
                'state': new_state,
                'updated_at': updated_at,
                'last_status_sync': request.env.cr.now(),
            }

            # Handle delivered status
            if event == 'order.delivered':
                update_data.update({
                    'delivered_date': updated_at,
                    'collected_amount': collected_amount
                })

            # Handle partial delivery
            if event == 'order.partial-delivery':
                update_data.update({
                    'collected_amount': collected_amount,
                    'delivery_reason': reason
                })

            # Handle failed delivery
            if event == 'order.delivery-failed':
                update_data['delivery_reason'] = reason

            consignment.write(update_data)

            # Post message to chatter
            event_messages = {
                'order.pickup-cancelled': 'Pickup has been cancelled',
                'order.at-sorting-hub': 'Package has arrived at sorting hub',
                'order.in-transit': 'Package is in transit',
                'order.received-at-last-mile-hub': 'Package received at last mile hub',
                'order.assigned-for-delivery': 'Package assigned for delivery',
                'order.delivered': f'Package delivered successfully. Collected amount: ৳{collected_amount}',
                'order.partial-delivery': f'Partial delivery completed. Collected: ৳{collected_amount}. Reason: {reason}',
                'order.return': 'Package is being returned',
                'order.delivery-failed': f'Delivery failed. Reason: {reason}'
            }

            message = event_messages.get(event, f'Status updated: {event}')
            consignment.message_post(
                body=message,
                subject='Pathao Status Update'
            )

            _logger.info('Pathao webhook processed successfully for consignment: %s', consignment_id)

            # Calculate response time and create success log entry
            response_time = time.time() - start_time
            response_body = {'status': 'success', 'message': 'Webhook processed successfully'}

            webhook_log = request.env['webhook.log'].sudo().create_webhook_log(
                provider='pathao',
                endpoint='/pathao/webhook/status_update',
                method='POST',
                request_headers=request_headers,
                request_body=data,
                request_ip=request_ip,
                user_agent=user_agent,
                status_code=202,
                response_body=response_body,
                response_time=response_time,
                processing_status='success',
                processing_details=f'Successfully updated consignment {consignment_id} from state {consignment.state} with event {event}',
                consignment_id=consignment_id,
                merchant_order_id=merchant_order_id,
                event_type=event,
                related_record=consignment,
            )

            # CRITICAL: Return proper 202 response using Werkzeug Response
            webhook_secret = config.webhook_secret if config else 'f3992ecc-59da-4cbe-a049-a13da2018d51'

            response_data = {
                'status': 'success',
                'message': 'Webhook processed successfully',
                'timestamp': fields.Datetime.now().isoformat()
            }

            response = Response(
                json.dumps(response_data),
                status=202,  # CRITICAL: This ensures 202 status code
                mimetype='application/json'
            )

            if webhook_secret:
                response.headers['X-Pathao-Merchant-Webhook-Integration-Secret'] = webhook_secret

            return response

        except Exception as e:
            _logger.error('Error processing Pathao webhook: %s', str(e), exc_info=True)

            # Calculate response time and create error log entry
            response_time = time.time() - start_time
            response_body = {'status': 'error', 'message': str(e)}

            try:
                webhook_log = request.env['webhook.log'].sudo().create_webhook_log(
                    provider='pathao',
                    endpoint='/pathao/webhook/status_update',
                    method='POST',
                    request_headers=request_headers,
                    request_body=data if 'data' in locals() else 'Failed to parse request body',
                    request_ip=request_ip,
                    user_agent=user_agent,
                    status_code=500,
                    response_body=response_body,
                    response_time=response_time,
                    processing_status='error',
                    error_message=str(e),
                    consignment_id=consignment_id if 'consignment_id' in locals() else None,
                    merchant_order_id=merchant_order_id if 'merchant_order_id' in locals() else None,
                    event_type=event if 'event' in locals() else None,
                )
            except Exception as log_error:
                _logger.error(f'Failed to create webhook log entry: {str(log_error)}')

            # Return error response with 500 status
            return Response(
                json.dumps({
                    'status': 'error',
                    'message': str(e),
                    'timestamp': fields.Datetime.now().isoformat()
                }),
                status=500,
                mimetype='application/json'
            )

    @http.route('/pathao/webhook/test', type='http', auth='public', methods=['POST'], csrf=False)
    def pathao_webhook_test(self):
        """Test endpoint for webhook verification - returns 202 status code"""
        import time
        start_time = time.time()

        # Prepare request information for logging
        request_headers = dict(request.httprequest.headers)
        request_ip = request.httprequest.environ.get('REMOTE_ADDR', 'unknown')
        user_agent = request_headers.get('User-Agent', 'unknown')

        try:
            # Get request body if any
            request_body = None
            if hasattr(request.httprequest, 'data') and request.httprequest.data:
                try:
                    request_body = request.httprequest.data.decode('utf-8')
                except:
                    request_body = 'Could not decode request body'

            config = request.env['pathao.configuration'].sudo().search([('is_active', '=', True)], limit=1)
            webhook_secret = config.webhook_secret if config else 'f3992ecc-59da-4cbe-a049-a13da2018d51'

            response_body = {
                'status': 'success',
                'message': 'Pathao webhook endpoint is working',
                'event': 'webhook_integration',
                'timestamp': fields.Datetime.now().isoformat()
            }

            # Calculate response time and create log entry
            response_time = time.time() - start_time

            webhook_log = request.env['webhook.log'].sudo().create_webhook_log(
                provider='pathao',
                endpoint='/pathao/webhook/test',
                method='POST',
                request_headers=request_headers,
                request_body=request_body,
                request_ip=request_ip,
                user_agent=user_agent,
                status_code=202,
                response_body=response_body,
                response_time=response_time,
                processing_status='success',
                processing_details='Webhook test endpoint accessed successfully',
                event_type='webhook_integration',
            )

            # CRITICAL: Create proper HTTP response with 202 status using Werkzeug Response
            response = Response(
                json.dumps(response_body),
                status=202,  # CRITICAL: This ensures 202 status code
                mimetype='application/json'
            )
            response.headers['X-Pathao-Merchant-Webhook-Integration-Secret'] = webhook_secret
            return response

        except Exception as e:
            _logger.error('Error in Pathao webhook test endpoint: %s', str(e), exc_info=True)

            # Calculate response time and create error log entry
            response_time = time.time() - start_time

            try:
                webhook_log = request.env['webhook.log'].sudo().create_webhook_log(
                    provider='pathao',
                    endpoint='/pathao/webhook/test',
                    method='POST',
                    request_headers=request_headers,
                    request_body=request_body if 'request_body' in locals() else 'Failed to get request body',
                    request_ip=request_ip,
                    user_agent=user_agent,
                    status_code=500,
                    response_body={'status': 'error', 'message': str(e)},
                    response_time=response_time,
                    processing_status='error',
                    error_message=str(e),
                    event_type='webhook_integration',
                )
            except Exception as log_error:
                _logger.error(f'Failed to create webhook test log entry: {str(log_error)}')

            # Return error response with proper HTTP status
            return Response(
                json.dumps({
                    'status': 'error',
                    'message': str(e),
                    'timestamp': fields.Datetime.now().isoformat()
                }),
                status=500,
                mimetype='application/json'
            )

    # Remove the old helper methods as they're replaced with direct Response usage
    def _create_success_response(self, message, webhook_secret=None):
        """DEPRECATED: Use direct Response object instead"""
        response_data = {
            'status': 'success',
            'message': message,
            'timestamp': fields.Datetime.now().isoformat()
        }

        response = Response(
            json.dumps(response_data),
            status=202,
            mimetype='application/json'
        )

        if webhook_secret:
            response.headers['X-Pathao-Merchant-Webhook-Integration-Secret'] = webhook_secret

        return response

    def _create_error_response(self, message, status_code=400):
        """DEPRECATED: Use direct Response object instead"""
        response_data = {
            'status': 'error',
            'message': message,
            'timestamp': fields.Datetime.now().isoformat()
        }

        return Response(
            json.dumps(response_data),
            status=status_code,
            mimetype='application/json'
        )

    def _create_webhook_response(self, message, webhook_secret=None, status='success'):
        """DEPRECATED: Use direct Response object instead"""
        if status == 'success':
            return self._create_success_response(message, webhook_secret)
        else:
            return self._create_error_response(message, 400)


# Keep the other controllers unchanged
class PathaoTrackingController(http.Controller):

    @http.route(['/pathao/track/<string:consignment_id>'], type='http', auth='public', website=True)
    def pathao_track_consignment(self, consignment_id, **kwargs):
        """Public tracking page for Pathao consignments"""
        try:
            consignment = request.env['pathao.consignment'].sudo().search([
                ('consignment_id', '=', consignment_id)
            ], limit=1)

            if not consignment:
                return request.render('dbsl_steadfast_courier.pathao_tracking_not_found', {
                    'consignment_id': consignment_id
                })

            # Get tracking history (you might want to implement this)
            tracking_events = [
                {
                    'status': consignment.state.replace('_', ' ').title(),
                    'description': consignment.order_status or 'Status updated',
                    'timestamp': consignment.updated_at or consignment.create_date
                }
            ]

            return request.render('dbsl_steadfast_courier.pathao_tracking_page', {
                'consignment': consignment,
                'tracking_events': tracking_events
            })

        except Exception as e:
            _logger.error('Error in Pathao tracking page: %s', str(e))
            return request.render('dbsl_steadfast_courier.pathao_tracking_error', {
                'error_message': str(e)
            })

    @http.route('/pathao/api/track', type='jsonrpc', auth='public', methods=['POST'])
    def pathao_api_track(self):
        """API endpoint for tracking consignments"""
        try:
            data = request.jsonrequest
            consignment_id = data.get('consignment_id')

            if not consignment_id:
                return {'error': 'Consignment ID is required'}

            consignment = request.env['pathao.consignment'].sudo().search([
                ('consignment_id', '=', consignment_id)
            ], limit=1)

            if not consignment:
                return {'error': 'Consignment not found'}

            # Try to sync latest status
            try:
                consignment.sync_order_status()
            except:
                pass  # Continue even if sync fails

            return {
                'success': True,
                'data': {
                    'consignment_id': consignment.consignment_id,
                    'merchant_order_id': consignment.merchant_order_id,
                    'recipient_name': consignment.recipient_name,
                    'recipient_phone': consignment.recipient_phone,
                    'status': consignment.state,
                    'order_status': consignment.order_status,
                    'delivery_fee': consignment.delivery_fee,
                    'cod_amount': consignment.amount_to_collect,
                    'collected_amount': consignment.collected_amount,
                    'created_at': consignment.created_at.isoformat() if consignment.created_at else None,
                    'updated_at': consignment.updated_at.isoformat() if consignment.updated_at else None,
                    'delivered_date': consignment.delivered_date.isoformat() if consignment.delivered_date else None
                }
            }

        except Exception as e:
            _logger.error('Error in Pathao API tracking: %s', str(e))
            return {'error': str(e)}


class PathaoUtilityController(http.Controller):

    @http.route('/pathao/api/cities', type='jsonrpc', auth='user', methods=['GET'])
    def get_pathao_cities(self):
        """Get list of Pathao cities"""
        try:
            config = request.env['pathao.configuration'].search([('is_active', '=', True)], limit=1)
            if not config:
                return {'error': 'No active Pathao configuration found'}

            if not config.access_token:
                config.issue_access_token()

            url = f"{config.get_base_url()}/aladdin/api/v1/city-list"
            headers = config.get_headers()

            import requests
            response = requests.get(url, headers=headers)
            response.raise_for_status()

            data = response.json()
            cities = data.get('data', {}).get('data', [])

            return {'success': True, 'cities': cities}

        except Exception as e:
            _logger.error('Error fetching Pathao cities: %s', str(e))
            return {'error': str(e)}

    @http.route('/pathao/api/zones/<int:city_id>', type='jsonrpc', auth='user', methods=['GET'])
    def get_pathao_zones(self, city_id):
        """Get list of zones for a city"""
        try:
            config = request.env['pathao.configuration'].search([('is_active', '=', True)], limit=1)
            if not config:
                return {'error': 'No active Pathao configuration found'}

            if not config.access_token:
                config.issue_access_token()

            url = f"{config.get_base_url()}/aladdin/api/v1/cities/{city_id}/zone-list"
            headers = config.get_headers()

            import requests
            response = requests.get(url, headers=headers)
            response.raise_for_status()

            data = response.json()
            zones = data.get('data', {}).get('data', [])

            return {'success': True, 'zones': zones}

        except Exception as e:
            _logger.error('Error fetching Pathao zones: %s', str(e))
            return {'error': str(e)}

    @http.route('/pathao/api/areas/<int:zone_id>', type='jsonrpc', auth='user', methods=['GET'])
    def get_pathao_areas(self, zone_id):
        """Get list of areas for a zone"""
        try:
            config = request.env['pathao.configuration'].search([('is_active', '=', True)], limit=1)
            if not config:
                return {'error': 'No active Pathao configuration found'}

            if not config.access_token:
                config.issue_access_token()

            url = f"{config.get_base_url()}/aladdin/api/v1/zones/{zone_id}/area-list"
            headers = config.get_headers()

            import requests
            response = requests.get(url, headers=headers)
            response.raise_for_status()

            data = response.json()
            areas = data.get('data', {}).get('data', [])

            return {'success': True, 'areas': areas}

        except Exception as e:
            _logger.error('Error fetching Pathao areas: %s', str(e))
            return {'error': str(e)}