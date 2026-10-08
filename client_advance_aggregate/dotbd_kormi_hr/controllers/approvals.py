# -*- coding: utf-8 -*-
"""Odoo Approvals for internal users (Enterprise app `approvals`, optional).

Requests by category (business trip, borrow items, payment…), the approvers
Odoo picks for them, and approving / refusing as one of those approvers.
Everything runs with the caller's OWN Odoo rights: Odoo's record rules let a
user see their own requests and the ones they approve; Approval Officers and
Administrators see all. Nothing here uses sudo — except the read-only window
for portal managers whose grant has "View Scoped Approval Requests": they read
(never write) the requests of the people in their grant's scope.

Version differences handled here, not in the app:
  * Odoo 18 can require approvers in sequence: a later approver is
    'waiting' until the earlier ones decide. 19 and 20 dropped it.
  * `approval_type` (purchase…) exists on 18 and 19 only.
  * Categories that need product lines are shown but created in Odoo web.
"""
import base64
import binascii
from datetime import datetime, timezone

from markupsafe import escape

from odoo import fields, http
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.http import request
from odoo.tools import html2plaintext

from ._compat import JSON, ok, err
from ._portal_read import attachment_url, portal_read_scope
from ._search import AND, SearchSpec

PAGE = 40
MAX_FILE_BYTES = 10 * 1024 * 1024
GROUP_OFFICER = 'approvals.group_approval_user'
GROUP_ADMIN = 'approvals.group_approval_manager'
USER_ERRORS = (AccessError, MissingError, UserError, ValidationError)
# Category switches for optional request fields: 'required' | 'optional' | 'no'.
FIELD_FLAGS = ('has_date', 'has_period', 'has_quantity', 'has_amount', 'has_reference',
               'has_partner', 'has_payment_method', 'has_location', 'has_product')


def approvals_access(user):
    env = user.env
    if 'approval.request' not in env or user.share:
        readable = ('approval.request' in env
                    and portal_read_scope(env, 'can_view_approvals', user) is not None)
        return {'can_use_approvals': False, 'can_review_approvals': False,
                'is_approval_officer': False, 'can_view_approvals': readable,
                'approvals_read_only': readable}

    def group(xmlid):
        return bool(env.ref(xmlid, raise_if_not_found=False)) and user.has_group(xmlid)

    officer = group(GROUP_OFFICER) or group(GROUP_ADMIN)
    reviewer = officer or bool(env['approval.approver'].search_count(
        [('user_id', '=', user.id)], limit=1))
    return {'can_use_approvals': True, 'can_review_approvals': reviewer,
            'is_approval_officer': officer, 'can_view_approvals': True,
            'approvals_read_only': False}


def _ref(record):
    return {'id': record.id, 'name': record.display_name} if record else None


def _dt(value):
    return fields.Datetime.to_string(value) if value else None


def _parse_dt(value):
    """The app sends ISO 8601; Odoo stores naive UTC."""
    if not value:
        return False
    parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    if parsed.tzinfo:
        parsed = parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return parsed


def approval_search_spec(env):
    """Odoo's approval request search view (approval_request_views.xml)."""
    Request = env['approval.request']
    today = fields.Date.context_today(Request)
    filters = [
        ('my_requests', 'My Requests', 'who', lambda e: [('request_owner_id', '=', e.uid)], ('all',)),
        ('to_review', 'My Approvals to Review', 'who',
         lambda e: [('approver_ids.user_id', '=', e.uid), ('request_status', '=', 'pending')],
         ('all',)),
        ('to_submit', 'To Submit', 'status', [('request_status', '=', 'new')], ('mine', 'all')),
        ('submitted', 'Submitted', 'status', [('request_status', '=', 'pending')], ('mine', 'all')),
        ('approved', 'Approved', 'status', [('request_status', '=', 'approved')], ('mine', 'all')),
        ('refused', 'Refused', 'status', [('request_status', '=', 'refused')], ('mine', 'all')),
        ('canceled', 'Canceled', 'canceled', [('request_status', '=', 'cancel')], ('mine', 'all')),
        ('my_activities', 'My Activities', 'activity', lambda e: [('activity_user_id', '=', e.uid)], None),
        ('late_activities', 'Late Activities', 'activity',
         [('my_activity_date_deadline', '<', today)], None),
    ]
    if 'active' in Request._fields:                  # 19 and 20
        filters.insert(7, ('archived', 'Archived', 'archived', [('active', '=', False)], None))
    return SearchSpec(
        fields=[
            ('name', 'Subject', 'name'),
            ('owner', 'Request Owner', 'request_owner_id.name'),
            ('category', 'Category', 'category_id.name'),
        ],
        filters=filters,
        group_bys=[
            ('owner', 'Request Owner', 'request_owner_id'),
            ('category', 'Category', 'category_id'),
            ('status', 'Request Status', 'request_status'),
        ])


