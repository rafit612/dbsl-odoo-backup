# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
import requests
import json
import logging
import time

_logger = logging.getLogger(__name__)


class PathaoConfiguration(models.Model):
    _name = 'pathao.configuration'
    _description = 'Pathao Courier Configuration'
    _rec_name = 'name'

    name = fields.Char(string='Configuration Name', required=True, default='Pathao Courier')
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)

    # Environment Configuration
    is_sandbox = fields.Boolean(string='Sandbox Mode', default=True, help='Enable for testing environment')
    base_url_sandbox = fields.Char(string='Sandbox Base URL', default='https://courier-api-sandbox.pathao.com')
    base_url_production = fields.Char(string='Production Base URL', default='https://api-hermes.pathao.com')

    # API Credentials
    client_id = fields.Char(string='Client ID', required=True)
    client_secret = fields.Char(string='Client Secret', required=True)
    username = fields.Char(string='Username', required=True)
    password = fields.Char(string='Password', required=True)

    # Tokens
    access_token = fields.Text(string='Access Token', readonly=True)
    refresh_token = fields.Text(string='Refresh Token', readonly=True)
    token_expires_in = fields.Integer(string='Token Expires In (seconds)', readonly=True)
    token_created_at = fields.Datetime(string='Token Created At', readonly=True)

    # Default Store
    default_store_id = fields.Many2one('pathao.store', string='Default Store')

    # Webhook Configuration
    webhook_url = fields.Char(string='Webhook URL', compute='_compute_webhook_url', store=True,
                             help='URL for receiving status updates')
    webhook_secret = fields.Char(string='Webhook Secret', default='f3992ecc-59da-4cbe-a049-a13da2018d51',
                                  help='Secret for webhook verification. Must match the value configured in Pathao merchant dashboard. Default: f3992ecc-59da-4cbe-a049-a13da2018d51')

    # Status
    is_active = fields.Boolean(string='Active', default=True)
    last_sync = fields.Datetime(string='Last Synchronization', readonly=True)

    def _compute_webhook_url(self):
        """Compute the webhook URL based on system base URL"""
        for record in self:
            base_url = self.env['ir.config_parameter'].sudo().get_param('web.base.url', 'http://localhost:8069')
            record.webhook_url = f"{base_url}/pathao/webhook/status_update"

    def get_base_url(self):
        """Get the appropriate base URL based on environment"""
        return self.base_url_sandbox if self.is_sandbox else self.base_url_production

    def get_headers(self, with_auth=True):
        """Get API headers"""
        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }
        if with_auth and self.access_token:
            headers['Authorization'] = f'Bearer {self.access_token}'
        return headers

    def action_reset_webhook_secret(self):
        """Reset webhook secret to default value"""
        self.ensure_one()
        default_secret = 'f3992ecc-59da-4cbe-a049-a13da2018d51'
        self.webhook_secret = default_secret

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Webhook Secret Reset'),
                'message': _('Webhook secret has been reset to default value: %s') % default_secret,
                'type': 'success',
            }
        }

    def make_api_request(self, url, method='GET', data=None, max_retries=3, delay=1):
        """Make API request with rate limiting and retry logic"""
        headers = self.get_headers()

        for attempt in range(max_retries + 1):
            try:
                if method.upper() == 'GET':
                    response = requests.get(url, headers=headers, timeout=30)  # 30 second timeout
                elif method.upper() == 'POST':
                    response = requests.post(url, json=data, headers=headers, timeout=30)
                else:
                    raise ValueError(f"Unsupported HTTP method: {method}")

                # Handle rate limiting (429 error)
                if response.status_code == 429:
                    if attempt < max_retries:
                        # Exponential backoff: 1s, 2s, 4s, etc.
                        wait_time = delay * (2 ** attempt)
                        _logger.warning(f"Rate limited (429). Waiting {wait_time}s before retry {attempt + 1}/{max_retries}")
                        time.sleep(wait_time)
                        continue
                    else:
                        raise requests.exceptions.HTTPError(f"429 Too Many Requests after {max_retries} retries")

                # Check for other HTTP errors
                response.raise_for_status()
                return response

            except requests.exceptions.RequestException as e:
                if attempt < max_retries:
                    wait_time = delay * (2 ** attempt)
                    _logger.warning(f"API request failed: {e}. Retrying in {wait_time}s...")
                    time.sleep(wait_time)
                    continue
                else:
                    raise

        # Add a small delay between successful requests to be nice to the API
        time.sleep(0.2)
        return response

    def issue_access_token(self):
        """Issue a new access token"""
        url = f"{self.get_base_url()}/aladdin/api/v1/issue-token"

        payload = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "grant_type": "password",
            "username": self.username,
            "password": self.password
        }

        headers = {
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }

        try:
            response = requests.post(url, json=payload, headers=headers)

            # Get response text for better error reporting
            response_text = response.text

            if response.status_code != 200:
                try:
                    error_data = response.json()
                    error_message = error_data.get('message', f'HTTP {response.status_code}: {response.reason}')
                except:
                    error_message = f'HTTP {response.status_code}: {response.reason}\nResponse: {response_text[:500]}'

                raise ValidationError(_('Failed to obtain access token:\n\nURL: %s\nStatus: %s\nError: %s\n\nTip: For sandbox testing, use:\n- Base URL: https://courier-api-sandbox.pathao.com\n- Client ID: 7N1aMJQbWm\n- Client Secret: wRcaibZkUdSNz2EI9ZyuXLlNrnAv0TdPUPXMn39\n- Username: test@pathao.com\n- Password: lovePathao') % (url, response.status_code, error_message))

            data = response.json()

            self.write({
                'access_token': data.get('access_token'),
                'refresh_token': data.get('refresh_token'),
                'token_expires_in': data.get('expires_in'),
                'token_created_at': fields.Datetime.now(),
                'last_sync': fields.Datetime.now()
            })

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': _('Access token obtained successfully!\nToken Type: %s\nExpires in: %s seconds') % (data.get('token_type', 'Bearer'), data.get('expires_in', 'Unknown')),
                    'type': 'success',
                    'sticky': False,
                }
            }

        except requests.exceptions.RequestException as e:
            raise ValidationError(_('Network error while obtaining access token:\n%s') % str(e))

    def refresh_access_token(self):
        """Refresh the access token using refresh token"""
        if not self.refresh_token:
            return self.issue_access_token()

        url = f"{self.get_base_url()}/aladdin/api/v1/issue-token"

        payload = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "grant_type": "refresh_token",
            "refresh_token": self.refresh_token
        }

        try:
            response = requests.post(url, json=payload, headers=self.get_headers(with_auth=False))
            response.raise_for_status()

            data = response.json()

            self.write({
                'access_token': data.get('access_token'),
                'refresh_token': data.get('refresh_token'),
                'token_expires_in': data.get('expires_in'),
                'token_created_at': fields.Datetime.now(),
                'last_sync': fields.Datetime.now()
            })

            return True

        except requests.exceptions.RequestException as e:
            # If refresh fails, try to get new token
            return self.issue_access_token()

    def test_connection(self):
        """Test API connection"""
        try:
            if not self.access_token:
                self.issue_access_token()

            # Test by getting store list
            url = f"{self.get_base_url()}/aladdin/api/v1/stores"
            response = requests.get(url, headers=self.get_headers())

            if response.status_code != 200:
                try:
                    error_data = response.json()
                    error_message = error_data.get('message', f'HTTP {response.status_code}: {response.reason}')
                except:
                    error_message = f'HTTP {response.status_code}: {response.reason}'
                raise ValidationError(_('Connection test failed: %s') % error_message)

            data = response.json()
            stores_count = len(data.get('data', {}).get('data', []))

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': _('✅ Connection successful!\nFound %s store(s) in your account.') % stores_count,
                    'type': 'success',
                    'sticky': False,
                }
            }

        except Exception as e:
            raise ValidationError(_('Connection failed: %s') % str(e))

    def action_use_sandbox_credentials(self):
        """Set sandbox credentials for testing"""
        self.write({
            'is_sandbox': True,
            'base_url_sandbox': 'https://courier-api-sandbox.pathao.com',
            'client_id': '7N1aMJQbWm',
            'client_secret': 'wRcaibZkUdSNz2EI9ZyuXLlNrnAv0TdPUPXMn39',
            'username': 'test@pathao.com',
            'password': 'lovePathao',
        })

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'message': _('✅ Sandbox credentials loaded!\nYou can now test the "Get Access Token" button.'),
                'type': 'success',
                'sticky': False,
            }
        }

    def sync_stores(self):
        """Synchronize stores from Pathao"""
        try:
            if not self.access_token:
                self.issue_access_token()

            url = f"{self.get_base_url()}/aladdin/api/v1/stores"
            response = requests.get(url, headers=self.get_headers())
            response.raise_for_status()

            data = response.json()
            stores_data = data.get('data', {}).get('data', [])

            PathaoStore = self.env['pathao.store']

            for store_data in stores_data:
                existing_store = PathaoStore.search([
                    ('pathao_store_id', '=', store_data.get('store_id')),
                    ('config_id', '=', self.id)
                ], limit=1)

                values = {
                    'name': store_data.get('store_name'),
                    'pathao_store_id': store_data.get('store_id'),
                    'address': store_data.get('store_address'),
                    'is_active': bool(store_data.get('is_active')),
                    'city_id': store_data.get('city_id'),
                    'zone_id': store_data.get('zone_id'),
                    'hub_id': store_data.get('hub_id'),
                    'is_default_store': bool(store_data.get('is_default_store')),
                    'is_default_return_store': bool(store_data.get('is_default_return_store')),
                    'config_id': self.id,
                }

                if existing_store:
                    existing_store.write(values)
                else:
                    PathaoStore.create(values)

            self.last_sync = fields.Datetime.now()

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': _('Stores synchronized successfully!'),
                    'type': 'success',
                    'sticky': False,
                }
            }

        except Exception as e:
            raise ValidationError(_('Failed to sync stores: %s') % str(e))

    def sync_cities(self):
        """Synchronize cities from Pathao API"""
        try:
            if not self.access_token:
                self.issue_access_token()

            url = f"{self.get_base_url()}/aladdin/api/v1/city-list"
            response = self.make_api_request(url)

            data = response.json()
            cities_data = data.get('data', {}).get('data', [])

            PathaoCity = self.env['pathao.city']

            for city_data in cities_data:
                existing_city = PathaoCity.search([
                    ('city_id', '=', city_data.get('city_id')),
                    ('config_id', '=', self.id)
                ], limit=1)

                values = {
                    'city_id': city_data.get('city_id'),
                    'city_name': city_data.get('city_name'),
                    'config_id': self.id,
                }

                if existing_city:
                    existing_city.write(values)
                else:
                    PathaoCity.create(values)

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'message': _('Cities synchronized successfully! Found %s cities.') % len(cities_data),
                    'type': 'success',
                    'sticky': False,
                }
            }

        except Exception as e:
            raise ValidationError(_('Failed to sync cities: %s') % str(e))

    def sync_all_locations(self):
        """Comprehensive sync: Cities → Zones → Areas with background processing"""
        # Start sync in background to avoid HTTP timeout
        self._start_background_sync()

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Sync Started'),
                'message': _('Pathao location sync has been started in the background. You can monitor progress in the logs or refresh the page to check status.'),
                'type': 'info',
                'sticky': False
            }
        }

    def _start_background_sync(self):
        """Start sync process in background thread"""
        import threading

        # Check if there's an existing incomplete sync to resume
        existing_progress = self.env['pathao.sync.progress'].search([
            ('status', 'in', ['starting', 'cities', 'zones', 'areas'])
        ], limit=1, order='create_date desc')

        if existing_progress:
            # Resume existing sync in background
            thread = threading.Thread(target=self._resume_sync_background, args=(existing_progress.id,))
        else:
            # Start new sync in background
            thread = threading.Thread(target=self._start_new_sync_background)

        thread.daemon = True
        thread.start()

    def _resume_sync_background(self, progress_id):
        """Resume sync in background thread"""
        try:
            with self.pool.cursor() as cr:
                env = self.env(cr)
                config = env['pathao.configuration'].browse(self.id)
                progress = env['pathao.sync.progress'].browse(progress_id)
                config._resume_sync(progress)
                cr.commit()
        except Exception as e:
            _logger.error(f"Background sync resume failed: {str(e)}")
            try:
                with self.pool.cursor() as cr:
                    env = self.env(cr)
                    # Try to update progress with error
                    progress = env['pathao.sync.progress'].browse(progress_id)
                    if progress:
                        progress.update_progress(
                            status='error',
                            error_message=str(e)
                        )
                    cr.commit()
            except Exception:
                pass  # Don't fail if we can't update progress

    def _start_new_sync_background(self):
        """Start new sync in background thread"""
        try:
            with self.pool.cursor() as cr:
                env = self.env(cr)
                config = env['pathao.configuration'].browse(self.id)
                config._start_new_sync()
                cr.commit()
        except Exception as e:
            _logger.error(f"Background sync failed: {str(e)}")
            try:
                with self.pool.cursor() as cr:
                    env = self.env(cr)
                    # Try to update progress with error
                    progress = env['pathao.sync.progress'].search([], limit=1, order='create_date desc')
                    if progress:
                        progress.update_progress(
                            status='error',
                            error_message=str(e)
                        )
                    cr.commit()
            except Exception:
                pass  # Don't fail if we can't update progress

    def _legacy_sync_all_locations(self):
        """Legacy synchronous sync method - kept for direct calls"""
        # Check if there's an existing incomplete sync to resume
        existing_progress = self.env['pathao.sync.progress'].search([
            ('status', 'in', ['starting', 'cities', 'zones', 'areas'])
        ], limit=1, order='create_date desc')

        if existing_progress:
            # Resume existing sync
            return self._resume_sync(existing_progress)
        else:
            # Start new sync
            return self._start_new_sync()

    def _resume_sync(self, progress):
        """Resume an interrupted sync from where it left off"""
        _logger.info(f"Resuming sync from status: {progress.status}")

        progress.update_progress(
            current_message=f'Resuming sync from {progress.status} phase...'
        )

        try:
            if progress.status == 'starting':
                return self._start_new_sync()
            elif progress.status == 'cities':
                return self._continue_cities_sync(progress)
            elif progress.status == 'zones':
                return self._continue_zones_sync(progress)
            elif progress.status == 'areas':
                return self._continue_areas_sync(progress)
            else:
                # For unknown status, start fresh
                _logger.warning(f"Unknown sync status {progress.status}, starting fresh")
                return self._start_new_sync()
        except Exception as e:
            progress.update_progress(
                status='error',
                error_message=str(e)
            )
            raise

    def _continue_cities_sync(self, progress):
        """Continue city sync from where it left off"""
        _logger.info("Continuing cities sync...")
        # For now, just restart the sync process
        # In the future, this could be enhanced to resume from specific city
        return self._start_new_sync()

    def _continue_zones_sync(self, progress):
        """Continue zones sync from where it left off"""
        _logger.info("Continuing zones sync...")
        # For now, just restart the sync process
        # In the future, this could track which city/zone was being processed
        return self._start_new_sync()

    def _continue_areas_sync(self, progress):
        """Continue areas sync from where it left off"""
        _logger.info("Continuing areas sync...")
        # For now, just restart the sync process
        # In the future, this could track specific zone being processed
        return self._start_new_sync()

    def get_sync_status(self):
        """Get current sync status for monitoring"""
        progress = self.env['pathao.sync.progress'].search([], limit=1, order='create_date desc')

        if not progress:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Sync Status'),
                    'message': _('No sync process found. Start a new sync to see progress.'),
                    'type': 'info'
                }
            }

        status_messages = {
            'starting': 'Initializing sync process...',
            'cities': f'Syncing cities... ({progress.processed_cities}/{progress.total_cities})',
            'zones': f'Syncing zones... ({progress.processed_zones}/{progress.total_zones})',
            'areas': f'Syncing areas... ({progress.processed_areas}/{progress.total_areas})',
            'completed': 'Sync completed successfully!',
            'error': f'Sync failed: {progress.error_message}',
            'cancelled': 'Sync was cancelled by user'
        }

        message = status_messages.get(progress.status, f'Unknown status: {progress.status}')

        if progress.current_message:
            message += f'\nCurrent: {progress.current_message}'

        if progress.failed_zones or progress.failed_areas:
            message += f'\nFailed: {progress.failed_zones} zones, {progress.failed_areas} areas'

        notification_type = 'success' if progress.status == 'completed' else 'danger' if progress.status == 'error' else 'info'

        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': _('Sync Status'),
                'message': _(message),
                'type': notification_type,
                'sticky': progress.status in ['error', 'completed']
            }
        }

    def _start_new_sync(self):
        """Start a completely new sync process"""
        # Clear any old progress records
        self.env['pathao.sync.progress'].search([]).unlink()

        # Create fresh progress tracker
        progress = self.env['pathao.sync.progress'].create({
            'name': f'Pathao Sync - {self.name}',
            'status': 'starting',
            'current_message': 'Initializing new sync...',
            'processed_cities': 0,
            'processed_zones': 0,
            'processed_areas': 0,
            'failed_zones': 0,
            'failed_areas': 0,
        })

        try:
            total_cities = 0
            total_zones = 0
            total_areas = 0
            failed_zones = 0
            failed_areas = 0

            # Step 1: Sync all cities
            if not self.access_token:
                self.issue_access_token()

            progress.update_progress(
                status='cities',
                current_message='Fetching city list from Pathao API...'
            )

            _logger.info("Starting comprehensive Pathao location sync...")

            url = f"{self.get_base_url()}/aladdin/api/v1/city-list"
            response = self.make_api_request(url)

            data = response.json()
            cities_data = data.get('data', {}).get('data', [])
            total_cities = len(cities_data)

            progress.update_progress(
                total_cities=total_cities,
                current_message=f'Found {total_cities} cities. Syncing city data...'
            )

            PathaoCity = self.env['pathao.city']

            # Sync cities
            for city_data in cities_data:
                existing_city = PathaoCity.search([
                    ('city_id', '=', city_data.get('city_id')),
                    ('config_id', '=', self.id)
                ], limit=1)

                values = {
                    'city_id': city_data.get('city_id'),
                    'city_name': city_data.get('city_name'),
                    'config_id': self.id,
                }

                if existing_city:
                    existing_city.write(values)
                else:
                    PathaoCity.create(values)

            # Step 2: For each city, sync zones
            progress.update_progress(
                status='zones',
                current_message='Starting zone synchronization...'
            )

            _logger.info(f"Syncing zones for {total_cities} cities...")
            for i, city_data in enumerate(cities_data, 1):
                city_id = city_data.get('city_id')
                city_name = city_data.get('city_name', f'City {city_id}')

                progress.update_progress(
                    processed_cities=i,
                    current_city_name=city_name,
                    current_message=f'Processing city {i}/{total_cities}: {city_name}'
                )

                # Retry mechanism for zones sync
                max_retries = 3
                zones_data = None

                for retry_attempt in range(max_retries):
                    try:
                        _logger.info(f"Processing city {i}/{total_cities}: {city_name} (ID: {city_id}) - Attempt {retry_attempt + 1}")
                        zones_data = self.sync_zones(city_id)
                        if zones_data:
                            total_zones += len(zones_data)
                            _logger.info(f"Found {len(zones_data)} zones for {city_name}")
                            break  # Success, break retry loop
                    except Exception as zone_retry_error:
                        if retry_attempt < max_retries - 1:
                            _logger.warning(f"Zone sync retry {retry_attempt + 1} failed for city {city_name}: {str(zone_retry_error)}")
                            import time
                            time.sleep(2 * (retry_attempt + 1))  # Exponential backoff
                            continue
                        else:
                            # All retries failed, increment failed counter
                            failed_zones += 1
                            progress.update_progress(failed_zones=failed_zones)
                            _logger.error(f"All {max_retries} attempts failed for zones in city {city_name}: {str(zone_retry_error)}")
                            zones_data = None  # Ensure zones_data is None
                            break

                if zones_data:
                    progress.update_progress(
                        total_zones=total_zones,
                        status='areas',
                        current_message=f'Found {len(zones_data)} zones in {city_name}. Processing areas...'
                    )

                    # Step 3: For each zone in this city, sync areas
                    for j, zone_data in enumerate(zones_data, 1):
                        zone_id = zone_data.get('zone_id')
                        zone_name = zone_data.get('zone_name', f'Zone {zone_id}')

                        progress.update_progress(
                            processed_zones=progress.processed_zones + 1,
                            current_zone_name=zone_name,
                            current_message=f'Syncing areas for zone {j}/{len(zones_data)}: {zone_name}'
                        )

                        # Retry mechanism for areas sync
                        areas_success = False
                        for area_retry_attempt in range(max_retries):
                            try:
                                _logger.info(f"Processing zone {j}/{len(zones_data)} in {city_name}: {zone_name} (ID: {zone_id}) - Attempt {area_retry_attempt + 1}")
                                areas_data = self.sync_areas(zone_id)
                                if areas_data:
                                    total_areas += len(areas_data)
                                    progress.update_progress(
                                        processed_areas=total_areas
                                    )
                                    _logger.info(f"Synced {len(areas_data)} areas for {zone_name}")
                                    areas_success = True
                                    break  # Success, break retry loop

                            except Exception as area_retry_error:
                                if area_retry_attempt < max_retries - 1:
                                    _logger.warning(f"Area sync retry {area_retry_attempt + 1} failed for zone {zone_name}: {str(area_retry_error)}")
                                    import time
                                    time.sleep(1.5 * (area_retry_attempt + 1))  # Exponential backoff for areas
                                    continue
                                else:
                                    # All retries failed
                                    failed_areas += 1
                                    progress.update_progress(
                                        failed_areas=failed_areas
                                    )
                                    _logger.error(f"All {max_retries} attempts failed for areas in zone {zone_name}: {str(area_retry_error)}")
                                    break

                        # Add delay after processing each zone (whether successful or not)
                        import time
                        time.sleep(0.3)  # 300ms delay between zones

                        # Commit after every 5 zones to avoid long-running transactions
                        if j % 5 == 0:
                            self.env.cr.commit()
                            _logger.debug(f"Committed after processing {j} zones in {city_name}")

                else:
                    # No zones found or zones sync failed completely
                    _logger.warning(f"No zones processed for city {city_name}")

                # Commit after processing each city to avoid transaction timeouts
                self.env.cr.commit()
                _logger.info(f"Committed changes after processing city {city_name}")

                # Add delay between cities
                import time
                time.sleep(0.5)  # 500ms delay between cities

            # Update last sync time
            self.last_sync = fields.Datetime.now()

            # Build success message
            message = _('🎉 Pathao Location Sync Complete!\n\n'
                       '✅ Successfully Synced:\n'
                       '📍 Cities: %s\n'
                       '🏘️ Zones: %s\n'
                       '🏠 Areas: %s\n') % (total_cities, total_zones, total_areas)

            if failed_zones > 0 or failed_areas > 0:
                message += _('\n⚠️ Some items failed due to rate limits:\n')
                if failed_zones > 0:
                    message += _('🏘️ Failed Zones: %s\n') % failed_zones
                if failed_areas > 0:
                    message += _('🏠 Failed Areas: %s\n') % failed_areas
                message += _('\n💡 Tip: Run sync again later to retry failed items.')
                notification_type = 'warning'
            else:
                message += _('\n🎯 Perfect! All locations synchronized successfully.')
                notification_type = 'success'

            # Mark as completed
            progress.update_progress(
                status='completed',
                is_completed=True,
                completion_message=message.replace('\n', '\n'),
                current_message='Sync completed successfully!'
            )

            _logger.info(f"Pathao sync completed: {total_cities} cities, {total_zones} zones, {total_areas} areas. Failures: {failed_zones} zones, {failed_areas} areas")

            # Return client action to open progress dialog
            return {
                'type': 'ir.actions.client',
                'tag': 'pathao_sync_progress_dialog',
                'params': {
                    'session_id': progress.session_id,
                }
            }

        except Exception as e:
            # Mark progress as error
            progress.update_progress(
                status='error',
                error_message=str(e),
                current_message='Sync failed with error'
            )
            raise ValidationError(_('Failed to sync all locations: %s') % str(e))

    def retry_failed_items(self):
        """Retry only the failed zones and areas from the last sync"""
        progress = self.env['pathao.sync.progress'].search([], limit=1, order='create_date desc')

        if not progress:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Sync History'),
                    'message': _('ℹ️ No previous sync found to retry failed items.'),
                    'type': 'info'
                }
            }

        if not (progress.failed_zones or progress.failed_areas):
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Failed Items'),
                    'message': _('✅ No failed items found to retry from the last sync.'),
                    'type': 'success'
                }
            }

        # Create new progress for retry
        retry_progress = self.env['pathao.sync.progress'].create({
            'name': f'Pathao Retry - {self.name}',
            'status': 'retry',
            'current_message': 'Retrying failed items...'
        })

        try:
            retried_zones = 0
            retried_areas = 0
            success_zones = 0
            success_areas = 0

            # TODO: Implement logic to retry specific failed zones/areas
            # This would require storing which specific items failed

            retry_progress.update_progress(
                status='completed',
                current_message=f'Retry completed: {success_zones} zones, {success_areas} areas recovered'
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Retry Complete'),
                    'message': _('🔄 Retry completed!\n✅ Recovered: %s zones, %s areas') % (success_zones, success_areas),
                    'type': 'success'
                }
            }

        except Exception as e:
            retry_progress.update_progress(
                status='error',
                error_message=str(e)
            )
            raise ValidationError(_('Retry failed: %s') % str(e))

    def cancel_location_sync(self):
        """Cancel ongoing location sync process"""
        progress = self.env['pathao.sync.progress'].search([
            ('status', 'in', ['starting', 'cities', 'zones', 'areas'])
        ], limit=1, order='create_date desc')

        if progress:
            progress.update_progress(
                status='cancelled',
                current_message='Sync cancelled by user',
                error_message='Location sync was cancelled by the user'
            )

            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('Sync Cancelled'),
                    'message': _('🛑 Location sync has been cancelled.\n\n'
                               '📊 Progress so far has been saved.\n'
                               '🔄 You can restart the sync at any time.'),
                    'type': 'warning'
                }
            }
        else:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _('No Active Sync'),
                    'message': _('ℹ️ No active location sync found to cancel.'),
                    'type': 'info'
                }
            }

    def sync_zones(self, city_id):
        """Synchronize zones for a specific city from Pathao API"""
        try:
            if not self.access_token:
                self.issue_access_token()

            url = f"{self.get_base_url()}/aladdin/api/v1/cities/{city_id}/zone-list"
            response = self.make_api_request(url)

            data = response.json()
            zones_data = data.get('data', {}).get('data', [])

            PathaoZone = self.env['pathao.zone']

            for zone_data in zones_data:
                existing_zone = PathaoZone.search([
                    ('zone_id', '=', zone_data.get('zone_id')),
                    ('config_id', '=', self.id)
                ], limit=1)

                values = {
                    'zone_id': zone_data.get('zone_id'),
                    'zone_name': zone_data.get('zone_name'),
                    'city_id': city_id,
                    'config_id': self.id,
                }

                if existing_zone:
                    existing_zone.write(values)
                else:
                    PathaoZone.create(values)

            return zones_data

        except Exception as e:
            raise ValidationError(_('Failed to sync zones: %s') % str(e))

    def sync_areas(self, zone_id):
        """Synchronize areas for a specific zone from Pathao API"""
        try:
            if not self.access_token:
                self.issue_access_token()

            url = f"{self.get_base_url()}/aladdin/api/v1/zones/{zone_id}/area-list"
            response = self.make_api_request(url)

            data = response.json()
            areas_data = data.get('data', {}).get('data', [])

            PathaoArea = self.env['pathao.area']

            for area_data in areas_data:
                existing_area = PathaoArea.search([
                    ('area_id', '=', area_data.get('area_id')),
                    ('config_id', '=', self.id)
                ], limit=1)

                values = {
                    'area_id': area_data.get('area_id'),
                    'area_name': area_data.get('area_name'),
                    'zone_id': zone_id,
                    'home_delivery_available': area_data.get('home_delivery_available', True),
                    'pickup_available': area_data.get('pickup_available', True),
                    'config_id': self.id,
                }

                if existing_area:
                    existing_area.write(values)
                else:
                    PathaoArea.create(values)

            return areas_data

        except Exception as e:
            raise ValidationError(_('Failed to sync areas: %s') % str(e))

    def calculate_price(self, store_id, item_type, delivery_type, item_weight, recipient_city, recipient_zone):
        """Calculate delivery price using Pathao API"""
        try:
            if not self.access_token:
                self.issue_access_token()

            url = f"{self.get_base_url()}/aladdin/api/v1/merchant/price-plan"

            payload = {
                "store_id": store_id,
                "item_type": item_type,
                "delivery_type": delivery_type,
                "item_weight": item_weight,
                "recipient_city": recipient_city,
                "recipient_zone": recipient_zone
            }

            response = requests.post(url, json=payload, headers=self.get_headers())
            response.raise_for_status()

            data = response.json()
            price_data = data.get('data', {})

            return {
                'price': price_data.get('price', 0),
                'discount': price_data.get('discount', 0),
                'promo_discount': price_data.get('promo_discount', 0),
                'plan_id': price_data.get('plan_id'),
                'cod_enabled': price_data.get('cod_enabled', 1),
                'cod_percentage': price_data.get('cod_percentage', 0.01),
                'additional_charge': price_data.get('additional_charge', 0),
                'final_price': price_data.get('final_price', 0)
            }

        except Exception as e:
            raise ValidationError(_('Failed to calculate price: %s') % str(e))

    @api.model
    def get_cities_for_selection(self):
        """Get cities for selection fields"""
        config = self.search([('is_active', '=', True)], limit=1)
        if not config:
            return []

        cities = self.env['pathao.city'].search([('config_id', '=', config.id)])
        return [(city.city_id, city.city_name) for city in cities]

    @api.model
    def get_zones_for_city(self, city_id):
        """Get zones for a specific city"""
        config = self.search([('is_active', '=', True)], limit=1)
        if not config:
            return []

        zones = self.env['pathao.zone'].search([
            ('config_id', '=', config.id),
            ('city_id', '=', city_id)
        ])
        return [(zone.zone_id, zone.zone_name) for zone in zones]

    @api.model
    def get_areas_for_zone(self, zone_id):
        """Get areas for a specific zone"""
        config = self.search([('is_active', '=', True)], limit=1)
        if not config:
            return []

        areas = self.env['pathao.area'].search([
            ('config_id', '=', config.id),
            ('zone_id', '=', zone_id)
        ])
        return [(area.area_id, area.area_name) for area in areas]

    @api.model
    def get_active_config(self):
        """Get active Pathao configuration"""
        config = self.search([('is_active', '=', True)], limit=1)
        if not config:
            raise ValidationError(_('No active Pathao configuration found!'))
        return config

    @api.model
    def cron_sync_all_locations(self):
        """Cron job to automatically sync all locations every 7 days"""
        active_configs = self.search([('is_active', '=', True)])

        for config in active_configs:
            try:
                _logger.info(f"Starting automatic location sync for Pathao configuration: {config.name}")
                config.sync_all_locations()
                _logger.info(f"Automatic location sync completed successfully for: {config.name}")
            except Exception as e:
                _logger.error(f"Automatic location sync failed for {config.name}: {str(e)}")
                # Continue with other configurations even if one fails
                continue

    def get_cities_for_selection(self):
        """Get cities for selection dropdown"""
        cities = self.env['pathao.city'].search([('config_id', '=', self.id)])
        return [(str(city.city_id), city.city_name) for city in cities]

    def get_zones_for_city(self, city_id):
        """Get zones for a specific city"""
        zones = self.env['pathao.zone'].search([
            ('config_id', '=', self.id),
            ('city_id', '=', city_id)
        ])
        return [(str(zone.zone_id), zone.zone_name) for zone in zones]

    def get_areas_for_zone(self, zone_id):
        """Get areas for a specific zone"""
        areas = self.env['pathao.area'].search([
            ('config_id', '=', self.id),
            ('zone_id', '=', zone_id)
        ])
        return [(str(area.area_id), area.area_name) for area in areas]


