# -*- coding: utf-8 -*-

import requests
import json
import logging
from odoo import _
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)


class RedXAPI:
    """RedX API Integration Class"""

    def __init__(self, config):
        """Initialize API with configuration"""
        self.config = config
        self.base_url = config.base_url
        self.api_key = config.api_key
        self.secret_key = config.secret_key
        self.headers = {
            'API-ACCESS-TOKEN': f'Bearer {self.api_key}',
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }

    def _make_request(self, endpoint, method='GET', data=None):
        """Make HTTP request to RedX API"""
        url = f"{self.base_url}{endpoint}"

        try:
            if method == 'GET':
                response = requests.get(url, headers=self.headers, timeout=30)
            elif method == 'POST':
                response = requests.post(url, headers=self.headers, json=data, timeout=30)
            elif method == 'PUT':
                response = requests.put(url, headers=self.headers, json=data, timeout=30)
            elif method == 'DELETE':
                response = requests.delete(url, headers=self.headers, timeout=30)
            else:
                raise UserError(_("Unsupported HTTP method: %s") % method)

            response.raise_for_status()
            return response.json()

        except requests.exceptions.RequestException as e:
            _logger.error(f"RedX API Request failed: {str(e)}")
            raise UserError(_("API Request failed: %s") % str(e))
        except json.JSONDecodeError as e:
            _logger.error(f"Invalid JSON response from RedX API: {str(e)}")
            raise UserError(_("Invalid response from API: %s") % str(e))

    def create_parcel(self, parcel_data):
        """Create a parcel in RedX"""
        endpoint = '/parcel'
        response = self._make_request(endpoint, 'POST', parcel_data)

        # According to API documentation, response should be: {"tracking_id": "20A312THJDJ8"}
        if isinstance(response, dict) and 'tracking_id' in response:
            return response
        else:
            # Log the actual response for debugging
            _logger.error(f"Unexpected RedX create parcel response: {response}")
            raise UserError(_("Parcel creation failed: Unexpected API response format. Response: %s") % str(response))

    def get_parcel_details(self, tracking_id):
        """Get parcel details by tracking ID"""
        endpoint = f'/parcel/info/{tracking_id}'
        response = self._make_request(endpoint, 'GET')

        # RedX API returns parcel directly without response_code wrapper
        if isinstance(response, dict) and 'parcel' in response:
            return response.get('parcel', {})
        else:
            # Log the actual response for debugging
            _logger.error(f"Unexpected RedX parcel details response: {response}")
            raise UserError(_("Failed to get parcel details: Unexpected API response format"))

    def get_parcel_status(self, tracking_id):
        """Get parcel status by tracking ID"""
        parcel_data = self.get_parcel_details(tracking_id)
        return parcel_data.get('parcel_status', 'unknown')

    def cancel_parcel(self, tracking_id):
        """Cancel a parcel"""
        endpoint = f'/parcels'
        response = self._make_request(endpoint, 'PUT')

        if response.get('response_code') == 200:
            return response
        else:
            raise UserError(_("Parcel cancellation failed: %s") % response.get('message', 'Unknown error'))

    def get_areas(self):
        """Get list of all delivery areas"""
        endpoint = '/areas'
        response = self._make_request(endpoint, 'GET')

        # RedX API returns areas directly without response_code wrapper
        if isinstance(response, dict) and 'areas' in response:
            return response.get('areas', [])
        else:
            # Log the actual response for debugging
            _logger.error(f"Unexpected RedX API response: {response}")
            raise UserError(_("Failed to get areas: Unexpected API response format"))

    def get_areas_by_postal_code(self, post_code):
        """Get areas by postal code"""
        endpoint = f'/areas?post_code={post_code}'
        response = self._make_request(endpoint, 'GET')

        if isinstance(response, dict) and 'areas' in response:
            return response.get('areas', [])
        else:
            _logger.error(f"Unexpected RedX API response for postal code {post_code}: {response}")
            raise UserError(_("Failed to get areas by postal code: Unexpected API response format"))

    def get_areas_by_district(self, district_name):
        """Get areas by district name"""
        endpoint = f'/areas?district_name={district_name}'
        response = self._make_request(endpoint, 'GET')

        if isinstance(response, dict) and 'areas' in response:
            return response.get('areas', [])
        else:
            _logger.error(f"Unexpected RedX API response for district {district_name}: {response}")
            raise UserError(_("Failed to get areas by district: Unexpected API response format"))

    def calculate_charge(self, pickup_area, delivery_area, weight, collection_amount=0):
        """Calculate delivery charge"""
        endpoint = '/charge/charge_calculator'
        data = {
            'pickup_area_id': pickup_area,
            'delivery_area_id': delivery_area,
            'parcel_weight': weight,
            'collection_amount': collection_amount
        }

        response = self._make_request(endpoint, 'POST', data)

        if response.get('response_code') == 200:
            return response.get('charge', {})
        else:
            raise UserError(_("Charge calculation failed: %s") % response.get('message', 'Unknown error'))

    def get_pickup_stores(self):
        """Get list of all pickup stores"""
        endpoint = '/pickup/stores'
        response = self._make_request(endpoint, 'GET')

        if isinstance(response, dict) and 'pickup_stores' in response:
            return response
        else:
            _logger.error(f"Unexpected RedX pickup stores response: {response}")
            raise UserError(_("Failed to get pickup stores: Unexpected API response format"))

    def get_pickup_store_details(self, pickup_store_id):
        """Get detailed information for a specific pickup store"""
        endpoint = f'/pickup/store/info/{pickup_store_id}'
        response = self._make_request(endpoint, 'GET')

        if isinstance(response, dict) and 'pickup_store' in response:
            return response.get('pickup_store', {})
        else:
            _logger.error(f"Unexpected RedX pickup store details response: {response}")
            raise UserError(_("Failed to get pickup store details: Unexpected API response format"))

    def create_pickup_store(self, name, phone, address, area_id):
        """Create a new pickup store"""
        endpoint = '/pickup/store'
        data = {
            'name': name,
            'phone': phone,
            'address': address,
            'area_id': area_id
        }

        response = self._make_request(endpoint, 'POST', data)

        # RedX returns the created store data directly
        if isinstance(response, dict) and 'id' in response:
            return response
        else:
            _logger.error(f"Unexpected RedX create pickup store response: {response}")
            raise UserError(_("Failed to create pickup store: Unexpected API response format"))

    @staticmethod
    def prepare_parcel_data(sale_order, pickup_store_id, delivery_area_id):
        """Prepare parcel data for RedX API from Odoo sale order"""
        partner = sale_order.partner_shipping_id or sale_order.partner_id

        # Calculate COD amount
        collection_amount = 0
        if sale_order.payment_term_id and sale_order.payment_term_id.name.lower() in ['cod', 'cash on delivery']:
            collection_amount = sale_order.amount_total

        # Calculate total weight
        total_weight = sum(line.product_id.weight * line.product_uom_qty for line in sale_order.order_line if line.product_id.weight)
        if not total_weight:
            total_weight = 1.0  # Default weight

        # Prepare address
        address_parts = []
        if partner.street:
            address_parts.append(partner.street)
        if partner.street2:
            address_parts.append(partner.street2)
        if partner.city:
            address_parts.append(partner.city)

        customer_address = ', '.join(filter(None, address_parts))

        # Find delivery area name from area ID
        delivery_area_name = "Unknown Area"
        try:
            redx_area = sale_order.env['redx.area'].browse(delivery_area_id)
            if redx_area:
                delivery_area_name = redx_area.area_name
        except:
            pass

        # Prepare parcel details according to API spec
        parcel_details_json = []
        total_declared_value = 0
        for line in sale_order.order_line:
            if line.product_id:
                item_value = line.price_subtotal
                total_declared_value += item_value
                parcel_details_json.append({
                    'name': line.product_id.name,
                    'category': line.product_id.categ_id.name if line.product_id.categ_id else 'General',
                    'value': int(item_value)  # API expects integer
                })

        # If no order lines, add default item
        if not parcel_details_json:
            parcel_details_json.append({
                'name': 'General items',
                'category': 'General',
                'value': int(collection_amount) if collection_amount else 100
            })
            total_declared_value = collection_amount or 100

        parcel_data = {
            'customer_name': partner.name,
            'customer_phone': partner.phone or '',
            'delivery_area': delivery_area_name,  # String - required
            'delivery_area_id': delivery_area_id,  # Integer - required
            'customer_address': customer_address,
            'merchant_invoice_id': sale_order.name,  # Optional
            'cash_collection_amount': str(collection_amount),  # String - required
            'parcel_weight': str(total_weight),  # String - required
            'value': str(int(total_declared_value)),  # String - required (declared value)
            'parcel_details_json': parcel_details_json  # Object - optional
        }

        # Add optional fields if available
        if pickup_store_id:
            parcel_data['pickup_store_id'] = str(pickup_store_id)  # String - optional

        # Optional fields
        if partner.email:
            parcel_data['customer_email'] = partner.email

        if sale_order.note:
            parcel_data['instruction'] = sale_order.note

        return parcel_data

    @staticmethod
    def get_status_mapping():
        """Get mapping of RedX statuses to Odoo-friendly names"""
        return {
            'pickup_pending': 'Pickup Pending',
            'pickup_cancelled': 'Pickup Cancelled',
            'picked_up': 'Picked Up',
            'in_transit': 'In Transit',
            'delivered': 'Delivered',
            'partial_delivered': 'Partially Delivered',
            'returned': 'Returned',
            'cancelled': 'Cancelled',
            'hold': 'On Hold',
            'lost_damage': 'Lost/Damaged'
        }

    @staticmethod
    def get_area_types():
        """Get RedX area types"""
        return {
            'inside_dhaka': 'Inside Dhaka',
            'sub_area': 'Sub Area',
            'outside_dhaka': 'Outside Dhaka'
        }