class KormiApprovalsController(http.Controller):

    def _denied(self):
        env = request.env
        if 'approval.request' not in env:
            return err('not_installed', 'Approvals is an Odoo Enterprise app and is not '
                       'installed on this Odoo.')
        if env.user.share:
            return err('internal_only', 'Approvals are available to internal users only.')
        return None

    def _portal_owners(self):
        """Users whose requests a portal manager may read, or None."""
        if 'approval.request' not in request.env:
            return None
        scope = portal_read_scope(request.env, 'can_view_approvals')
        return None if scope is None else scope.mapped('user_id')

    @staticmethod
    def _read_only(row):
        for key in list(row):
            if key.startswith('can_'):
                row[key] = False
        row['own'] = False
        row['my_status'] = None
        return row

    def _request(self, request_id):
        try:
            record = request.env['approval.request'].browse(int(request_id or 0)).exists()
        except (TypeError, ValueError):
            return None
        if record:
            record.check_access('read')
        return record

    def _category_payload(self, c):
        data = {
            'id': c.id, 'name': c.name,
            'description': c.description or '' if 'description' in c._fields else '',
            'requires_document': c.requirer_document == 'required',
            'minimum_approvers': c.approval_minimum,
            'manager_approval': bool(c.manager_approval) if 'manager_approval' in c._fields else False,
            # Product lines are edited in Odoo web.
            'app_supported': c.has_product != 'required',
            'fields': {flag[4:]: c[flag] for flag in FIELD_FLAGS if flag in c._fields},
        }
        return data

    def _row(self, r):
        user = request.env.user
        mine = r.request_owner_id == user
        my_approver = r.approver_ids.filtered(lambda a: a.user_id == user)[:1]
        status = r.request_status
        my_status = my_approver.status if my_approver else None
        return {
            'id': r.id,
            'name': r.name or '',
            'category': _ref(r.category_id),
            'owner': _ref(r.request_owner_id),
            'own': mine,
            'status': status,
            'my_status': my_status,
            'date': _dt(r.date), 'date_start': _dt(r.date_start), 'date_end': _dt(r.date_end),
            'amount': r.amount, 'quantity': r.quantity,
            'reference': r.reference or '', 'location': r.location or '',
            'partner': _ref(r.partner_id),
            'submitted_on': _dt(r.date_confirmed),
            'attachments': r.attachment_number,
            'approvers': [{
                'id': a.id, 'user': _ref(a.user_id), 'status': a.status,
                'required': bool(a.required) if 'required' in a._fields else False,
            } for a in r.approver_ids],
            'can_edit': mine and status == 'new',
            'can_submit': mine and status == 'new',
            'can_delete': mine and status in ('new', 'cancel'),
            # Same rules as Odoo's form buttons: the owner cancels a submitted
            # request; an approver or an Approval Officer puts it back to draft.
            'can_cancel': mine and status not in ('new', 'cancel'),
            'can_draft': status == 'cancel' and bool(my_status or r.has_access_to_request),
            'can_approve': my_status == 'pending' and status == 'pending',
            'can_refuse': my_status == 'pending' and status == 'pending',
            'can_withdraw': my_status in ('approved', 'refused') and status in ('pending', 'approved', 'refused'),
        }

    # ── read ────────────────────────────────────────────────────────────────
    @http.route('/kormi/api/v1/approvals/meta', type=JSON, auth='user')
    def meta(self, **kw):
        env = request.env
        portal = self._portal_owners()
        if portal is None:
            denied = self._denied()
            if denied:
                return denied
        Category = env['approval.category'].sudo() if portal is not None else env['approval.category']
        categories = Category.search([], order='sequence, id')
        return ok({
            'categories': [self._category_payload(c) for c in categories],
            # Odoo's own search view: search fields, filters, group by.
            'search': approval_search_spec(env).describe(),
            **approvals_access(env.user),
        })

    @http.route('/kormi/api/v1/approvals/list', type=JSON, auth='user')
    def list(self, scope='mine', status=None, offset=0, limit=PAGE, search=None,
             search_in=None, filters=None, group_by=None, group_value=None, **kw):
        """One scope (mine / to_review / all) narrowed like Odoo's search view.
        Portal managers: every request of the people in their scope, read only."""
        env = request.env
        uid = env.uid
        portal = self._portal_owners()
        if portal is None:
            denied = self._denied()
            if denied:
                return denied
        if portal is not None:
            scope = 'all'
            domain = [('request_owner_id', 'in', portal.ids)]
        elif scope == 'to_review':
            domain = [('approver_ids.user_id', '=', uid), ('request_status', '=', 'pending')]
        elif scope == 'all':
            if not approvals_access(env.user)['is_approval_officer']:
                return err('access_denied', 'Only Approval Officers see every request.')
            domain = []
        else:
            domain = [('request_owner_id', '=', uid)]
        if status:
            domain.append(('request_status', '=', status))
        spec = approval_search_spec(env)
        domain = AND([domain, spec.domain(env, search, search_in, filters)])
        Request = env['approval.request'].sudo() if portal is not None else env['approval.request']
        if spec.uses_archived(filters):
            Request = Request.with_context(active_test=False)
        if group_by and group_value is None:
            groups = spec.groups(Request, domain, group_by)
            if groups is None:
                return err('bad_request', 'Unknown group by.')
            return ok({'groups': groups, 'count': sum(g['count'] for g in groups)})
        if group_by:
            domain = AND([domain, spec.group_domain(Request, group_by, group_value)])
        records = Request.search(domain, order='create_date desc, id desc',
                                 offset=int(offset or 0), limit=min(int(limit or PAGE), 200))
        rows = [self._row(r) for r in records]
        if portal is not None:
            rows = [self._read_only(r) for r in rows]
        if scope == 'to_review':
            rows = [r for r in rows if r['can_approve']]
        return ok({'requests': rows, 'count': Request.search_count(domain)})

    @http.route('/kormi/api/v1/approvals/get', type=JSON, auth='user')
    def get(self, request_id=None, **kw):
        portal = self._portal_owners()
        if portal is not None:
            try:
                record = request.env['approval.request'].sudo().browse(
                    int(request_id or 0)).exists()
            except (TypeError, ValueError):
                record = None
            if not record or record.request_owner_id not in portal:
                return err('not_found', 'Request not found.')
        else:
            denied = self._denied()
            if denied:
                return denied
            try:
                record = self._request(request_id)
            except AccessError:
                return err('access_denied', 'You cannot open this request.')
            if not record:
                return err('not_found', 'Request not found.')
        row = self._row(record)
        if portal is not None:
            row = self._read_only(row)
        row['description'] = html2plaintext(record.reason or '').strip()
        row['category_detail'] = self._category_payload(record.category_id)
        row['files'] = [{'id': a.id, 'name': a.name, 'mimetype': a.mimetype,
                         'url': attachment_url(a)}
                        for a in record.attachment_ids]
        if 'product_line_ids' in record._fields:
            row['products'] = [{'product': _ref(l.product_id), 'description': l.description or '',
                                'quantity': l.quantity} for l in record.product_line_ids]
        return ok(row)

    @http.route('/kormi/api/v1/approvals/summary', type=JSON, auth='user')
    def summary(self, **kw):
        env = request.env
        portal = self._portal_owners()
        if portal is not None:
            Request = env['approval.request'].sudo()
            return ok({'read_only': True, 'mine': {}, 'to_review': 0, 'company': {
                status: Request.search_count([('request_owner_id', 'in', portal.ids),
                                              ('request_status', '=', status)])
                for status in ('pending', 'approved', 'refused')}})
        denied = self._denied()
        if denied:
            return denied
        Request = env['approval.request']
        uid = env.uid
        data = {
            'mine': {status: Request.search_count([('request_owner_id', '=', uid),
                                                   ('request_status', '=', status)])
                     for status in ('new', 'pending', 'approved', 'refused')},
            'to_review': len(Request.search([
                ('approver_ids.user_id', '=', uid), ('request_status', '=', 'pending'),
            ]).filtered(lambda r: self._row(r)['can_approve'])),
        }
        if approvals_access(env.user)['is_approval_officer']:
            data['company'] = {status: Request.search_count([('request_status', '=', status)])
                               for status in ('pending', 'approved', 'refused')}
        return ok(data)

    # ── write ───────────────────────────────────────────────────────────────
    def _values(self, data, category):
        vals = {}
        if 'name' in data:
            vals['name'] = (data.get('name') or '').strip()
        if 'description' in data:
            vals['reason'] = '<p>%s</p>' % escape(data.get('description') or '').replace('\n', '<br/>')
        flags = {flag[4:]: category[flag] for flag in FIELD_FLAGS if flag in category._fields}
        if flags.get('date') != 'no' and 'date' in data:
            vals['date'] = _parse_dt(data['date'])
        if flags.get('period') != 'no':
            for key in ('date_start', 'date_end'):
                if key in data:
                    vals[key] = _parse_dt(data[key])
        for key, flag in (('amount', 'amount'), ('quantity', 'quantity')):
            if flags.get(flag) != 'no' and data.get(key) is not None:
                vals[key] = float(data[key])
        for key in ('reference', 'location'):
            if flags.get(key) != 'no' and key in data:
                vals[key] = (data.get(key) or '').strip()
        if flags.get('partner') != 'no' and data.get('partner_id'):
            vals['partner_id'] = int(data['partner_id'])
        return vals

    def _missing(self, record):
        """Fields the category marks as required but the request left empty."""
        names = {'date': 'date', 'period': 'date_start', 'amount': 'amount',
                 'quantity': 'quantity', 'reference': 'reference', 'location': 'location',
                 'partner': 'partner_id'}
        category = record.category_id
        missing = []
        for flag, field in names.items():
            if ('has_' + flag) in category._fields and category['has_' + flag] == 'required' \
                    and not record[field]:
                missing.append(flag)
        return missing

    def _attach(self, record, files):
        for item in files or []:
            try:
                raw = base64.b64decode(item.get('data') or '', validate=True)
            except (binascii.Error, ValueError):
                raise UserError('A file could not be read.')
            if not raw:
                continue
            if len(raw) > MAX_FILE_BYTES:
                raise UserError('A file is larger than 10 MB.')
            attachment = request.env['ir.attachment'].create({
                'name': (item.get('name') or 'document')[:120], 'raw': raw,
                'res_model': 'approval.request', 'res_id': record.id,
                'mimetype': item.get('mimetype') or None,
            })
            record.message_post(body='Document added from Kormi HR.',
                                attachment_ids=attachment.ids)

    @http.route('/kormi/api/v1/approvals/save', type=JSON, auth='user')
    def save(self, request_id=None, data=None, files=None, submit=False, **kw):
        denied = self._denied()
        if denied:
            return denied
        env = request.env
        data = data or {}
        try:
            if request_id:
                record = self._request(request_id)
                if not record:
                    return err('not_found', 'Request not found.')
                if not self._row(record)['can_edit']:
                    return err('locked', 'This request can no longer be changed.')
                vals = self._values(data, record.category_id)
                if vals:
                    record.write(vals)
            else:
                category = env['approval.category'].browse(int(data.get('category_id') or 0)).exists()
                if not category:
                    return err('missing_category', 'Choose a category.')
                if category.has_product == 'required':
                    return err('needs_products', 'This category needs product lines; '
                               'create it in Odoo.')
                vals = self._values(data, category)
                vals['category_id'] = category.id
                vals.setdefault('name', category.name)
                record = env['approval.request'].create(vals)
            self._attach(record, files)
            if submit:
                missing = self._missing(record)
                if missing:
                    env.cr.rollback()
                    return err('missing_fields', 'Fill in: %s.' % ', '.join(missing),
                               missing=missing)
                record.action_confirm()
        except USER_ERRORS as exc:
            env.cr.rollback()
            return err('refused', str(exc.args[0] if exc.args else exc))
        except (TypeError, ValueError):
            env.cr.rollback()
            return err('bad_request', 'Some values could not be read.')
        return ok(self._row(record))

    @http.route('/kormi/api/v1/approvals/act', type=JSON, auth='user')
    def act(self, request_id=None, action=None, reason=None, **kw):
        """submit | approve | refuse | withdraw | cancel | draft | delete"""
        denied = self._denied()
        if denied:
            return denied
        try:
            record = self._request(request_id)
        except AccessError:
            return err('access_denied', 'You cannot open this request.')
        if not record:
            return err('not_found', 'Request not found.')
        allowed = {'submit': 'can_submit', 'approve': 'can_approve', 'refuse': 'can_refuse',
                   'withdraw': 'can_withdraw', 'cancel': 'can_cancel', 'draft': 'can_draft',
                   'delete': 'can_delete'}.get(action)
        if not allowed:
            return err('bad_request', 'Unknown action.')
        if not self._row(record)[allowed]:
            return err('not_allowed', 'You cannot do that with this request now.')
        try:
            if action == 'submit':
                missing = self._missing(record)
                if missing:
                    return err('missing_fields', 'Fill in: %s.' % ', '.join(missing),
                               missing=missing)
                record.action_confirm()
            elif action == 'approve':
                record.action_approve()
            elif action == 'refuse':
                record.action_refuse()
                if (reason or '').strip():
                    record.message_post(body=escape(reason.strip()),
                                        message_type='comment',
                                        subtype_xmlid='mail.mt_comment')
            elif action == 'withdraw':
                record.action_withdraw()
            elif action == 'cancel':
                record.action_cancel()
            elif action == 'draft':
                record.action_draft()
            elif action == 'delete':
                record.unlink()
                return ok({'id': int(request_id), 'deleted': True})
        except USER_ERRORS as exc:
            request.env.cr.rollback()
            return err('refused', str(exc.args[0] if exc.args else exc))
        record.invalidate_recordset()
        return ok(self._row(record))
