# -*- coding: utf-8 -*-
"""The assistant doing things in Odoo — always as a proposal first.

The assistant never writes. It calls a propose_* tool; the tool matches
the names it was given to real records (department, job, manager, working
schedule, leave type…), works out what is missing or ambiguous, checks what
a person would check (balance, clashes, others off, an existing group), and
stores a `kormi.ai.action` with a preview. The assistant asks about what is
missing, and the app shows the preview with a Confirm button. Only Confirm
writes — with the person's own Odoo rights.

Portal managers may read everything their grant shows, but the only changes
they may confirm are a manual check-in and a time-off request, inside their
grant's scope; those two run through the same checks the portal API uses.
"""
import base64
import json
import logging
from datetime import date, datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.dotbd_kormi_hr.models._access_setup import ensure_access_rules

_logger = logging.getLogger(__name__)

OWN = "[('user_id', '=', user.id)]"
ACTION_ACCESS = [
    ('kormi.ai.action', 'kormi.ai.action own', 'base.group_user', 'crud', OWN),
    ('kormi.ai.action', 'kormi.ai.action portal own', 'base.group_portal', 'crud', OWN),
]
# What a portal manager may confirm (the rest they may only read about).
PORTAL_KINDS = {'check_in', 'time_off'}
KIND_LABELS = {
    'employee': 'New employee', 'time_off': 'Time off', 'allocation': 'Time off allocation',
    'leave_decision': 'Time off decision', 'public_holiday': 'Public holiday',
    'mandatory_day': 'Mandatory day', 'payslips': 'Payslips', 'check_in': 'Manual check-in',
    'expense': 'Expense', 'call': 'Call / meeting', 'approval_decision': 'Approval decision',
}


class NotReady(Exception):
    pass


def _d(value):
    try:
        return fields.Date.to_date(str(value)[:10]) if value else None
    except (TypeError, ValueError):
        return None


class KormiAiAction(models.Model):
    _name = 'kormi.ai.action'
    _description = 'kormiDotHRM AI Proposed Action'
    _order = 'id desc'

    user_id = fields.Many2one('res.users', required=True, index=True, ondelete='cascade',
                              default=lambda self: self.env.user)
    conversation_id = fields.Many2one('kormi.ai.conversation', ondelete='set null')
    kind = fields.Selection([(k, v) for k, v in KIND_LABELS.items()], required=True)
    state = fields.Selection([('draft', 'Waiting for details'), ('ready', 'Ready to confirm'),
                              ('done', 'Done'), ('cancelled', 'Cancelled'),
                              ('failed', 'Failed')], default='draft', index=True)
    payload = fields.Text(default='{}')     # resolved values, ready to write
    preview = fields.Text(default='[]')     # [[label, value]] for the card
    missing = fields.Text(default='[]')
    choices = fields.Text(default='[]')     # [{field, options}]
    warnings = fields.Text(default='[]')
    result = fields.Text()
    attachment_ids = fields.Many2many('ir.attachment', string='Files')

    def _register_hook(self):
        super()._register_hook()
        ensure_access_rules(self.env, ACTION_ACCESS)

    def _card(self):
        self.ensure_one()
        return {
            'id': self.id, 'kind': self.kind, 'title': KIND_LABELS.get(self.kind, self.kind),
            'state': self.state, 'preview': json.loads(self.preview or '[]'),
            'missing': json.loads(self.missing or '[]'),
            'choices': json.loads(self.choices or '[]'),
            'warnings': json.loads(self.warnings or '[]'),
            'result': json.loads(self.result) if self.result else None,
        }


