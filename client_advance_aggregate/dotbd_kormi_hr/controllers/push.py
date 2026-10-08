# -*- coding: utf-8 -*-
"""Push notification set-up for the app.

Two routes, both for a signed-in user:

* `/push/config` hands the phone this company's Firebase client values so the
  app can start Firebase with them. The app ships with none of its own — each
  company uses its own Firebase project, so its notifications and the
  credentials behind them never leave that company.
* `/push/register` stores the registration token Firebase gives the app, so
  this server can send to that device.

The service account is never returned by either route. The phone receives
messages; only the server sends them.
"""
from odoo import fields, http
from odoo.http import request

from ._compat import JSON, ok, err


class KormiPushController(http.Controller):

    def _device_for(self, token_label=None):
        """The kormi.device row for this session, if the app enrolled one."""
        devices = request.env['kormi.device'].sudo()
        return devices.search(
            [('user_id', '=', request.env.user.id), ('revoked', '=', False)],
            order='last_seen desc, id desc', limit=1)

    @http.route('/kormi/api/v1/push/config', type=JSON, auth='user')
    def config(self, **kw):
        """Firebase client values for this company, or `enabled: false`.

        An empty answer is normal and not an error: a company that has not
        set Firebase up still gets notifications in the app, read from the
        feed while the app is open.
        """
        cfg = request.env['kormi.config'].sudo().get_singleton()
        client = cfg._push_client_config()
        if not client:
            return ok({'enabled': False})
        return ok({'enabled': True, 'firebase': client})

    @http.route('/kormi/api/v1/push/register', type=JSON, auth='user')
    def register(self, token=None, label=None, platform=None,
                 app_version=None, **kw):
        """Remember this device's Firebase registration token.

        Called after login and again whenever Firebase rotates the token.
        Passing an empty token clears it, which is what the app does on
        logout so the next person on the phone gets nobody else's
        notifications.
        """
        if token is not None and not isinstance(token, str):
            return err('bad_request', 'The push token must be text.')

        devices = request.env['kormi.device'].sudo()
        device = self._device_for()
        values = {
            'fcm_token': token or False,
            'fcm_token_updated': fields.Datetime.now(),
        }
        if device:
            device.write(values)
            return ok({'stored': bool(token), 'device_id': device.id})

        # An internal user signs in with a password and never enrols a
        # device, so there is no row yet. Make one: without it this server
        # has nowhere to keep the token and could never reach the phone.
        values.update({
            'user_id': request.env.user.id,
            'label': label or 'Mobile app',
            'platform': platform if platform in ('android', 'ios') else 'other',
            'app_version': app_version or False,
        })
        device = devices.create(values)
        return ok({'stored': bool(token), 'device_id': device.id})
