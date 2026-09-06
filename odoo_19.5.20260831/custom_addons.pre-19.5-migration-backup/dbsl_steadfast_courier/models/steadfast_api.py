import requests
import json
import logging
from odoo import _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class SteadfastAPI:
    """Steadfast API Integration Class"""

    def __init__(self, config):
        """Initialize API with configuration"""
        self.config = config
        self.base_url = config.base_url
        self.api_key = config.api_key
        self.secret_key = config.secret_key

        # Detect if this is Packzy or Steadfast
        self.is_packzy = 'packzy.com' in self.base_url.lower()

        self.headers = {
            'Api-Key': self.api_key,
            'Secret-Key': self.secret_key,
            'Content-Type': 'application/json'
        }

    def _make_request(self, endpoint, method='GET', data=None):
        """Make HTTP request to Steadfast API"""
        url = f"{self.base_url}{endpoint}"

        try:
            _logger.info(f"Making {method} request to: {url}")
            _logger.info(f"Headers: {dict((k, '***' if 'key' in k.lower() else v) for k, v in self.headers.items())}")

            if method == 'GET':
                response = requests.get(url, headers=self.headers, timeout=30)
            elif method == 'POST':
                response = requests.post(url, headers=self.headers, json=data, timeout=30)
            else:
                raise UserError(_("Unsupported HTTP method: %s") % method)

            _logger.info(f"Response status: {response.status_code}")
            _logger.info(f"Response text: {response.text[:500]}...")  # Log first 500 chars

            response.raise_for_status()
            json_response = response.json()
            _logger.info(f"Parsed JSON response: {json_response}")
            return json_response

        except requests.exceptions.RequestException as e:
            _logger.error(f"Steadfast API Request failed: {str(e)}")
            if hasattr(e, 'response') and e.response is not None:
                _logger.error(f"Response status: {e.response.status_code}")
                _logger.error(f"Response text: {e.response.text}")
            raise UserError(_("API Request failed: %s") % str(e))
        except json.JSONDecodeError as e:
            _logger.error(f"Invalid JSON response from Steadfast API: {str(e)}")
            _logger.error(f"Response text: {response.text}")
            raise UserError(_("Invalid response from API: %s") % str(e))

    def create_order(self, order_data):
        """Create a single order in Steadfast"""
        endpoint = '/create_order'
        response = self._make_request(endpoint, 'POST', order_data)

        if response.get('status') == 200:
            return response.get('consignment', {})
        else:
            raise UserError(_("Order creation failed: %s") % response.get('message', 'Unknown error'))

    def create_bulk_orders(self, orders_data):
        """Create multiple orders in bulk (max 500)"""
        if len(orders_data) > 500:
            raise UserError(_("Maximum 500 orders allowed in bulk creation"))

        endpoint = '/create_order/bulk-order'
        data = {'data': json.dumps(orders_data)}
        response = self._make_request(endpoint, 'POST', data)

        return response

    def get_delivery_status_by_consignment(self, consignment_id):
        """Get delivery status by consignment ID"""
        endpoint = f'/status_by_cid/{consignment_id}'
        response = self._make_request(endpoint, 'GET')

        # Return the full response dict as per API documentation
        # {"status": 200, "delivery_status": "in_review"}
        return response

    def get_delivery_status_by_invoice(self, invoice):
        """Get delivery status by invoice ID"""
        endpoint = f'/status_by_invoice/{invoice}'
        response = self._make_request(endpoint, 'GET')

        # Return the full response dict as per API documentation
        # {"status": 200, "delivery_status": "in_review"}
        return response

    def get_delivery_status_by_tracking(self, tracking_code):
        """Get delivery status by tracking code"""
        endpoint = f'/status_by_trackingcode/{tracking_code}'
        response = self._make_request(endpoint, 'GET')

        # Return the full response dict as per API documentation
        # {"status": 200, "delivery_status": "in_review"}
        return response

    # Alias methods for backward compatibility
    def get_delivery_status_by_consignment_id(self, consignment_id):
        """Alias for get_delivery_status_by_consignment"""
        return self.get_delivery_status_by_consignment(consignment_id)

    def get_delivery_status_by_tracking_code(self, tracking_code):
        """Alias for get_delivery_status_by_tracking"""
        return self.get_delivery_status_by_tracking(tracking_code)

    def get_balance(self):
        """Get current account balance"""
        endpoint = '/get_balance'

        try:
            _logger.info(f"Checking balance at: {self.base_url}{endpoint}")
            response = self._make_request(endpoint, 'GET')

            if response.get('status') == 200:
                return response
            else:
                error_msg = response.get('message', 'Unknown error')
                _logger.error(f"Balance check failed: {error_msg}")
                raise UserError(_("Failed to get balance: %s") % error_msg)
        except Exception as e:
            _logger.error(f"Balance endpoint failed: {str(e)}")
            raise UserError(_("Failed to check balance: %s") % str(e))

    def check_status_by_consignment(self, consignment_id):
        """Check delivery status by consignment ID - Enhanced for log tracking"""
        endpoint = f'/status_by_cid/{consignment_id}'

        try:
            _logger.info(f"Checking consignment status: {self.base_url}{endpoint}")
            response = self._make_request(endpoint, 'GET')

            # Packzy returns simple format: {"status": 200, "delivery_status": "pending"}
            if response.get('status') == 200:
                delivery_status = response.get('delivery_status', 'unknown')
                return {
                    'consignment_id': str(consignment_id),
                    'status': delivery_status,
                    'tracking_message': f"Status: {delivery_status.title()}",
                    'delivery_charge': response.get('delivery_charge', 0.0),
                    'cod_amount': response.get('cod_amount', 0.0),
                    'updated_at': response.get('updated_at', ''),
                }
            elif response.get('data'):
                # Some APIs return data in 'data' field
                data = response.get('data')
                delivery_status = data.get('delivery_status') or data.get('status', 'unknown')
                return {
                    'consignment_id': str(consignment_id),
                    'status': delivery_status,
                    'tracking_message': f"Status: {delivery_status.title()}",
                    'delivery_charge': data.get('delivery_charge', 0.0),
                    'cod_amount': data.get('cod_amount', 0.0),
                    'updated_at': data.get('updated_at', ''),
                }
        except Exception as e:
            _logger.error(f"Consignment status check failed: {str(e)}")

        return None

    def check_status_by_invoice(self, invoice_id):
        """Check delivery status by invoice ID - Enhanced for log tracking"""
        # Try different endpoint patterns based on platform
        endpoints_to_try = []

        if self.is_packzy:
            # Packzy might use different endpoint patterns
            endpoints_to_try = [
                f'/status_by_invoice/{invoice_id}',
                f'/invoice/{invoice_id}/status',
                f'/track-invoice/{invoice_id}',
                f'/order/{invoice_id}/status'
            ]
        else:
            # Standard Steadfast endpoints
            endpoints_to_try = [f'/status_by_invoice/{invoice_id}']

        for endpoint in endpoints_to_try:
            try:
                _logger.info(f"Trying endpoint: {self.base_url}{endpoint}")
                response = self._make_request(endpoint, 'GET')

                # Check for successful response
                if response.get('status') == 200 or response.get('success') == True:
                    # Return normalized data structure for log tracking
                    return {
                        'invoice': invoice_id,
                        'status': response.get('delivery_status') or response.get('status_name', 'unknown'),
                        'tracking_message': f"Status: {response.get('delivery_status') or response.get('status_name', 'Unknown')}",
                        'delivery_charge': response.get('delivery_charge', 0.0),
                        'cod_amount': response.get('cod_amount', 0.0),
                        'updated_at': response.get('updated_at') or response.get('last_update', ''),
                        'consignment_id': response.get('consignment_id', ''),
                    }
                elif response.get('data'):
                    # Some APIs return data in 'data' field
                    data = response.get('data')
                    return {
                        'invoice': invoice_id,
                        'status': data.get('delivery_status') or data.get('status', 'unknown'),
                        'tracking_message': f"Status: {data.get('delivery_status') or data.get('status', 'Unknown')}",
                        'delivery_charge': data.get('delivery_charge', 0.0),
                        'cod_amount': data.get('cod_amount', 0.0),
                        'updated_at': data.get('updated_at') or data.get('last_update', ''),
                        'consignment_id': data.get('consignment_id', ''),
                    }
            except Exception as e:
                _logger.warning(f"Endpoint {endpoint} failed: {str(e)}")
                continue

        return None

    def check_status_by_tracking(self, tracking_code):
        """Check delivery status by tracking code - Enhanced for log tracking"""
        endpoint = f'/status_by_trackingcode/{tracking_code}'

        try:
            _logger.info(f"Checking tracking status: {self.base_url}{endpoint}")
            response = self._make_request(endpoint, 'GET')

            # Packzy returns simple format: {"status": 200, "delivery_status": "pending"}
            if response.get('status') == 200:
                delivery_status = response.get('delivery_status', 'unknown')
                return {
                    'tracking_code': tracking_code,
                    'status': delivery_status,
                    'tracking_message': f"Status: {delivery_status.title()}",
                    'delivery_charge': response.get('delivery_charge', 0.0),
                    'cod_amount': response.get('cod_amount', 0.0),
                    'updated_at': response.get('updated_at', ''),
                    'consignment_id': response.get('consignment_id', ''),
                    'invoice': response.get('invoice', ''),
                }
            elif response.get('data'):
                # Some APIs return data in 'data' field
                data = response.get('data')
                delivery_status = data.get('delivery_status') or data.get('status', 'unknown')
                return {
                    'tracking_code': tracking_code,
                    'status': delivery_status,
                    'tracking_message': f"Status: {delivery_status.title()}",
                    'delivery_charge': data.get('delivery_charge', 0.0),
                    'cod_amount': data.get('cod_amount', 0.0),
                    'updated_at': data.get('updated_at', ''),
                    'consignment_id': data.get('consignment_id', ''),
                    'invoice': data.get('invoice', ''),
                }
        except Exception as e:
            _logger.error(f"Tracking endpoint failed: {str(e)}")

        return None

    def create_return_request(self, consignment_data, reason=None):
        """Create a return request"""
        endpoint = '/create_return_request'
        data = consignment_data.copy()
        if reason:
            data['reason'] = reason

        response = self._make_request(endpoint, 'POST', data)
        return response

    def get_return_request(self, request_id):
        """Get single return request details"""
        endpoint = f'/get_return_request/{request_id}'
        response = self._make_request(endpoint, 'GET')

        return response

    def get_return_requests(self):
        """Get all return requests"""
        endpoint = '/get_return_requests'
        response = self._make_request(endpoint, 'GET')

        return response

    @staticmethod
    def prepare_order_data(sale_order, delivery_type='0'):
        """Prepare order data for Steadfast API from Odoo sale order"""
        partner = sale_order.partner_shipping_id or sale_order.partner_id

        # Calculate COD amount
        cod_amount = 0
        if sale_order.payment_term_id and sale_order.payment_term_id.name.lower() in ['cod', 'cash on delivery']:
            cod_amount = sale_order.amount_total

        # Prepare address
        address_parts = []
        if partner.street:
            address_parts.append(partner.street)
        if partner.street2:
            address_parts.append(partner.street2)
        if partner.city:
            address_parts.append(partner.city)
        if partner.state_id:
            address_parts.append(partner.state_id.name)
        if partner.zip:
            address_parts.append(partner.zip)

        address = ', '.join(filter(None, address_parts))

        # Prepare item description
        items = []
        for line in sale_order.order_line:
            if line.product_id:
                items.append(f"{line.product_id.name} (Qty: {line.product_uom_qty})")

        item_description = '; '.join(items)

        order_data = {
            'invoice': sale_order.name,
            'recipient_name': partner.name,
            'recipient_phone': partner.phone or '',
            'recipient_address': address,
            'cod_amount': cod_amount,
            'delivery_type': int(delivery_type),
        }

        # Optional fields
        if partner.email:
            order_data['recipient_email'] = partner.email

        if sale_order.note:
            order_data['note'] = sale_order.note

        if item_description:
            order_data['item_description'] = item_description

        # Alternative phone (not available in basic res.partner)
        # if partner.phone:
        #     order_data['alternative_phone'] = partner.phone

        # Total lot (number of different products)
        order_data['total_lot'] = len(sale_order.order_line.filtered('product_id'))

        return order_data

    @staticmethod
    def get_delivery_status_mapping():
        """Get mapping of Steadfast delivery statuses to Odoo-friendly names"""
        return {
            'pending': 'Pending',
            'delivered_approval_pending': 'Delivered (Approval Pending)',
            'partial_delivered_approval_pending': 'Partially Delivered (Approval Pending)',
            'cancelled_approval_pending': 'Cancelled (Approval Pending)',
            'unknown_approval_pending': 'Unknown (Approval Pending)',
            'delivered': 'Delivered',
            'partial_delivered': 'Partially Delivered',
            'cancelled': 'Cancelled',
            'hold': 'On Hold',
            'in_review': 'In Review',
            'unknown': 'Unknown'
        }

    @staticmethod
    def get_return_status_mapping():
        """Get mapping of return request statuses"""
        return {
            'pending': 'Pending',
            'approved': 'Approved',
            'processing': 'Processing',
            'completed': 'Completed',
            'cancelled': 'Cancelled'
        }