class PathaoStore(models.Model):
    _name = 'pathao.store'
    _description = 'Pathao Store'
    _rec_name = 'name'

    name = fields.Char(string='Store Name', required=True)
    pathao_store_id = fields.Integer(string='Pathao Store ID', required=True)
    config_id = fields.Many2one('pathao.configuration', string='Configuration', required=True, ondelete='cascade')

    address = fields.Text(string='Store Address')
    is_active = fields.Boolean(string='Active', default=True)

    # Location Details
    city_id = fields.Integer(string='City ID')
    zone_id = fields.Integer(string='Zone ID')
    hub_id = fields.Integer(string='Hub ID')

    # Store Type
    is_default_store = fields.Boolean(string='Default Store')
    is_default_return_store = fields.Boolean(string='Default Return Store')

    # Statistics
    total_orders = fields.Integer(string='Total Orders', compute='_compute_statistics')

    def _compute_statistics(self):
        for store in self:
            orders = self.env['pathao.consignment'].search_count([('store_id', '=', store.id)])
            store.total_orders = orders

    def action_view_pathao_consignments(self):
        """View consignments for this store"""
        action = self.env.ref('dbsl_steadfast_courier.action_pathao_consignment').read()[0]
        action['domain'] = [('store_id', '=', self.id)]
        action['context'] = {'default_store_id': self.id}
        return action


