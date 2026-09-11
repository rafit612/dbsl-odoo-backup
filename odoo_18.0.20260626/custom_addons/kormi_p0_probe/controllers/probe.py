# -*- coding: utf-8 -*-
"""Phase 0 probe: prove the two-plane design and the token->session bridge.

Deliberately version-portable across Odoo 18.0, 19.0 and 19.5. Every
compatibility shim here is a finding that belongs in dotbd_kormi_hr.
"""
import logging
from odoo import release
from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

# ── Finding 1 (ARCHITECTURE 5.1) ────────────────────────────────────────────
# 18.0 has no 'jsonrpc' dispatcher at all: @route(type='jsonrpc') fails the
# assert in odoo/http.py at module load. 19.0+ accepts 'json' as a deprecated
# alias but logs a warning.
JSON = 'json' if release.version_info[0] < 19 else 'jsonrpc'

# ── Finding 2 (NEW — not in the original architecture) ──────────────────────
# 19.5 moved odoo/http.py to the package odoo/http/, and turned Session methods
# into module-level functions. finalize()'s *body* is byte-identical across all
# three versions; only how you call it changed.
try:                                                        # 19.5
    from odoo.http.session import finalize as _finalize_fn
except ImportError:                                         # 18.0 / 19.0
    _finalize_fn = None


def _finalize_session(session, env):
    if _finalize_fn is not None:
        _finalize_fn(session, env)
    else:
        session.finalize(env)


class KormiProbe(http.Controller):

    @http.route('/kormi/p0/whoami', type=JSON, auth='user')
    def whoami(self):
        u = request.env.user
        return {
            'uid': u.id,
            'login': u.login,
            'is_internal': u._is_internal(),
            'is_portal': u.has_group('base.group_portal'),
            'server_version': release.version,
            'route_type_used': JSON,
            'finalize_style': '19.5 function' if _finalize_fn else 'method',
        }

    @http.route('/kormi/p0/attendance', type=JSON, auth='user')
    def attendance(self):
        """Plane B read: sudo() only AFTER resolving the caller's own employee."""
        emp = request.env['hr.employee'].sudo().search(
            [('user_id', '=', request.env.uid)], limit=1)
        if not emp:
            return {'error': 'no_employee_record'}
        recs = request.env['hr.attendance'].sudo().search_read(
            [('employee_id', '=', emp.id)],
            ['id', 'check_in', 'check_out', 'worked_hours'],
            order='check_in desc', limit=10)
        return {'employee_id': emp.id, 'employee_name': emp.name,
                'count': len(recs),
                'records': [{k: str(v) for k, v in r.items()} for r in recs]}

    @http.route('/kormi/p0/attendance_edit', type=JSON, auth='user')
    def attendance_edit(self, attendance_id=None, check_out=None):
        """Plane B WRITE — the 'portal user can edit' requirement.

        Ownership is re-derived server-side; the client's claim is never trusted.
        """
        if not attendance_id:
            return {'error': 'attendance_id_required'}
        emp = request.env['hr.employee'].sudo().search(
            [('user_id', '=', request.env.uid)], limit=1)
        if not emp:
            return {'error': 'no_employee_record'}
        rec = request.env['hr.attendance'].sudo().browse(int(attendance_id))
        if not rec.exists():
            return {'error': 'not_found'}
        if rec.employee_id.id != emp.id:
            return {'error': 'not_yours', 'owner': rec.employee_id.id}
        before = str(rec.check_out)
        rec.write({'check_out': check_out})
        return {'ok': True, 'id': rec.id, 'before': before,
                'after': str(rec.check_out)}

    @http.route('/kormi/p0/token_session', type=JSON, auth='public', csrf=False)
    def token_session(self, api_key=None):
        """Exchange an API key for a session cookie.

        ── Finding 3 (NEW — invalidates ARCHITECTURE 4.1 as written) ──
        res.users._check_credentials only consults res.users.apikeys inside
        `if not interactive:`. /web/session/authenticate is interactive, so an
        API key is rejected there with plain "Access Denied". Keys work on the
        non-interactive RPC entry points (/jsonrpc, /xmlrpc) — which give no
        session cookie and cannot reach http.route controllers.

        So we verify the key ourselves and finalize the session directly.
        """
        if not api_key:
            return {'error': 'api_key_required'}

        uid = request.env['res.users.apikeys'].sudo()._check_credentials(
            scope='rpc', key=api_key)
        if not uid:
            return {'error': 'invalid_api_key'}

        user = request.env['res.users'].sudo().browse(uid)
        if not user.exists() or not user.active:
            return {'error': 'inactive_user'}

        env = request.env(user=uid, su=False)
        request.session['pre_login'] = user.login
        request.session['pre_uid'] = uid
        _finalize_session(request.session, env)
        request.env = env
        request.update_context(**request.session.context)

        return {'uid': uid, 'login': user.login,
                'is_internal': user._is_internal(), 'auth_method': 'apikey'}
