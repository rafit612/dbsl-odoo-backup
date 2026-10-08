# -*- coding: utf-8 -*-
"""App notifications: feed, mark read, and approve / refuse from a pop-up.

Works for internal and portal users alike. Every read is limited to the
caller's own rows (sudo + user filter); acting on a leave runs with the
caller's own Odoo rights, and only internal users may act at all.
"""
from odoo import fields, http
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request
from odoo.tools import html2plaintext

from ._compat import JSON, ok, err


# The notifications page's tabs. General is everything (the default tab);
# the others narrow it to one kind of HR news, whether it came from the Kormi
# app or from Odoo itself (the user's Odoo inbox and activities), sorted by
# the record it is about. A tab is sent only where its app is installed.
TABS = [
    # key, label, icon (app side), Odoo models, Kormi kinds
    ('general', 'General', 'all', (), ()),
    ('leave', 'Leave', 'leave', ('hr.leave', 'hr.leave.allocation'),
     ('leave_request', 'leave_decision')),
    ('overtime', 'Overtime', 'overtime',
     ('hr.attendance.overtime', 'hr.attendance.overtime.line'), ('overtime',)),
    ('late', 'Late', 'late', ('late.check.in',), ('late',)),
    ('payslip', 'Payslips', 'payslip', ('hr.payslip', 'hr.payslip.run', 'dotbd.payslip'), ()),
    ('approvals', 'Approvals', 'approvals',
     ('hr.expense', 'hr.expense.sheet', 'approval.request'), ()),
    ('recruitment', 'Recruitment', 'recruitment', ('hr.applicant', 'hr.candidate', 'hr.job'),
     ('new_applicants',)),
]
TAB_MODELS = {key: models for key, _l, _i, models, _k in TABS}
TAB_KINDS = {key: kinds for key, _l, _i, _m, kinds in TABS}
# Chat has its own tab in the app; its messages would drown everything else.
SKIP_MODELS = ('discuss.channel', 'mail.channel')
BODY_CHARS = 300