class KormiAiActions(models.AbstractModel):
    """Builds proposals (propose) and carries them out (confirm)."""
    _name = 'kormi.ai.actions'
    _description = 'kormiDotHRM AI Actions'

    # ── helpers ─────────────────────────────────────────────────────────────
    def _portal(self):
        return not self.env.user._is_internal()

    def _grant(self):
        return self.env['kormi.access.grant'].sudo()._resolve_for_user(self.env.uid)

    def _find(self, model, name, label, extra=None, missing=None, choices=None, required=False,
              field='name', sudo=False):
        """One record by (part of) its name, or note it as missing / ambiguous."""
        if not name:
            if required and missing is not None:
                missing.append(label)
            return None
        if model not in self.env:
            return None
        Model = self.env[model].sudo() if sudo else self.env[model]
        domain = list(extra or [])
        try:
            found = Model.search(domain + [(field, '=ilike', str(name).strip())], limit=2)
            if len(found) != 1:
                found = Model.search(domain + [(field, 'ilike', str(name).strip())], limit=6)
        except AccessError:
            found = Model.browse()
        if len(found) == 1:
            return found
        if not found:
            if missing is not None:
                missing.append('%s ("%s" not found)' % (label, name))
            return None
        if choices is not None:
            choices.append({'field': label, 'options': found.mapped('display_name')})
        return None

    def _employee(self, name, missing, choices, label='Employee'):
        """An employee the person may act on: internal — Odoo's own rights;
        portal — only themselves (an external manager reads their whole scope
        but writes nothing for anyone else)."""
        if self._portal():
            grant = self._grant()
            own = grant.employee_id.sudo() if grant else self.env['hr.employee']
            if not own:
                missing.append('%s (this account has no employee)' % label)
                return None
            wanted = (name or '').strip().lower()
            if wanted and wanted not in own.name.lower() and wanted not in ('me', 'myself', 'i'):
                missing.append('%s: this account can only do this for %s, not for others '
                               '(tell the person)' % (label, own.name))
                return None
            return own
        return self._find('hr.employee', name, label, [('company_id', 'in', self.env.companies.ids)],
                          missing, choices, True)

    def _save(self, kind, action_id, payload, preview, missing, choices, warnings,
              files=None, conversation=None):
        Action = self.env['kormi.ai.action'].sudo()
        action = Action.browse(int(action_id or 0)).exists()
        if not action or action.user_id != self.env.user or action.state in ('done', 'cancelled'):
            action = Action.create({'user_id': self.env.uid, 'kind': kind,
                                    'conversation_id': conversation.id if conversation else False})
        vals = {'kind': kind, 'payload': json.dumps(payload, default=str),
                'preview': json.dumps([[k, str(v)] for k, v in preview if v not in (None, '', False)],
                                      ensure_ascii=False),
                'missing': json.dumps(missing, ensure_ascii=False),
                'choices': json.dumps(choices, ensure_ascii=False),
                'warnings': json.dumps(warnings, ensure_ascii=False),
                'state': 'ready' if not missing and not choices else 'draft'}
        if files:
            attachments = self.env['ir.attachment'].sudo().browse(
                [int(f) for f in files]).exists().filtered(
                lambda a: a.create_uid == self.env.user)
            vals['attachment_ids'] = [(6, 0, attachments.ids)]
        action.write(vals)
        return action

    def _answer(self, action, note=None):
        card = action._card()
        reply = {'action_id': action.id, 'ready': action.state == 'ready',
                 'preview': card['preview'], 'missing': card['missing'],
                 'choices': card['choices'], 'warnings': card['warnings']}
        if self._portal() and action.kind not in PORTAL_KINDS:
            reply['note'] = ('This account may only view this. Tell the person they can read '
                             'it but an HR officer must make the change.')
        elif action.state == 'ready':
            reply['note'] = ('Show the preview and warnings, then tell the person to press '
                             'Confirm on the card. Do not say it is done.')
        else:
            reply['note'] = ('Ask the person for the missing details / to choose, then call '
                             'this tool again with action_id=%d.' % action.id)
        if note:
            reply['note'] += ' ' + note
        return reply

    def _local_dt(self, day, clock, tz_name=None):
        tz = pytz.timezone(tz_name or self.env.user.tz or self.env.company.partner_id.tz or 'UTC')
        return tz.localize(datetime.combine(day, clock)).astimezone(pytz.utc).replace(tzinfo=None)

    # ── proposals ───────────────────────────────────────────────────────────
    @api.model
    def propose(self, kind, args, conversation=None):
        method = getattr(self, '_propose_' + kind, None)
        if not method:
            return {'error': 'Unknown action %s.' % kind}
        if self._portal() and kind not in PORTAL_KINDS:
            return {'ready': False, 'note': 'This account may only view this. Tell the person '
                    'they can read it, but an HR officer must make the change.'}
        args = dict(args or {})
        action_id = args.pop('action_id', None)
        files = args.pop('file_ids', None) or []
        try:
            payload, preview, missing, choices, warnings = method(**args)
        except TypeError as exc:
            return {'error': 'Bad arguments: %s' % exc}
        except AccessError as exc:
            return {'error': 'No access: %s' % (exc.args[0] if exc.args else '')}
        action = self._save(kind, action_id, payload, preview, missing, choices, warnings,
                            files, conversation)
        return self._answer(action)

    def _propose_employee(self, name='', job_position='', job_title='', department='',
                          manager='', coach='', working_schedule='', work_email='',
                          work_phone='', mobile='', private_email='', private_phone='',
                          emergency_contact='', emergency_phone='', birthday='', gender='',
                          address='', identification_id='', notes=''):
        missing, choices, warnings = [], [], []
        if not name:
            missing.append('Full name')
        company = [('company_id', 'in', [False] + self.env.companies.ids)]
        dept = self._find('hr.department', department, 'Department', company, missing, choices)
        job = self._find('hr.job', job_position, 'Job position', company, missing, choices)
        boss = self._find('hr.employee', manager, 'Manager', company, missing, choices)
        coach_rec = self._find('hr.employee', coach, 'Coach', company, missing, choices)
        calendar = self._find('resource.calendar', working_schedule, 'Working schedule',
                              company, missing, choices, sudo=True)
        if not working_schedule:
            calendar = self.env.company.sudo().resource_calendar_id
            warnings.append('Working schedule not given: the company default "%s" will be used.'
                            % calendar.display_name)
        if not job and not job_position and not job_title:
            warnings.append('No job position given — it can be added later.')
        if not (emergency_contact and emergency_phone):
            warnings.append('Emergency contact missing — it can be added later.')
        if work_email and self.env['hr.employee'].search_count([('work_email', '=ilike', work_email)]):
            warnings.append('Another employee already uses %s.' % work_email)
        if name and self.env['hr.employee'].search_count([('name', '=ilike', name)]):
            warnings.append('An employee named %s already exists.' % name)
        E = self.env['hr.employee']
        vals = {'name': name, 'work_email': work_email or False, 'mobile_phone': mobile or False,
                'work_phone': work_phone or False, 'job_title': job_title or (job.name if job else False),
                'department_id': dept.id if dept else False, 'job_id': job.id if job else False,
                'parent_id': boss.id if boss else False, 'coach_id': coach_rec.id if coach_rec else False,
                'resource_calendar_id': calendar.id if calendar else False}
        private = {'private_email': private_email, 'private_phone': private_phone,
                   'emergency_contact': emergency_contact, 'emergency_phone': emergency_phone,
                   'identification_id': identification_id, 'private_street': address}
        vals.update({k: v for k, v in private.items() if v and k in E._fields})
        born = _d(birthday)
        if born and 'birthday' in E._fields:
            vals['birthday'] = str(born)
        gender_field = next((f for f in ('sex', 'gender') if f in E._fields), None)
        if gender_field and gender:
            g = str(gender).lower()
            vals[gender_field] = 'male' if g.startswith(('m', 'পু')) else \
                'female' if g.startswith(('f', 'ম', 'w')) else 'other'
        preview = [('Name', name), ('Job position', job.display_name if job else job_title),
                   ('Department', dept.display_name if dept else ''),
                   ('Manager', boss.display_name if boss else ''),
                   ('Working schedule', calendar.display_name if calendar else ''),
                   ('Work email', work_email), ('Mobile', mobile), ('Private phone', private_phone),
                   ('Emergency contact', ' '.join(p for p in (emergency_contact, emergency_phone) if p)),
                   ('Birthday', born), ('Gender', gender)]
        return vals, preview, missing, choices, warnings

    def _type_field(self):
        """(field on hr.leave / allocation, its model): Odoo 20 moved time off
        types onto work entry types."""
        if 'holiday_status_id' in self.env['hr.leave']._fields:
            return 'holiday_status_id', 'hr.leave.type'
        return 'work_entry_type_id', 'hr.work.entry.type'

    def _leave_type(self, name, missing, choices):
        field, model = self._type_field()
        domain = []
        if 'company_id' in self.env[model]._fields:
            domain.append(('company_id', 'in', [False] + self.env.companies.ids))
        if 'time_off_selectable' in self.env[model]._fields:        # Odoo 20
            domain.append(('time_off_selectable', '=', True))
        return self._find(model, name, 'Time off type', domain,
                          missing, choices, True, sudo=self._portal())

    def _propose_time_off(self, employee='', leave_type='', date_from='', date_to='', reason=''):
        missing, choices, warnings = [], [], []
        emp = self._employee(employee, missing, choices)
        ltype = self._leave_type(leave_type, missing, choices)
        start, end = _d(date_from), _d(date_to) or _d(date_from)
        if not start:
            missing.append('Start date')
        if start and end and end < start:
            start, end = end, start
        payload = {'employee_id': emp.id if emp else None, 'type_id': ltype.id if ltype else None,
                   'date_from': str(start) if start else None, 'date_to': str(end) if end else None,
                   'name': reason}
        if emp and ltype:
            try:
                from odoo.addons.dotbd_kormi_hr.controllers import leave_stats
                for card in leave_stats.balance_cards(self.env, emp.sudo()):
                    if card.get('name') == ltype.name and 'available' in card:
                        days = (end - start).days + 1 if start and end else 0
                        if card['available'] is not None and card['available'] < days:
                            warnings.append('Only %s days of %s left (%d asked). Ask whether to '
                                            'add an allocation first.' % (card['available'], ltype.name, days))
            except Exception:
                pass
            requires = getattr(ltype.sudo(), 'requires_allocation', 'no')
            type_field = self._type_field()[0]
            if requires in ('yes', True) and not self.env['hr.leave.allocation'].sudo().search_count(
                    [('employee_id', '=', emp.id), (type_field, '=', ltype.id),
                     ('state', '=', 'validate')]):
                warnings.append('%s has no allocation of %s. Ask whether to create one '
                                '(propose_allocation) or use another type.' % (emp.name, ltype.name))
        if emp and start and end:
            Leave = self.env['hr.leave'].sudo()
            clash = Leave.search([('employee_id', '=', emp.id), ('state', 'not in', ['cancel', 'refuse']),
                                  ('request_date_from', '<=', end), ('request_date_to', '>=', start)])
            if clash:
                warnings.append('%s already has time off then: %s.' % (
                    emp.name, ', '.join(clash.mapped('display_name')[:3])))
            if emp.department_id:
                others = Leave.search([('employee_id', '!=', emp.id), ('state', 'in', ['confirm', 'validate1', 'validate']),
                                       ('employee_id.department_id', '=', emp.department_id.id),
                                       ('request_date_from', '<=', end), ('request_date_to', '>=', start)])
                if others:
                    warnings.append('Also off from %s then: %s.' % (
                        emp.department_id.name, ', '.join(others.mapped('employee_id.name')[:5])))
        preview = [('Employee', emp.name if emp else employee), ('Type', ltype.name if ltype else leave_type),
                   ('From', start), ('To', end), ('Reason', reason)]
        return payload, preview, missing, choices, warnings

    def _propose_allocation(self, employee='', leave_type='', days=0, accrual_plan='', reason=''):
        missing, choices, warnings = [], [], []
        emp = self._employee(employee, missing, choices)
        ltype = self._leave_type(leave_type, missing, choices)
        plan = self._find('hr.leave.accrual.plan', accrual_plan, 'Accrual plan', None,
                          missing, choices) if accrual_plan else None
        try:
            days = float(days or 0)
        except (TypeError, ValueError):
            days = 0
        if not plan and not days:
            missing.append('Number of days (or an accrual plan)')
        payload = {'employee_id': emp.id if emp else None, 'type_id': ltype.id if ltype else None,
                   'number_of_days': days, 'accrual_plan_id': plan.id if plan else None, 'name': reason}
        preview = [('Employee', emp.name if emp else employee), ('Type', ltype.name if ltype else leave_type),
                   ('Days', days or ''), ('Accrual plan', plan.name if plan else ''), ('Reason', reason)]
        return payload, preview, missing, choices, warnings

    def _propose_leave_decision(self, employee='', date='', decision='approve', reason=''):
        missing, choices, warnings = [], [], []
        if decision not in ('approve', 'refuse'):
            missing.append('Approve or refuse')
        emp = self._employee(employee, missing, choices)
        leaves = self.env['hr.leave']
        if emp:
            domain = [('employee_id', '=', emp.id), ('state', 'in', ['confirm', 'validate1'])]
            day = _d(date)
            if day:
                domain += [('request_date_from', '<=', day), ('request_date_to', '>=', day)]
            leaves = self.env['hr.leave'].search(domain, limit=5)
            if not leaves:
                missing.append('A waiting time off request of %s%s' % (emp.name, ' on %s' % day if day else ''))
            elif len(leaves) > 1:
                choices.append({'field': 'Which request', 'options': leaves.mapped('display_name')})
        payload = {'leave_id': leaves.id if len(leaves) == 1 else None, 'decision': decision,
                   'reason': reason}
        preview = [('Request', leaves.display_name if len(leaves) == 1 else ''),
                   ('Decision', 'Approve' if decision == 'approve' else 'Refuse'), ('Reason', reason)]
        return payload, preview, missing, choices, warnings

    def _schedules(self, working_schedule, missing, choices):
        if not working_schedule or str(working_schedule).strip().lower() in ('all', 'everyone', 'সবাই', 'সকল'):
            return None, 'All working schedules'
        cal = self._find('resource.calendar', working_schedule, 'Working schedule',
                         [('company_id', 'in', [False] + self.env.companies.ids)], missing, choices,
                         sudo=True)
        return cal, cal.display_name if cal else working_schedule

    def _propose_public_holiday(self, name='', date_from='', date_to='', working_schedule=''):
        missing, choices, warnings = [], [], []
        start, end = _d(date_from), _d(date_to) or _d(date_from)
        if not name:
            missing.append('Holiday name')
        if not start:
            missing.append('Date with the year')
        if not working_schedule:
            missing.append('For all working schedules or one? (ask)')
        cal, cal_label = self._schedules(working_schedule, missing, choices)
        if start and start < fields.Date.today() - timedelta(days=31):
            warnings.append('That date is in the past — check the year.')
        if start:
            same = self.env['resource.calendar.leaves'].sudo().search_count([
                ('resource_id', '=', False), ('date_from', '<=', self._local_dt(end, time.max)),
                ('date_to', '>=', self._local_dt(start, time.min))])
            if same:
                warnings.append('A public holiday already exists on those dates.')
        payload = {'name': name, 'date_from': str(start) if start else None,
                   'date_to': str(end) if end else None, 'calendar_id': cal.id if cal else False}
        preview = [('Holiday', name), ('From', start), ('To', end), ('For', cal_label)]
        return payload, preview, missing, choices, warnings

    def _propose_mandatory_day(self, name='', date_from='', date_to='', working_schedule='',
                               departments=None):
        missing, choices, warnings = [], [], []
        if 'hr.leave.mandatory.day' not in self.env:
            return {}, [], ['Mandatory days are not available on this Odoo'], [], []
        start, end = _d(date_from), _d(date_to) or _d(date_from)
        if not name:
            missing.append('Name')
        if not start:
            missing.append('Date with the year')
        cal, cal_label = self._schedules(working_schedule, missing, choices)
        depts = self.env['hr.department']
        for dname in departments or []:
            d = self._find('hr.department', dname, 'Department', None, missing, choices)
            depts |= d or depts.browse()
        payload = {'name': name, 'start_date': str(start) if start else None,
                   'end_date': str(end) if end else None,
                   'resource_calendar_id': cal.id if cal else False, 'department_ids': depts.ids}
        preview = [('Mandatory day', name), ('From', start), ('To', end), ('Schedule', cal_label),
                   ('Departments', ', '.join(depts.mapped('name')) or 'All')]
        return payload, preview, missing, choices, warnings

    def _propose_payslips(self, month='', employees=None, department=''):
        """Dot BD payroll: a full preview first — generated in a throwaway
        transaction and rolled back — then Confirm generates for real."""
        missing, choices, warnings = [], [], []
        if 'dotbd.payslip.generator.wizard' not in self.env:
            return {}, [], ['Generating payslips from the assistant needs Dot BD payroll'], [], []
        try:
            first = datetime.strptime(str(month)[:7], '%Y-%m').date()
        except ValueError:
            first = None
            missing.append('Month (YYYY-MM)')
        emps = self.env['hr.employee']
        for n in employees or []:
            e = self._employee(n, missing, choices)
            emps |= e or emps.browse()
        dept = self._find('hr.department', department, 'Department', None, missing, choices) \
            if department else None
        payload = {'month': first.month if first else None, 'year': first.year if first else None,
                   'employee_ids': emps.ids, 'department_id': dept.id if dept else False}
        preview = [('Month', first.strftime('%B %Y') if first else month),
                   ('For', ', '.join(emps.mapped('name')) or (dept.name if dept else 'Everyone with an active salary'))]
        if first and not missing and not choices:
            detail = self._payslip_preview(payload)
            if 'error' in detail:
                warnings.append(detail['error'])
            else:
                preview += [('Payslips', detail['count']), ('Total gross', detail['gross']),
                            ('Total deductions', detail['deductions']), ('Total net', detail['net'])]
                preview += [('· ' + r['employee'], 'net %s (gross %s, deductions %s)' % (
                    r['net'], r['gross'], r['deductions'])) for r in detail['rows'][:25]]
                warnings += detail['warnings']
        return payload, preview, missing, choices, warnings

    def _payslip_preview(self, payload):
        class _Preview(Exception):
            pass
        try:
            with self.env.cr.savepoint():
                wizard = self.env['dotbd.payslip.generator.wizard'].create({
                    'month': str(payload['month']), 'year': payload['year'],
                    'employee_ids': [(6, 0, payload['employee_ids'])],
                    'department_id': payload['department_id'] or False})
                wizard.action_generate()
                batch = self.env['dotbd.payslip.batch'].search([], order='id desc', limit=1)
                slips = batch.payslip_ids
                rows = [{'employee': s.employee_id.name, 'gross': round(s.gross_amount, 2),
                         'deductions': round(s.total_deductions, 2), 'net': round(s.net_amount, 2)}
                        for s in slips]
                existing = self.env['dotbd.payslip'].search_count([
                    ('date_from', '=', batch.date_from), ('employee_id', 'in', slips.employee_id.ids),
                    ('batch_id', '!=', batch.id)])
                data = {'count': len(rows), 'rows': rows,
                        'gross': round(sum(r['gross'] for r in rows), 2),
                        'deductions': round(sum(r['deductions'] for r in rows), 2),
                        'net': round(sum(r['net'] for r in rows), 2),
                        'warnings': ['%d of them already have a payslip for this month.' % existing]
                        if existing else []}
                raise _Preview(data)
        except _Preview as done:
            self.env.invalidate_all()
            return done.args[0]
        except (UserError, ValidationError, AccessError) as exc:
            self.env.invalidate_all()
            return {'error': str(exc.args[0] if exc.args else exc)[:200]}

    def _propose_check_in(self, employee='', check_in='', check_out='', note='', action=''):
        missing, choices, warnings = [], [], []
        emp = self._employee(employee, missing, choices)
        tz = (emp.sudo().tz if emp else None) or self.env.user.tz or 'UTC'

        def parse(value):
            if not value:
                return None
            text = str(value).strip().replace('T', ' ')
            for fmt in ('%Y-%m-%d %H:%M', '%Y-%m-%d %H:%M:%S', '%H:%M'):
                try:
                    parsed = datetime.strptime(text[:len(datetime.now().strftime(fmt))], fmt)
                    if fmt == '%H:%M':
                        parsed = datetime.combine(fields.Date.context_today(self), parsed.time())
                    return pytz.timezone(tz).localize(parsed).astimezone(pytz.utc).replace(tzinfo=None)
                except ValueError:
                    continue
            return None
        local = (lambda v: pytz.utc.localize(v).astimezone(pytz.timezone(tz)).strftime('%d %b %H:%M')
                 if v else '')
        Att = self.env['hr.attendance'].sudo()
        # "Check me out" is never a new check-in: close the open attendance,
        # or — when Odoo's automatic check-out already closed today's — offer
        # to correct that record's check-out time.
        if action == 'check_out' or (check_out and not check_in):
            end = parse(check_out) or fields.Datetime.now()
            if check_out and not parse(check_out):
                missing.append('Check-out time (HH:MM)')
            target, mode = Att, None
            if emp:
                target = Att.search([('employee_id', '=', emp.id), ('check_out', '=', False)],
                                    order='check_in desc', limit=1)
                mode = 'close' if target else None
                if not target:
                    last = Att.search([('employee_id', '=', emp.id)], order='check_in desc', limit=1)
                    auto = last and 'out_mode' in last._fields and last.out_mode == 'auto_check_out'
                    if auto and last.check_in.date() >= (end - timedelta(days=1)).date():
                        target, mode = last, 'correct'
                        warnings.append(
                            'Not checked in now: Odoo\'s automatic check-out closed the %s check-in '
                            'at %s (more than the scheduled hours plus the tolerance). Confirm to '
                            'set its check-out to %s instead.' % (
                                local(last.check_in), local(last.check_out), local(end)))
                    else:
                        missing.append('%s is not checked in, so there is nothing to check out '
                                       '(tell the person; do not check them in)' % emp.name)
            if target and end <= target.check_in:
                missing.append('Check-out must be after the check-in at %s' % local(target.check_in))
            payload = {'employee_id': emp.id if emp else None, 'mode': mode,
                       'attendance_id': target.id if target else None,
                       'check_out': str(end), 'note': note}
            preview = [('Employee', emp.name if emp else employee),
                       ('Checked in', local(target.check_in) if target else ''),
                       ('Check out', local(end)),
                       ('Note', note or 'From the HR assistant')]
            return payload, preview, missing, choices, warnings

        start = parse(check_in) or (fields.Datetime.now() if not check_in else None)
        end = parse(check_out)
        if check_in and not start:
            missing.append('Check-in time (HH:MM)')
        if emp and not end:
            open_att = Att.search([('employee_id', '=', emp.id), ('check_out', '=', False)],
                                  limit=1)
            if open_att:
                missing.append('%s is already checked in since %s — check out first' % (
                    emp.name, local(open_att.check_in)))
        payload = {'employee_id': emp.id if emp else None, 'check_in': str(start) if start else None,
                   'check_out': str(end) if end else None, 'note': note}
        preview = [('Employee', emp.name if emp else employee), ('Check in', local(start)),
                   ('Check out', local(end)), ('Note', note or 'Added from the HR assistant')]
        return payload, preview, missing, choices, warnings

    def _propose_expense(self, employee='', category='', amount=0, date='', description='',
                         paid_by='employee', new_category=False):
        missing, choices, warnings = [], [], []
        if 'hr.expense' not in self.env:
            return {}, [], ['Expenses is not installed'], [], []
        emp = self._employee(employee, missing, choices) if employee else self.env.user.employee_id
        if not emp:
            missing.append('Employee')
        Product = self.env['product.product']
        expensable = [('can_be_expensed', '=', True),
                      ('company_id', 'in', [False] + self.env.companies.ids)]
        admin = (self.env.user.has_group('hr_expense.group_hr_expense_manager')
                 or self.env.user.has_group('base.group_system'))
        cat, create_name = None, None
        if category and new_category:
            if not admin:
                missing.append('Category: only expense administrators can add a new one — '
                               'choose an existing category')
            else:
                cat = Product.search(expensable + [('name', '=ilike', category)], limit=1) or None
                create_name = None if cat else category.strip()
                if create_name:
                    warnings.append('A new expense category "%s" will be created.' % create_name)
        else:
            cat_missing = []
            cat = self._find('product.product', category, 'Category', expensable,
                             cat_missing, choices, False)
            if not cat and not any(c['field'] == 'Category' for c in choices):
                # Suggest: the closest names first, else the most used.
                import difflib
                pool = Product.search(expensable, order='name')
                names = list(dict.fromkeys(pool.mapped('name')))
                close = difflib.get_close_matches(category or '', names, n=6, cutoff=0.3) \
                    if category else []
                options = close or names[:8]
                if options:
                    choices.append({'field': 'Category', 'options': options})
                if category:
                    missing.append('Category ("%s" not found — pick one of the suggestions%s)' % (
                        category, ', or say "create a new category %s"' % category
                        if admin else ''))
                elif not options:
                    missing.append('Category (none exist yet%s)' % (
                        ' — say "create a new category …"' if admin else
                        ' — ask an expense administrator to add them'))
                else:
                    missing.append('Category')
        try:
            amount = float(str(amount).replace(',', '')) if amount else 0
        except ValueError:
            amount = 0
        if not amount:
            missing.append('Amount')
        day = _d(date) or fields.Date.today()
        payload = {'employee_id': emp.id if emp else None, 'product_id': cat.id if cat else None,
                   'new_category': create_name,
                   'total_amount_currency': amount, 'date': str(day),
                   'name': description or (cat.name if cat else ''),
                   'payment_mode': 'company_account' if str(paid_by).startswith('comp') else 'own_account'}
        preview = [('Employee', emp.name if emp else employee),
                   ('Category', cat.display_name if cat else (create_name and '%s (new)' % create_name)
                    or category),
                   ('Amount', amount or ''), ('Date', day), ('Description', description),
                   ('Paid by', 'Company' if payload['payment_mode'] == 'company_account' else 'Employee')]
        return payload, preview, missing, choices, warnings

    def _propose_call(self, people=None, department='', video=True, meeting_name=''):
        """A call with people, or a meeting with a whole department. Checks
        the people exist (and can be reached in Kormi Chat) and whether a
        group with exactly them is already there."""
        missing, choices, warnings = [], [], []
        if 'discuss.channel' not in self.env:
            return {}, [], ['Chat is not available'], [], []
        partners = self.env['res.partner']
        names = []
        for n in people or []:
            e = self._employee(n, missing, choices)
            if e and e.sudo().user_id:
                partners |= e.sudo().user_id.partner_id
                names.append(e.name)
            elif e:
                warnings.append('%s has no Odoo user, so cannot be called.' % e.name)
        dept = self._find('hr.department', department, 'Department', None, missing, choices) \
            if department else None
        if dept:
            members = self.env['hr.employee'].sudo().search([('department_id', '=', dept.id),
                                                             ('user_id', '!=', False)])
            partners |= members.user_id.partner_id
            names += members.mapped('name')
        partners -= self.env.user.partner_id
        if not partners and not missing and not choices:
            missing.append('Who to call')
        existing = None
        if len(partners) > 1:
            Channel = self.env['discuss.channel'].sudo()
            wanted = set((partners | self.env.user.partner_id).ids)
            for ch in Channel.search([('channel_type', '=', 'group'),
                                      ('channel_member_ids.partner_id', '=', self.env.user.partner_id.id)],
                                     limit=200):
                if set(ch.channel_member_ids.partner_id.ids) == wanted:
                    existing = ch
                    break
            if existing:
                warnings.append('A group with exactly these people already exists: "%s" — the call '
                                'starts there.' % existing.name)
            else:
                warnings.append('A new meeting will be created for these %d people.' % len(partners))
        payload = {'partner_ids': partners.ids, 'video': bool(video),
                   'channel_id': existing.id if existing else None,
                   'name': meeting_name or (dept.name if dept else ', '.join(names[:3]))}
        preview = [('With', ', '.join(names[:12]) + (' …' if len(names) > 12 else '')),
                   ('Video', 'Yes' if video else 'Voice only'),
                   ('Where', existing.name if existing else ('New meeting' if len(partners) > 1 else 'Direct call'))]
        return payload, preview, missing, choices, warnings

    def _propose_approval_decision(self, request='', decision='approve', reason=''):
        missing, choices, warnings = [], [], []
        if 'approval.request' not in self.env:
            return {}, [], ['Approvals (Enterprise) is not installed'], [], []
        req = self._find('approval.request', request, 'Request',
                         [('approver_ids.user_id', '=', self.env.uid), ('request_status', '=', 'pending')],
                         missing, choices, True)
        payload = {'request_id': req.id if req else None, 'decision': decision, 'reason': reason}
        preview = [('Request', req.display_name if req else request),
                   ('Decision', 'Approve' if decision == 'approve' else 'Refuse'), ('Reason', reason)]
        return payload, preview, missing, choices, warnings

    # ── confirm ─────────────────────────────────────────────────────────────
    @api.model
    def confirm(self, action_id):
        action = self.env['kormi.ai.action'].sudo().browse(int(action_id or 0)).exists()
        if not action or action.user_id != self.env.user:
            raise UserError('This proposal is not yours or no longer exists.')
        if action.state != 'ready':
            raise UserError('Some details are still missing — answer the assistant first.')
        if self._portal() and action.kind not in PORTAL_KINDS:
            raise AccessError('Your account can view this but not change it.')
        payload = json.loads(action.payload or '{}')
        try:
            with self.env.cr.savepoint():
                result = getattr(self, '_do_' + action.kind)(payload, action)
        except (UserError, ValidationError, AccessError) as exc:
            message = str(exc.args[0] if exc.args else exc)[:300]
            action.write({'state': 'failed', 'result': json.dumps({'message': message})})
            return {'ok': False, 'message': message, 'card': action._card()}
        action.write({'state': 'done', 'result': json.dumps(result, default=str)})
        if action.conversation_id:
            action.conversation_id._add('assistant', '✓ ' + result.get('message', 'Done.'))
        return {'ok': True, 'message': result.get('message', 'Done.'),
                'open': result.get('open'), 'card': action._card()}

    @api.model
    def cancel(self, action_id):
        action = self.env['kormi.ai.action'].sudo().browse(int(action_id or 0)).exists()
        if action and action.user_id == self.env.user and action.state in ('draft', 'ready'):
            action.state = 'cancelled'
        return {'ok': True}

    def _do_employee(self, p, action):
        employee = self.env['hr.employee'].create({k: v for k, v in p.items() if v not in (None,)})
        for att in action.attachment_ids:
            att.sudo().write({'res_model': 'hr.employee', 'res_id': employee.id})
            if (att.mimetype or '').startswith('image/') and not employee.image_1920 \
                    and 'photo' in (att.name or '').lower():
                employee.image_1920 = att.datas
        return {'message': 'Employee %s created.' % employee.name,
                'record': {'model': 'hr.employee', 'id': employee.id}}

    def _do_time_off(self, p, action):
        vals = {'employee_id': p['employee_id'], self._type_field()[0]: p['type_id'],
                'request_date_from': p['date_from'], 'request_date_to': p['date_to'],
                'name': p.get('name') or False}
        Leave = self.env['hr.leave']
        if self._portal():
            grant = self._grant()
            if not grant or not grant.can_request_leave:
                raise AccessError('Your grant does not allow time off requests.')
            if p['employee_id'] != grant.employee_id.id:
                raise AccessError('You can request time off only for yourself.')
            Leave = Leave.sudo()
        leave = Leave.with_context(leave_skip_state_check=True).create(vals)
        return {'message': 'Time off requested for %s (%s – %s).' % (
            leave.sudo().employee_id.name, p['date_from'], p['date_to']),
            'record': {'model': 'hr.leave', 'id': leave.id}}

    def _do_allocation(self, p, action):
        Alloc = self.env['hr.leave.allocation']
        vals = {'employee_id': p['employee_id'], self._type_field()[0]: p['type_id'],
                'number_of_days': p.get('number_of_days') or 0, 'name': p.get('name') or False}
        if p.get('accrual_plan_id'):
            vals['accrual_plan_id'] = p['accrual_plan_id']
            if 'allocation_type' in Alloc._fields:
                vals['allocation_type'] = 'accrual'
        allocation = Alloc.create(vals)
        for method in ('action_approve', 'action_validate'):
            if allocation.state in ('confirm', 'validate1') and hasattr(allocation, method):
                try:
                    getattr(allocation, method)()
                except UserError:
                    break
        return {'message': 'Allocation created for %s (%s).' % (
            allocation.employee_id.name, allocation.state),
            'record': {'model': 'hr.leave.allocation', 'id': allocation.id}}

    def _do_leave_decision(self, p, action):
        leave = self.env['hr.leave'].browse(p['leave_id'])
        if p['decision'] == 'refuse':
            leave.action_refuse()
        elif leave.state == 'validate1' and hasattr(leave, 'action_validate'):
            leave.action_validate()
        else:
            leave.action_approve()
        return {'message': 'Time off %s for %s.' % (
            'refused' if p['decision'] == 'refuse' else 'approved', leave.sudo().employee_id.name)}

    def _do_public_holiday(self, p, action):
        start, end = _d(p['date_from']), _d(p['date_to'])
        holiday = self.env['resource.calendar.leaves'].create({
            'name': p['name'], 'calendar_id': p.get('calendar_id') or False,
            'date_from': self._local_dt(start, time.min),
            'date_to': self._local_dt(end, time(23, 59, 59)),
            'company_id': self.env.company.id})
        return {'message': 'Public holiday "%s" added.' % holiday.name}

    def _do_mandatory_day(self, p, action):
        day = self.env['hr.leave.mandatory.day'].create({
            'name': p['name'], 'start_date': p['start_date'], 'end_date': p['end_date'],
            'resource_calendar_id': p.get('resource_calendar_id') or False,
            'department_ids': [(6, 0, p.get('department_ids') or [])]})
        return {'message': 'Mandatory day "%s" added.' % day.name}

    def _do_payslips(self, p, action):
        wizard = self.env['dotbd.payslip.generator.wizard'].create({
            'month': str(p['month']), 'year': p['year'],
            'employee_ids': [(6, 0, p.get('employee_ids') or [])],
            'department_id': p.get('department_id') or False})
        wizard.action_generate()
        batch = self.env['dotbd.payslip.batch'].search([], order='id desc', limit=1)
        return {'message': 'Payslips generated: %d in batch "%s" (drafts).' % (
            len(batch.payslip_ids), batch.name)}

    def _do_check_in(self, p, action):
        Att = self.env['hr.attendance']
        if self._portal():
            grant = self._grant()
            if not grant or not grant.can_checkin_mobile:
                raise AccessError('Your grant does not allow mobile check-ins.')
            if p['employee_id'] != grant.employee_id.id:
                raise AccessError('You can check in only yourself.')
            Att = Att.sudo()
        if p.get('mode') in ('close', 'correct'):
            attendance = Att.browse(p['attendance_id']).exists()
            if not attendance or attendance.employee_id.id != p['employee_id']:
                raise UserError('That attendance is no longer there.')
            if p['mode'] == 'close' and attendance.check_out:
                raise UserError('Already checked out.')
            vals = {'check_out': p['check_out']}
            if 'out_mode' in attendance._fields:
                vals['out_mode'] = 'manual'
            attendance.write(vals)
            emp = attendance.sudo().employee_id
            self.env['kormi.audit.log'].sudo()._record(
                'attendance.manual', outcome='applied', employee=emp, record=attendance.sudo(),
                note='Check-out %s by %s via the HR assistant. %s' % (
                    'corrected' if p['mode'] == 'correct' else 'recorded', self.env.user.name,
                    p.get('note') or ''))
            return {'message': 'Checked out %s.' % emp.name}
        vals = {'employee_id': p['employee_id'], 'check_in': p['check_in']}
        if p.get('check_out'):
            vals['check_out'] = p['check_out']
        attendance = Att.create(vals)
        emp = attendance.sudo().employee_id
        self.env['kormi.audit.log'].sudo()._record(
            'attendance.manual', outcome='applied', employee=emp, record=attendance.sudo(),
            note='By %s via the HR assistant. %s' % (self.env.user.name, p.get('note') or ''))
        return {'message': 'Checked in %s.' % emp.name}

    def _do_expense(self, p, action):
        p = dict(p)
        new_category = p.pop('new_category', None)
        if new_category:
            user = self.env.user
            if not (user.has_group('hr_expense.group_hr_expense_manager')
                    or user.has_group('base.group_system')):
                raise AccessError('Only expense administrators can add a category.')
            p['product_id'] = self.env['product.template'].sudo().create({
                'name': new_category, 'can_be_expensed': True, 'type': 'service',
                'purchase_ok': True, 'sale_ok': False}).product_variant_id.id
        expense = self.env['hr.expense'].create(p)
        if action.attachment_ids:
            action.attachment_ids.sudo().write({'res_model': 'hr.expense', 'res_id': expense.id})
            expense.message_post(body='Receipt from the HR assistant.',
                                 attachment_ids=action.attachment_ids.ids)
        return {'message': 'Expense "%s" saved as a draft.' % expense.name,
                'record': {'model': 'hr.expense', 'id': expense.id}}

    def _do_call(self, p, action):
        # The phone places the call (it owns the microphone): hand it over.
        return {'message': 'Starting the call…', 'open': {
            'kind': 'call', 'partner_ids': p['partner_ids'], 'channel_id': p.get('channel_id'),
            'video': p.get('video', True), 'name': p.get('name')}}

    def _do_approval_decision(self, p, action):
        req = self.env['approval.request'].browse(p['request_id'])
        req.action_refuse() if p['decision'] == 'refuse' else req.action_approve()
        if p.get('reason'):
            req.message_post(body=p['reason'])
        return {'message': 'Request "%s" %s.' % (req.name, 'refused' if p['decision'] == 'refuse' else 'approved')}
