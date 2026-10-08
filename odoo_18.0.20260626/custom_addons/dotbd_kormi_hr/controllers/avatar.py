# -*- coding: utf-8 -*-
"""Small round photos next to people's names in the app.

The app shows images with a plain HTTP GET, which carries no Odoo session, and
portal users may not read employee photos at all. So the app asks once, in a
batch, for signed links to the people it is about to draw; a link is signed
only for someone this user may already see (internal users: Odoo's public
employee directory; portal users: their grant's scope). The image route then
serves just that photo, checking the signature.
"""
from odoo import http
from odoo.http import request
from odoo.tools import consteq, hmac as odoo_hmac

from ._compat import JSON, ok

SCOPES = {'employee': 'kormi-avatar-employee', 'user': 'kormi-avatar-user'}
MAX_IDS = 300


def avatar_path(kind, record_id):
    token = odoo_hmac(request.env(su=True), SCOPES[kind], int(record_id))
    return '/kormi/api/v1/avatar/%s/%d/%s' % (kind, int(record_id), token)


def _ints(values):
    out = []
    for value in (values or [])[:MAX_IDS]:
        try:
            out.append(int(value))
        except (TypeError, ValueError):
            continue
    return out


class KormiAvatarController(http.Controller):

    def _visible_employees(self, ids):
        env = request.env
        if env.user._is_internal():
            # What Odoo shows every internal user: the public directory.
            Public = env['hr.employee.public'] if 'hr.employee.public' in env else env['hr.employee']
            return set(Public.search([('id', 'in', ids)]).ids)
        grant = env['kormi.access.grant'].sudo()._resolve_for_user(env.uid)
        if not grant:
            return set()
        allowed = set(grant.employee_id.ids)
        if grant.can_view_team:
            allowed |= set(grant._scoped_employee_ids())
        return allowed & set(ids)

    def _visible_users(self, ids):
        env = request.env
        if env.user._is_internal():
            return set(env['res.users'].search([('id', 'in', ids)]).ids)
        employees = env['hr.employee'].sudo().search([('user_id', 'in', ids)])
        seen = self._visible_employees(employees.ids)
        return {e.user_id.id for e in employees if e.id in seen} | ({env.uid} & set(ids))

    @http.route('/kormi/api/v1/avatars', type=JSON, auth='user')
    def avatars(self, employee_ids=None, user_ids=None, **kw):
        """{employees: {id: path}, users: {id: path}} for the ids the caller
        may see; others are left out and the app draws initials."""
        employees = self._visible_employees(_ints(employee_ids)) if employee_ids else set()
        users = self._visible_users(_ints(user_ids)) if user_ids else set()
        return ok({
            'employees': {str(i): avatar_path('employee', i) for i in employees},
            'users': {str(i): avatar_path('user', i) for i in users},
        })

    @http.route(['/kormi/api/v1/avatar/<string:kind>/<int:record_id>/<string:token>'],
                type='http', auth='public', methods=['GET'])
    def avatar(self, kind, record_id, token, **kw):
        if kind not in SCOPES:
            raise request.not_found()
        expected = odoo_hmac(request.env(su=True), SCOPES[kind], record_id)
        if not consteq(expected, token):
            raise request.not_found()
        model = 'hr.employee' if kind == 'employee' else 'res.users'
        record = request.env[model].sudo().browse(record_id).exists()
        if not record:
            raise request.not_found()
        placeholder = record._avatar_get_placeholder_path() \
            if hasattr(record, '_avatar_get_placeholder_path') else None
        stream = request.env['ir.binary']._get_image_stream_from(
            record, 'avatar_128', placeholder=placeholder)
        return stream.get_response(max_age=86400)
