# -*- coding: utf-8 -*-
# Exactly copied from cs_login_audit_log/models/res_users.py
from odoo import api, models, fields
from odoo.http import request

try:
    from user_agents import parse
    USER_AGENTS_AVAILABLE = True
except ImportError:
    USER_AGENTS_AVAILABLE = False
    def parse(user_agent_str):
        # Enhanced fallback parser for when user_agents is not available
        class DummyBrowser:
            def __init__(self, family='Unknown'):
                self.family = family

        class DummyOS:
            def __init__(self, family='Unknown'):
                self.family = family

        class DummyAgent:
            def __init__(self, user_agent_str=''):
                # Simple browser detection
                ua = user_agent_str.lower()
                if 'chrome' in ua and 'edg' in ua:
                    self.browser = DummyBrowser('Microsoft Edge')
                elif 'chrome' in ua:
                    self.browser = DummyBrowser('Chrome')
                elif 'firefox' in ua:
                    self.browser = DummyBrowser('Firefox')
                elif 'safari' in ua and 'chrome' not in ua:
                    self.browser = DummyBrowser('Safari')
                else:
                    self.browser = DummyBrowser('Unknown')

                # Simple OS detection
                if 'windows' in ua:
                    self.os = DummyOS('Windows')
                elif 'linux' in ua:
                    self.os = DummyOS('Linux')
                elif 'mac' in ua:
                    self.os = DummyOS('macOS')
                elif 'android' in ua:
                    self.os = DummyOS('Android')
                elif 'ios' in ua or 'iphone' in ua or 'ipad' in ua:
                    self.os = DummyOS('iOS')
                else:
                    self.os = DummyOS('Unknown')

                # Device type detection
                if 'mobile' in ua or 'android' in ua or 'iphone' in ua:
                    self.is_mobile = True
                    self.is_tablet = False
                    self.is_pc = False
                elif 'ipad' in ua or 'tablet' in ua:
                    self.is_mobile = False
                    self.is_tablet = True
                    self.is_pc = False
                else:
                    self.is_mobile = False
                    self.is_tablet = False
                    self.is_pc = True

                self.is_bot = 'bot' in ua or 'crawler' in ua or 'spider' in ua

        return DummyAgent(user_agent_str or '')

class ResUsers(models.Model):
    _inherit = 'res.users'

    def _check_credentials(self, credential, env):
        """Override for Odoo 19 - credential is now a dict with 'type' and 'password' keys"""
        result = super(ResUsers, self)._check_credentials(credential, env)

        # Log login audit after successful authentication
        try:
            ip_address = request.httprequest.environ.get('REMOTE_ADDR') if request else None
            user_agent_str = request.httprequest.headers.get('User-Agent') if request else None
            session_id = getattr(request.session, 'sid', None) if request else None

            user_agent = parse(user_agent_str or "")
            device_type = (
                'Mobile' if user_agent.is_mobile else
                'Tablet' if user_agent.is_tablet else
                'PC' if user_agent.is_pc else
                'Bot' if user_agent.is_bot else
                'Unknown'
            )

            # Use self directly - self is the user being authenticated (set via with_user in _login)
            vals = {
                'name': self.name,
                'user_id': self.id,
                'login_email': self.login,
                'ip_address': ip_address,
                'user_agent': user_agent_str,
                'session_id': session_id,
                'company_id': self.company_id.id if self.company_id else None,
                'company_name': self.company_id.name if self.company_id else None,
                'db_name': request.db if request else None,
                'lang': self.lang,
                'tz': self.tz,
                'is_admin': self.has_group('base.group_system'),
                'device_type': device_type,
                'browser': user_agent.browser.family,
                'os': user_agent.os.family,
            }

            self.env['cs.login.audit'].sudo().create(vals)
        except Exception as e:
            # Log error but don't break authentication
            import logging
            _logger = logging.getLogger(__name__)
            _logger.warning(f"Failed to create login audit record: {e}")

        return result