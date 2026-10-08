# -*- coding: utf-8 -*-
"""Recruitment for internal users (hr_recruitment is optional).

Job positions, applications by stage, moving an application, the evaluation
stars, a log note and the CVs attached to it. Everything runs with the
caller's OWN Odoo rights: the Interviewer / Officer / Manager groups and
Odoo's record rules decide what is visible and what may change. Nothing here
uses sudo. Portal users are refused — Odoo gives them no recruitment access.

Version differences handled here, not in the app:
  * Odoo 18 keeps the person on `hr.candidate` (`applicant.candidate_id`);
    the applicant exposes name/email/phone as related fields and CVs may be
    attached to either record. 19 and 19.5 dropped hr.candidate.
  * Optional fields (kanban_state, application_status, applicant_notes,
    salaries, is_published…) are read only when the model has them.
"""
import base64

from markupsafe import escape

from odoo import http
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.http import request
from odoo.tools import html2plaintext

from ._compat import JSON, ok, err

PAGE = 40
MAX_ATTACHMENT_BYTES = 15 * 1024 * 1024
GROUP_INTERVIEWER = 'hr_recruitment.group_hr_recruitment_interviewer'
GROUP_OFFICER = 'hr_recruitment.group_hr_recruitment_user'
GROUP_MANAGER = 'hr_recruitment.group_hr_recruitment_manager'


def recruitment_access(user):
    """Which recruitment screens this INTERNAL user gets (Odoo still checks
    every read and write)."""
    env = user.env
    if 'hr.applicant' not in env or user.share:
        return {'can_view_recruitment': False, 'can_manage_recruitment': False}

    def group(xmlid):
        return bool(env.ref(xmlid, raise_if_not_found=False)) and user.has_group(xmlid)

    officer = group(GROUP_OFFICER) or group(GROUP_MANAGER)
    return {
        'can_view_recruitment': officer or group(GROUP_INTERVIEWER),
        'can_manage_recruitment': officer,
    }


def _ref(record):
    return {'id': record.id, 'name': record.display_name} if record else None


def _when(value):
    return str(value) if value else None


def _has(record, field):
    return field in record._fields


def _recruiter(record):
    """19.5 renamed the recruiter to `recruiter_id` (an employee); 18 and 19
    use `user_id` (a user)."""
    for field in ('recruiter_id', 'user_id'):
        if field in record._fields:
            return _ref(record[field])
    return None


