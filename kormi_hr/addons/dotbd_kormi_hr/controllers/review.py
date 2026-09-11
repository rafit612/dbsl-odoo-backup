# -*- coding: utf-8 -*-
"""Attendance review for the app (ZKTeco / Hikvision / combined suites).

The suite flags punches it had to guess (auto-closed, duplicate, off-schedule…)
with `dotbd_needs_review` / `dotbd_review_state`. This exposes that list and
the suite's OWN actions — nothing here re-implements them:
  * approve  → `hr.attendance.action_dotbd_approve()`
  * correct  → `write()` of the times; the suite's write() marks it corrected.

Internal users act with their own Odoo rights. Portal users need a grant
flag (can_view_review / can_fix_review) and stay inside the grant's scope;
their reads/writes run with sudo — which keeps env.uid, so the suite still
stamps the real person as reviewer — and every action is audited.
"""
from odoo import fields, http
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.http import request

from ._compat import JSON, ok, err
from .auth import SUITE_PREFIXES, _remote_ip

STATES = ('pending', 'approved', 'corrected')


def review_available(env):
    """A suite is installed AND its HR review feature is switched on."""
    if 'dotbd_review_state' not in env['hr.attendance']._fields:
        return False
    ICP = env['ir.config_parameter'].sudo()
    return any(ICP.get_param('%s.enable_hr_review' % prefix, 'False') in ('True', '1', 'true')
               for prefix in SUITE_PREFIXES)


def _when(value):
    return str(value) if value else None


class KormiReviewController(http.Controller):

    def _scope(self):
        """(context, error). The context says which records and whether the
        caller may act; the error is a ready-to-return envelope."""
        env = request.env
        if not review_available(env):
            return None, err('not_available',
                             'Attendance review is not switched on for this company.')
        grant = env['kormi.access.grant'].sudo()._resolve_for_user(env.uid)
        if env.user._is_internal():
            Att = env['hr.attendance']
            if not Att.has_access('read'):
                return None, err('access_denied', 'You do not have access to attendance review.')
            return {'Att': Att, 'domain': [], 'can_act': Att.has_access('write'),
                    'portal': False, 'grant': grant}, None
        if not grant or not (grant.can_view_review or grant.can_fix_review):
            return None, err('no_grant', 'Attendance review has not been granted to you.')
        return {'Att': env['hr.attendance'].sudo(),
                'domain': [('employee_id', 'in', grant._scoped_employee_ids())],
                'can_act': bool(grant.can_fix_review), 'portal': True, 'grant': grant}, None

    @staticmethod
    def _row(rec, reasons):
        return {
            'id': rec.id,
            'employee_id': rec.employee_id.id,
            'employee_name': rec.employee_id.sudo().name,
            'check_in': _when(rec.check_in),
            'check_out': _when(rec.check_out),
            'reason': rec.dotbd_flag_reason or '',
            'reason_label': reasons.get(rec.dotbd_flag_reason, ''),
            'note': rec.dotbd_flag_note or '',
            'original_check_in': _when(rec.dotbd_original_check_in),
            'original_check_out': _when(rec.dotbd_original_check_out),
            'state': rec.dotbd_review_state or '',
            'reviewed_by': rec.dotbd_reviewed_by.sudo().name or '',
            'reviewed_on': _when(rec.dotbd_reviewed_on),
        }

    @http.route('/kormi/api/v1/review/list', type=JSON, auth='user')
    def review_list(self, state='pending', offset=0, limit=50, **kw):
        ctx, error = self._scope()
        if error:
            return error
        state = state if state in STATES else 'pending'
        Att = ctx['Att']
        domain = [('dotbd_review_state', '=', state)] + ctx['domain']
        try:
            total = Att.search_count(domain)
            recs = Att.search(domain, order='check_in desc',
                              offset=max(0, int(offset)), limit=max(1, min(int(limit), 100)))
            reasons = dict(Att._fields['dotbd_flag_reason'].selection)
            rows = [self._row(rec, reasons) for rec in recs]
        except AccessError:
            return err('access_denied', 'You do not have access to attendance review.')
        return ok({'records': rows, 'total': total, 'state': state, 'can_act': ctx['can_act']})

    @http.route('/kormi/api/v1/review/act', type=JSON, auth='user', methods=['POST'])
    def review_act(self, attendance_id=None, action=None, check_in=None, check_out=None, **kw):
        ctx, error = self._scope()
        if error:
            return error
        if not ctx['can_act']:
            return err('access_denied', 'You may view attendance review but not change it.')
        if action not in ('approve', 'correct'):
            return err('bad_action', 'Choose approve or correct.')
        try:
            rec = ctx['Att'].browse(int(attendance_id)).exists()
        except (TypeError, ValueError):
            rec = None
        if not rec or (ctx['portal']
                       and rec.employee_id.id not in ctx['grant']._scoped_employee_ids()):
            return err('out_of_scope', 'This attendance is not in your access scope.')
        before = {'check_in': _when(rec.check_in), 'check_out': _when(rec.check_out),
                  'state': rec.dotbd_review_state}
        try:
            if action == 'approve':
                rec.action_dotbd_approve()
            else:
                vals = {}
                for key, raw in (('check_in', check_in), ('check_out', check_out)):
                    if raw:
                        try:
                            vals[key] = fields.Datetime.to_datetime(raw)
                        except (TypeError, ValueError):
                            return err('bad_time', 'Times must look like 2026-09-11 09:00:00.')
                if not vals:
                    return err('nothing_to_change', 'Give a new check-in or check-out time.')
                start = vals.get('check_in', rec.check_in)
                end = vals.get('check_out', rec.check_out)
                if start and end and end <= start:
                    return err('bad_time', 'Check-out must be after check-in.')
                rec.write(vals)
        except AccessError:
            return err('access_denied', 'You do not have access to change this attendance.')
        except (UserError, ValidationError) as exc:
            return err('refused', exc.args[0] if exc.args else str(exc))
        request.env['kormi.audit.log']._record(
            'review.%s' % action, employee=rec.employee_id.id, record=rec, before=before,
            after={'check_in': _when(rec.check_in), 'check_out': _when(rec.check_out),
                   'state': rec.dotbd_review_state},
            ip=_remote_ip())
        return ok({'id': rec.id, 'state': rec.dotbd_review_state})