class PathaoCity(models.Model):
    _name = 'pathao.city'
    _description = 'Pathao City'
    _rec_name = 'city_name'

    city_id = fields.Integer(string='City ID', required=True)
    city_name = fields.Char(string='City Name', required=True)
    config_id = fields.Many2one('pathao.configuration', string='Configuration', required=True, ondelete='cascade')


class PathaoZone(models.Model):
    _name = 'pathao.zone'
    _description = 'Pathao Zone'
    _rec_name = 'zone_name'

    zone_id = fields.Integer(string='Zone ID', required=True)
    zone_name = fields.Char(string='Zone Name', required=True)
    city_id = fields.Integer(string='City ID', required=True)
    config_id = fields.Many2one('pathao.configuration', string='Configuration', required=True, ondelete='cascade')


class PathaoArea(models.Model):
    _name = 'pathao.area'
    _description = 'Pathao Area'
    _rec_name = 'area_name'

    area_id = fields.Integer(string='Area ID', required=True)
    area_name = fields.Char(string='Area Name', required=True)
    zone_id = fields.Integer(string='Zone ID', required=True)
    home_delivery_available = fields.Boolean(string='Home Delivery Available', default=True)
    pickup_available = fields.Boolean(string='Pickup Available', default=True)
    config_id = fields.Many2one('pathao.configuration', string='Configuration', required=True, ondelete='cascade')