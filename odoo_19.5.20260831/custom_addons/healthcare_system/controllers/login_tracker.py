# -*- coding: utf-8 -*-
# Enhanced Login Tracker - Integrated with cs_login_audit_log features
import json
import requests
from odoo import http
from odoo.orm.registry import Registry  # Odoo 19 compatible
from odoo.http import request
import logging

_logger = logging.getLogger(__name__)

try:
    from user_agents import parse
    USER_AGENTS_AVAILABLE = True
except ImportError:
    USER_AGENTS_AVAILABLE = False
    _logger.warning("user_agents library not available. Enhanced device detection disabled.")


class LoginTracker(http.Controller):
    
    def _get_client_ip(self):
        """Get client IP address considering proxies"""
        if 'HTTP_X_FORWARDED_FOR' in request.httprequest.environ:
            # Handle proxy headers
            ip = request.httprequest.environ['HTTP_X_FORWARDED_FOR'].split(',')[0].strip()
        elif 'HTTP_X_REAL_IP' in request.httprequest.environ:
            ip = request.httprequest.environ['HTTP_X_REAL_IP']
        else:
            ip = request.httprequest.environ.get('REMOTE_ADDR', 'Unknown')
        return ip
    
    def _get_location_info(self, ip_address):
        """Get location information from IP address"""
        try:
            if ip_address in ['127.0.0.1', 'localhost', 'Unknown', '::1']:
                return 'Local Machine'
            
            # Use free IP geolocation service
            response = requests.get(f'http://ip-api.com/json/{ip_address}', timeout=5)
            if response.status_code == 200:
                data = response.json()
                if data.get('status') == 'success':
                    city = data.get('city', 'Unknown City')
                    region = data.get('regionName', 'Unknown Region')
                    country = data.get('country', 'Unknown Country')
                    return f"{city}, {region}, {country}"
        except Exception as e:
            _logger.warning(f"Failed to get location for IP {ip_address}: {e}")
        
        return f"IP: {ip_address}"
    
    def _parse_user_agent(self, user_agent_str):
        """Parse user agent string to extract device info (Enhanced from cs_login_audit_log)"""
        if not USER_AGENTS_AVAILABLE or not user_agent_str:
            return {
                'device_type': 'Unknown',
                'browser': 'Unknown',
                'browser_version': 'Unknown',
                'os': 'Unknown',
                'os_version': 'Unknown'
            }
        
        try:
            user_agent = parse(user_agent_str)
            device_type = (
                'Mobile' if user_agent.is_mobile else
                'Tablet' if user_agent.is_tablet else
                'PC' if user_agent.is_pc else
                'Bot' if user_agent.is_bot else
                'Unknown'
            )
            
            return {
                'device_type': device_type,
                'browser': user_agent.browser.family or 'Unknown',
                'browser_version': user_agent.browser.version_string or 'Unknown',
                'os': user_agent.os.family or 'Unknown',
                'os_version': user_agent.os.version_string or 'Unknown'
            }
        except Exception as e:
            _logger.warning(f"Failed to parse user agent: {e}")
            return {
                'device_type': 'Unknown',
                'browser': 'Unknown',
                'browser_version': 'Unknown',
                'os': 'Unknown',
                'os_version': 'Unknown'
            }
    
    @http.route('/web/login', type='http', auth='none', methods=['POST'], csrf=False)
    def web_login_track(self, **kw):
        """Override login to track user login activities"""
        # Get the original login response first - Fixed for Odoo 18
        try:
            from odoo.addons.web.controllers.home import Home
        except ImportError:
            # Fallback for older versions
            try:
                from odoo.addons.web.controllers.main import Home
            except ImportError:
                _logger.error("Unable to import Home controller")
                return request.redirect('/web/login')
        
        home_controller = Home()
        
        # Call the original login method
        response = home_controller.web_login(**kw)
        
        # Track login if successful (user is logged in after the login attempt)
        if request.session.uid:
            try:
                # Get tracking information
                ip_address = self._get_client_ip()
                user_agent = request.httprequest.environ.get('HTTP_USER_AGENT', 'Unknown')
                location_info = self._get_location_info(ip_address)
                session_id = request.session.sid
                
                # Use a new cursor to avoid transaction conflicts
                with Registry(request.env.cr.dbname).cursor() as cr:
                    env = http.request.env(cr=cr, uid=request.session.uid, context=request.context)
                    
                    # Log the login activity
                    env['hospital.user.activity.log'].log_login(
                        user_id=request.session.uid,
                        ip_address=ip_address,
                        user_agent=user_agent,
                        location_info=location_info,
                        session_id=session_id
                    )
                    cr.commit()
                    
            except Exception as e:
                _logger.error(f"Failed to track login for user {request.session.uid}: {e}")
        
        return response


class SessionTracker(http.Controller):
    
    @http.route('/web/session/authenticate', type='jsonrpc', auth='none')
    def authenticate_track(self, **kw):
        """Track session authentication"""
        # Get the original authentication response
        from odoo.addons.web.controllers.main import Session
        session_controller = Session()
        
        # Call the original authenticate method
        response = session_controller.authenticate(**kw)
        
        # Track successful authentication
        if response.get('uid'):
            try:
                ip_address = LoginTracker()._get_client_ip()
                user_agent = request.httprequest.environ.get('HTTP_USER_AGENT', 'Unknown')
                location_info = LoginTracker()._get_location_info(ip_address)
                session_id = request.session.sid
                
                # Log the authentication activity
                request.env['hospital.user.activity.log'].log_login(
                    user_id=response['uid'],
                    ip_address=ip_address,
                    user_agent=user_agent,
                    location_info=location_info,
                    session_id=session_id
                )
                
            except Exception as e:
                _logger.error(f"Failed to track authentication for user {response.get('uid')}: {e}")
        
        return response