def _plain(html):
    """Readable text from an Odoo message body. html2plaintext alone turns
    links into "name [1]" plus footnotes, bold into *…* and <br/> runs into
    stacks of blank lines — all of which showed up on the phone."""
    import re
    html = re.sub(r'<a\b[^>]*>(.*?)</a>', r'\1', html or '', flags=re.S | re.I)
    text = html2plaintext(html)
    text = re.sub(r'\*+([^*\n]+)\*+', r'\1', text)     # *bold* → bold
    text = re.sub(r'^\s*\*+\s*$', '', text, flags=re.M)   # lone "**"
    text = re.sub(r'[ \t]+\n', '\n', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def _tabs(env):
    """The tabs this database can fill: an app must be installed for its tab."""
    present = []
    for key, label, icon, models, _kinds in TABS:
        if key == 'general' or any(m in env for m in models):
            present.append({'key': key, 'label': label, 'icon': icon})
    return present


def _category(model=None, kind=None):
    for key, _l, _i, models, kinds in TABS[1:]:
        if (model and model in models) or (kind and kind in kinds):
            return key
    return 'general'


def _tab_domain(tab):
    """Kormi's own rows in one tab (General = all of them)."""
    if tab in TAB_KINDS and tab != 'general':
        return [('kind', 'in', list(TAB_KINDS[tab]) or ['-'])]
    return []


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

    # ── Odoo's own notifications: the inbox and the activities ──────────────
    def _inbox_domain(self, tab, unread=False):
        partner = request.env.user.partner_id
        domain = [('res_partner_id', '=', partner.id), ('notification_type', '=', 'inbox'),
                  ('mail_message_id.model', 'not in', list(SKIP_MODELS))]
        if tab and tab != 'general':
            domain.append(('mail_message_id.model', 'in', list(TAB_MODELS.get(tab) or ['-'])))
        if unread:
            domain.append(('is_read', '=', False))
        return domain

    def _inbox(self, tab, limit):
        Notif = request.env['mail.notification'].sudo()
        rows = []
        for n in Notif.search(self._inbox_domain(tab), order='id desc', limit=limit):
            msg = n.mail_message_id
            text = _plain(msg.body)
            if not text:                      # a tracked change: "Stage Changed"…
                text = msg.subtype_id.name or ''
            rows.append({
                'id': 'm%d' % n.id,
                'source': 'odoo',
                'kind': 'odoo_message',
                'category': _category(model=msg.model),
                'model': msg.model or False,
                'res_id': msg.res_id or False,
                'title': msg.record_name or msg.subject or (msg.subtype_id.name or 'Message'),
                'body': text[:BODY_CHARS],
                'author': msg.author_id.name or '',
                'author_user_id': msg.author_id.user_ids[:1].id or False,
                'created': fields.Datetime.to_string(msg.date or n.create_date),
                'read': bool(n.is_read),
                'popup': False,
                'can_act': False,
                'leave_id': False,
                'leave_state': False,
                'employee_name': '',
                'count': 0,
            })
        return rows

    def _activities(self, tab, limit):
        env = request.env
        if 'mail.activity' not in env:
            return []
        domain = [('user_id', '=', env.uid)]
        if tab and tab != 'general':
            domain.append(('res_model', 'in', list(TAB_MODELS.get(tab) or ['-'])))
        rows = []
        for a in env['mail.activity'].sudo().search(domain, order='date_deadline, id desc',
                                                    limit=limit):
            note = _plain(a.note)
            rows.append({
                'id': 'a%d' % a.id,
                'source': 'odoo',
                'kind': 'odoo_activity',
                'category': _category(model=a.res_model),
                'model': a.res_model or False,
                'res_id': a.res_id or False,
                'title': a.summary or a.activity_type_id.name or 'To do',
                'body': ' · '.join(p for p in (a.res_name, note[:BODY_CHARS]) if p),
                'due': fields.Date.to_string(a.date_deadline) if a.date_deadline else False,
                'state': a.state if 'state' in a._fields else False,
                'created': fields.Datetime.to_string(a.create_date),
                # A to-do, not news: never counted as unread.
                'read': True,
                'popup': False,
                'can_act': False,
                'leave_id': False,
                'leave_state': False,
                'employee_name': '',
                'count': 0,
            })
        return rows

    def _unread_by_tab(self, mine, tabs):
        Notification = request.env['kormi.notification'].sudo()
        unread = mine + [('read_at', '=', False)]
        counts = {t['key']: Notification.search_count(unread + _tab_domain(t['key']))
                  for t in tabs}
        inbox = request.env['mail.notification'].sudo().search(
            self._inbox_domain('general', unread=True), limit=5000)
        per_model = {}
        for n in inbox:
            per_model[n.mail_message_id.model] = per_model.get(n.mail_message_id.model, 0) + 1
        for model, count in per_model.items():
            counts['general'] = counts.get('general', 0) + count
            cat = _category(model=model)
            if cat != 'general' and cat in counts:
                counts[cat] += count
        return counts

    @http.route('/kormi/api/v1/notifications/feed', type=JSON, auth='user')
    def feed(self, limit=30, offset=0, tab=None, **kw):
        """Newest first: Kormi's own notifications, the Odoo inbox and open
        Odoo activities, merged. `tab` narrows to one category (General, the
        default, is everything); unread counts cover every tab for the badges."""
        user = request.env.user
        Notification = request.env['kormi.notification'].sudo()
        Notification._sync_applicants(user)
        # A new_applicants row with no applicants is only a watermark.
        mine = [('user_id', '=', user.id),
                '|', ('kind', '!=', 'new_applicants'), ('applicant_count', '>', 0)]
        limit = max(1, min(int(limit or 30), 100))
        offset = max(0, int(offset or 0))
        # Enough of each source to fill this page after merging.
        window = offset + limit
        own = [dict(self._payload(r), source='kormi', category=_category(kind=r.kind))
               for r in Notification.search(mine + _tab_domain(tab), limit=window)]
        odoo = self._inbox(tab, window) + self._activities(tab, window)
        items = sorted(own + odoo, key=lambda x: (x['created'] or '', str(x['id'])),
                       reverse=True)[offset:offset + limit]
        tabs = _tabs(request.env)
        by_tab = self._unread_by_tab(mine, tabs)
        emp = self._employee()
        return ok({
            'notifications': items,
            'tabs': tabs,
            'unread': by_tab.get('general', 0),
            'unread_by_tab': by_tab,
            'reminders': Notification._reminders_for(emp) if emp else [],
            'server_time': fields.Datetime.to_string(fields.Datetime.now()),
        })

    @http.route('/kormi/api/v1/notifications/read', type=JSON, auth='user',
                methods=['POST'])
    def mark_read(self, ids=None, all=False, tab=None, **kw):
        """Kormi rows by number, Odoo inbox items as "m<id>" — marked read in
        Odoo too, so the web client agrees. Activities are to-dos, not read."""
        now = fields.Datetime.now()
        domain = [('user_id', '=', request.env.uid), ('read_at', '=', False)]
        inbox = request.env['mail.notification'].sudo()
        if all:
            domain += _tab_domain(tab)
            inbox = inbox.search(self._inbox_domain(tab, unread=True))
        else:
            own_ids, inbox_ids = [], []
            for value in ids or []:
                text = str(value)
                if text.startswith('m') and text[1:].isdigit():
                    inbox_ids.append(int(text[1:]))
                elif text.isdigit():
                    own_ids.append(int(text))
            domain.append(('id', 'in', own_ids))
            inbox = inbox.search(self._inbox_domain('general', unread=True)
                                 + [('id', 'in', inbox_ids)])
        records = request.env['kormi.notification'].sudo().search(domain)
        records.write({'read_at': now})
        inbox.write({'is_read': True, 'read_date': now})
        return ok({'marked': len(records) + len(inbox)})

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
