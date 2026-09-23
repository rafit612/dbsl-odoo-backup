# -*- coding: utf-8 -*-
"""App notifications: feed, mark read, and approve / refuse from a pop-up.

Works for internal and portal users alike. Every read is limited to the
caller's own rows (sudo + user filter); acting on a leave runs with the
caller's own Odoo rights, and only internal users may act at all.
"""
from odoo import fields, http
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request

from ._compat import JSON, ok, err


def _remote_ip():
    try:
        return request.httprequest.remote_addr
    except Exception:  # pragma: no cover
        return None


class KormiNotificationController(http.Controller):

    def _employee(self):
        user = request.env.user
        emp = user.sudo().employee_id
        if not emp:
            emp = request.env['kormi.access.grant'].sudo()._resolve_for_user(user.id).employee_id
        return emp

    def _payload(self, rec):
        leave = rec.leave_id
        pending = bool(leave) and leave.state in ('confirm', 'validate1')
        return {
            'id': rec.id,
            'kind': rec.kind,
            'title': rec.title,
            'body': rec.body or '',
            'created': fields.Datetime.to_string(rec.create_date),
            'read': bool(rec.read_at),
            'popup': rec.popup,
            'leave_id': leave.id or False,
            'leave_state': leave.state or False,
            'employee_name': rec.employee_id.name or '',
            'can_act': bool(rec.can_act and pending and not request.env.user.share),
            'count': rec.applicant_count,
        }

    @http.route('/kormi/api/v1/notifications/feed', type=JSON, auth='user')
    def feed(self, limit=30, offset=0, **kw):
        user = request.env.user
        Notification = request.env['kormi.notification'].sudo()
        Notification._sync_applicants(user)
        # A new_applicants row with no applicants is only a watermark.
        mine = [('user_id', '=', user.id),
                '|', ('kind', '!=', 'new_applicants'), ('applicant_count', '>', 0)]
        # offset lets the notifications page load older ones as it scrolls;
        # the pop-up poll never passes it and keeps reading the newest.
        records = Notification.search(
            mine, limit=max(1, min(int(limit or 30), 100)),
            offset=max(0, int(offset or 0)))
        emp = self._employee()
        return ok({
            'notifications': [self._payload(r) for r in records],
            'unread': Notification.search_count(mine + [('read_at', '=', False)]),
            'reminders': Notification._reminders_for(emp) if emp else [],
            'server_time': fields.Datetime.to_string(fields.Datetime.now()),
        })

    @http.route('/kormi/api/v1/notifications/read', type=JSON, auth='user',
                methods=['POST'])
    def mark_read(self, ids=None, all=False, **kw):
        domain = [('user_id', '=', request.env.uid), ('read_at', '=', False)]
        if not all:
            domain.append(('id', 'in', [int(i) for i in (ids or [])]))
        records = request.env['kormi.notification'].sudo().search(domain)
        records.write({'read_at': fields.Datetime.now()})
        return ok({'marked': len(records)})

    @http.route('/kormi/api/v1/notifications/act', type=JSON, auth='user',
                methods=['POST'])
    def act(self, notification_id=None, action='approve', **kw):
        user = request.env.user
        if action not in ('approve', 'refuse'):
            return err('bad_action', 'Action must be approve or refuse.')
        rec = request.env['kormi.notification'].sudo().browse(int(notification_id or 0))
        if not rec.exists() or rec.user_id != user:
            return err('not_found')
        if user.share or not rec.can_act or not rec.leave_id:
            return err('capability_denied',
                       'Only internal users can approve or refuse from the app.')
        # The caller's own rights decide — no sudo on the leave itself.
        leave = request.env['hr.leave'].browse(rec.leave_id.id)
        before = {'state': leave.sudo().state}
        if before['state'] not in ('confirm', 'validate1'):
            return err('already_decided', 'This request was already decided.')
        try:
            if action == 'refuse':
                leave.action_refuse()
            elif before['state'] == 'validate1' and hasattr(leave, 'action_validate'):
                leave.action_validate()  # 18.0: final approval is a separate method
            else:
                leave.action_approve()
        except (AccessError, UserError, ValidationError) as exc:
            request.env['kormi.audit.log']._record(
                'leave.approve', outcome='error', employee=leave.sudo().employee_id,
                record=leave.sudo(), before=before, note=str(exc)[:200], ip=_remote_ip())
            return err('approve_failed', str(exc)[:300])
        rec.write({'read_at': fields.Datetime.now()})
        request.env['kormi.audit.log']._record(
            'leave.approve', outcome='applied', employee=leave.sudo().employee_id,
            record=leave.sudo(), before=before, after={'state': leave.sudo().state},
            note='%s (notification)' % action, ip=_remote_ip())
        return ok({'leave_id': leave.id, 'state': leave.sudo().state})