class KormiRecruitmentController(http.Controller):

    # ── guards ──────────────────────────────────────────────────────────────
    def _denied(self):
        env = request.env
        if 'hr.applicant' not in env:
            return err('not_installed', 'Recruitment is not installed on this Odoo.')
        if env.user.share:
            return err('internal_only', 'Recruitment is available to internal users only.')
        if not recruitment_access(env.user)['can_view_recruitment']:
            return err('access_denied', 'You do not have access to Recruitment.')
        return None

    def _applicant(self, applicant_id):
        try:
            applicant = request.env['hr.applicant'].browse(int(applicant_id or 0)).exists()
        except (TypeError, ValueError):
            return None
        if applicant:
            applicant.check_access('read')
        return applicant

    # ── helpers ─────────────────────────────────────────────────────────────
    def _stages(self, job):
        domain = []
        if job:
            domain = ['|', ('job_ids', '=', False), ('job_ids', 'in', job.ids)]
        return request.env['hr.recruitment.stage'].search(domain, order='sequence, id')

    def _stage_payload(self, stage):
        return {
            'id': stage.id, 'name': stage.name, 'sequence': stage.sequence,
            'fold': bool(stage.fold),
            'hired': bool(stage.hired_stage) if _has(stage, 'hired_stage') else False,
        }

    def _attachment_domain(self, applicant):
        refs = [('hr.applicant', applicant.id)]
        if _has(applicant, 'candidate_id') and applicant.candidate_id:
            refs.append(('hr.candidate', applicant.candidate_id.id))
        domain = []
        for index, (model, res_id) in enumerate(refs):
            if index:
                domain.insert(0, '|')
            domain += ['&', ('res_model', '=', model), ('res_id', '=', res_id)]
        return domain

    def _row(self, applicant):
        a = applicant
        return {
            'id': a.id,
            'name': a.partner_name or a.display_name,
            'email': a.email_from or None,
            'phone': a.partner_phone or None,
            'job': _ref(a.job_id),
            'stage': _ref(a.stage_id),
            'priority': int(a.priority or 0),
            'kanban_state': a.kanban_state if _has(a, 'kanban_state') else None,
            'status': a.application_status if _has(a, 'application_status') else None,
            'recruiter': _recruiter(a),
            'applied_on': _when(a.create_date),
            'attachments': request.env['ir.attachment'].search_count(self._attachment_domain(a)),
        }

    # ── read ────────────────────────────────────────────────────────────────
    @http.route('/kormi/api/v1/recruitment/jobs', type=JSON, auth='user')
    def jobs(self, **kw):
        denied = self._denied()
        if denied:
            return denied
        Job = request.env['hr.job']
        jobs = Job.search([], order='name')
        records = []
        for job in jobs:
            records.append({
                'id': job.id,
                'name': job.name,
                'department': _ref(job.department_id),
                'recruiter': _recruiter(job),
                'to_recruit': job.no_of_recruitment if _has(job, 'no_of_recruitment') else 0,
                'applications': job.application_count if _has(job, 'application_count') else 0,
                'new_applications': job.new_application_count if _has(job, 'new_application_count') else 0,
                'hired': job.no_of_hired_employee if _has(job, 'no_of_hired_employee') else 0,
                'published': bool(job.is_published) if _has(job, 'is_published') else None,
                'favorite': bool(job.is_favorite) if _has(job, 'is_favorite') else False,
            })
        records.sort(key=lambda r: (not r['favorite'], (r['name'] or '').lower()))
        return ok({'records': records,
                   'can_manage': recruitment_access(request.env.user)['can_manage_recruitment']})

    @http.route('/kormi/api/v1/recruitment/applications', type=JSON, auth='user')
    def applications(self, job_id=None, stage_id=None, search=None, offset=0, **kw):
        denied = self._denied()
        if denied:
            return denied
        env = request.env
        Applicant = env['hr.applicant']
        job = env['hr.job'].browse(int(job_id)).exists() if job_id else env['hr.job']
        base = [('job_id', '=', job.id)] if job else []
        if search:
            base += ['|', ('partner_name', 'ilike', search), ('email_from', 'ilike', search)]
        domain = base + ([('stage_id', '=', int(stage_id))] if stage_id else [])
        counts = {}
        for stage, count in Applicant._read_group(base, ['stage_id'], ['__count']):
            counts[stage.id if stage else 0] = count
        rows = Applicant.search(domain, offset=max(0, int(offset or 0)), limit=PAGE,
                                order='priority desc, id desc')
        return ok({
            'records': [self._row(a) for a in rows],
            'total': Applicant.search_count(domain),
            'stages': [dict(self._stage_payload(s), count=counts.get(s.id, 0))
                       for s in self._stages(job)],
        })

    @http.route('/kormi/api/v1/recruitment/applicant', type=JSON, auth='user')
    def applicant(self, applicant_id=None, **kw):
        denied = self._denied()
        if denied:
            return denied
        try:
            a = self._applicant(applicant_id)
            if not a:
                return err('not_found', 'This application no longer exists.')
            data = self._row(a)
            data.update({
                'linkedin': a.linkedin_profile or None if _has(a, 'linkedin_profile') else None,
                'availability': _when(a.availability) if _has(a, 'availability') else None,
                'degree': _ref(a.type_id) if _has(a, 'type_id') else None,
                'tags': [t.display_name for t in a.categ_ids] if _has(a, 'categ_ids') else [],
                'interviewers': [u.display_name for u in a.interviewer_ids] if _has(a, 'interviewer_ids') else [],
                'department': _ref(a.department_id),
                'company': _ref(a.company_id),
                'hire_date': _when(a.date_closed) if _has(a, 'date_closed') else None,
                'refuse_reason': _ref(a.refuse_reason_id) if _has(a, 'refuse_reason_id') else None,
                'candidate': _ref(a.candidate_id) if _has(a, 'candidate_id') else None,
                'notes': '',
                'salary_expected': None,
                'salary_proposed': None,
            })
            for field in ('applicant_notes', 'description'):
                if _has(a, field) and a[field]:
                    data['notes'] = html2plaintext(a[field] or '').strip()
                    break
            # Salaries are restricted to recruitment officers in some versions.
            for field, key in (('salary_expected', 'salary_expected'), ('salary_proposed', 'salary_proposed')):
                if _has(a, field):
                    try:
                        data[key] = a[field] or None
                    except AccessError:
                        pass
            data['attachments_list'] = [{
                'id': att.id, 'name': att.name, 'mimetype': att.mimetype,
                'size': att.file_size, 'created': _when(att.create_date),
            } for att in request.env['ir.attachment'].search(self._attachment_domain(a), order='create_date desc')]
            data['messages'] = self._messages(a)
            data['stages'] = [self._stage_payload(s) for s in self._stages(a.job_id)]
            return ok(data)
        except (AccessError, MissingError):
            return err('access_denied', 'You do not have access to this application.')

    def _messages(self, applicant):
        out = []
        for message in applicant.message_ids[:20]:
            text = html2plaintext(message.body or '').strip()
            changes = []
            # 19.5 dropped `tracking_value_ids` from mail.message; older
            # versions may also refuse tracking values to non-admins.
            if _has(message, 'tracking_value_ids'):
                try:
                    for tv in message.tracking_value_ids:
                        field = tv.field_id if _has(tv, 'field_id') else None
                        changes.append(field.field_description if field else '')
                except AccessError:
                    pass
            if not text and not changes:
                continue
            out.append({
                'date': _when(message.date),
                'author': message.author_id.display_name if message.author_id else None,
                'body': text,
                'changes': [c for c in changes if c],
            })
        return out

    @http.route('/kormi/api/v1/recruitment/attachment', type=JSON, auth='user')
    def attachment(self, attachment_id=None, **kw):
        denied = self._denied()
        if denied:
            return denied
        try:
            att = request.env['ir.attachment'].browse(int(attachment_id or 0)).exists()
            if not att or att.res_model not in ('hr.applicant', 'hr.candidate'):
                return err('not_found', 'This file is not attached to an application.')
            att.check_access('read')
            if (att.file_size or 0) > MAX_ATTACHMENT_BYTES:
                return err('too_large', 'This file is too large to open on the phone.')
            # `raw` (bytes) exists on every supported version; 19.5 removed
            # the base64 `datas` field.
            if 'raw' in att._fields:
                content = base64.b64encode(att.raw or b'').decode()
            else:
                datas = att.datas or b''
                content = datas.decode() if isinstance(datas, bytes) else datas
            return ok({
                'id': att.id, 'name': att.name, 'mimetype': att.mimetype,
                'size': att.file_size, 'content': content,
            })
        except (AccessError, MissingError, TypeError, ValueError):
            return err('access_denied', 'You do not have access to this file.')

    # ── write (Odoo's own rights decide) ────────────────────────────────────
    def _write(self, applicant_id, vals):
        a = self._applicant(applicant_id)
        if not a:
            return err('not_found', 'This application no longer exists.')
        try:
            with request.env.cr.savepoint():
                a.write(vals)
        except AccessError:
            return err('access_denied', 'You may not change this application.')
        except (UserError, ValidationError) as exc:
            return err('refused', str(exc.args[0] if exc.args else exc))
        return ok({'applicant': self._row(a)})

    @http.route('/kormi/api/v1/recruitment/move', type=JSON, auth='user', methods=['POST'])
    def move(self, applicant_id=None, stage_id=None, **kw):
        denied = self._denied()
        if denied:
            return denied
        try:
            a = self._applicant(applicant_id)
            if not a:
                return err('not_found', 'This application no longer exists.')
            stage = request.env['hr.recruitment.stage'].browse(int(stage_id or 0)).exists()
            if not stage or stage not in self._stages(a.job_id):
                return err('bad_stage', 'That stage does not belong to this job.')
            return self._write(a.id, {'stage_id': stage.id})
        except (AccessError, MissingError):
            return err('access_denied', 'You do not have access to this application.')

    @http.route('/kormi/api/v1/recruitment/priority', type=JSON, auth='user', methods=['POST'])
    def priority(self, applicant_id=None, priority=None, **kw):
        denied = self._denied()
        if denied:
            return denied
        if str(priority) not in ('0', '1', '2', '3'):
            return err('bad_priority', 'Evaluation is 0 to 3 stars.')
        try:
            return self._write(applicant_id, {'priority': str(priority)})
        except (AccessError, MissingError):
            return err('access_denied', 'You do not have access to this application.')

    @http.route('/kormi/api/v1/recruitment/note', type=JSON, auth='user', methods=['POST'])
    def note(self, applicant_id=None, body=None, **kw):
        denied = self._denied()
        if denied:
            return denied
        text = (body or '').strip()
        if not text:
            return err('empty', 'Write something first.')
        try:
            a = self._applicant(applicant_id)
            if not a:
                return err('not_found', 'This application no longer exists.')
            a.message_post(body=escape(text), message_type='comment', subtype_xmlid='mail.mt_note')
            return ok({'posted': True})
        except (AccessError, MissingError):
            return err('access_denied', 'You may not add notes to this application.')
        except UserError as exc:
            # Odoo refuses to post for a user without an e-mail address
            # ("configure the sender's email address"); say what to fix.
            if 'email' in str(exc).lower():
                return err('no_email', 'Your Odoo user has no e-mail address, so notes cannot be '
                                       'posted. Ask your administrator to add one.')
            return err('refused', str(exc.args[0] if exc.args else exc))
