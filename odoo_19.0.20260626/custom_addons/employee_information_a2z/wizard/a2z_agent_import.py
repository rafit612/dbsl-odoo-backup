# -*- coding: utf-8 -*-

import base64
import csv
import io
import json
import re
import time
from datetime import date

from odoo import api, fields, models, _
from odoo.exceptions import UserError

# MLM ladder top->bottom (hierarchy_level: lower number = higher position)
DESIGNATION_LADDER = {
    'Company': 1,
    'Board Director': 2,
    'Director': 3,
    'Joint Director': 4,
    'Deputy Director': 5,
    'Assistant Director': 6,
    'Marketing Manager': 7,
}

RELIGION_MAP = {
    'islam': 'islam',
    'hindu': 'hinduism',
    'hinduism': 'hinduism',
    'christian': 'christianity',
    'christianity': 'christianity',
    'buddhist': 'buddhism',
    'buddhism': 'buddhism',
}


def _clean(value):
    value = (value or '').strip()
    return '' if value.upper() == 'NULL' else value


def _parse_dob(value):
    """Legacy dates are DD/MM/YYYY."""
    match = re.match(r'^(\d{1,2})/(\d{1,2})/(\d{4})$', _clean(value))
    if not match:
        return False
    day, month, year = map(int, match.groups())
    try:
        return date(year, month, day)
    except ValueError:
        return False


class A2zAgentImportWizard(models.TransientModel):
    _name = 'a2z.agent.import.wizard'
    _description = 'A2Z Legacy Agent CSV Import'

    state = fields.Selection([
        ('upload', 'Upload'),
        ('preview', 'Preview'),
        ('done', 'Done'),
    ], default='upload', required=True)
    source = fields.Selection([
        ('csv', 'CSV File'),
        ('api', 'A2Z Server (live)'),
    ], string='Source', default='csv', required=True,
        help='CSV File: upload a legacy export. A2Z Server: read the current '
             'agent list straight from the A2Z software.')
    # The live payload is cached at Preview so Import creates exactly what was
    # previewed, even if someone registers another agent in between.
    api_payload = fields.Text(readonly=True)

    agent_file = fields.Binary(
        string='Agent CSV (agent_a2z)', attachment=False,
        help='Raw legacy export: xagsl, xagent, xshort, xrefid, xdoctype, ...')
    agent_filename = fields.Char()
    designation_file = fields.Binary(
        string='Designation CSV (designation_a2z, optional)', attachment=False,
        help='Optional. Used only to know which designations exist; '
             'hierarchy levels come from the standard A2Z ladder.')
    designation_filename = fields.Char()

    only_new = fields.Boolean(
        string='Add new employees only', default=True,
        help='Ticked (recommended for a top-up import): employees that already '
             'exist by agent code are left completely untouched — only the new '
             'agents in the file are created. Untick to also refresh the '
             'existing employees from the file, which OVERWRITES any correction '
             'made in Odoo since the last import.')
    bizid_filter = fields.Char(
        string='Company (bizid)', default='100',
        help='The legacy export can contain several companies, and they reuse '
             'the same agent codes (AG-000001 exists once per company). Leave '
             'this set to the company you are importing, or clear it to import '
             'every row — which will collide on those shared codes.')

    line_ids = fields.One2many(
        'a2z.agent.import.line', 'wizard_id', string='Preview')

    # Preview stats
    count_total = fields.Integer(readonly=True)
    count_new = fields.Integer(string='To Create', readonly=True)
    count_update = fields.Integer(string='To Update', readonly=True)
    count_archived = fields.Integer(string='Archived (Deleted)', readonly=True)
    count_invalid = fields.Integer(string='Invalid', readonly=True)
    count_created = fields.Integer(readonly=True)
    count_untouched = fields.Integer(readonly=True)
    count_skipped = fields.Integer(readonly=True)
    created_employee_ids = fields.Many2many(
        'hr.employee', 'a2z_agent_import_wizard_employee_rel', 'wizard_id',
        'employee_id', readonly=True)
    result_summary = fields.Html(readonly=True)

    # ------------------------------------------------------------------
    # Parsing
    # ------------------------------------------------------------------
    def _read_csv(self, file_data, expected_column):
        try:
            text = base64.b64decode(file_data).decode('utf-8-sig', 'replace')
            rows = list(csv.DictReader(io.StringIO(text)))
        except Exception as exc:
            raise UserError(_('Could not read the CSV file: %s', exc))
        if not rows or expected_column not in rows[0]:
            raise UserError(_(
                'This does not look like the expected legacy file '
                '(missing "%s" column).', expected_column))
        return rows

    def _load_raw_rows(self):
        """Raw agent rows from the chosen source, as ``{column: str}`` dicts."""
        self.ensure_one()
        if self.source == 'api':
            if not self.api_payload:
                rows = self.env['a2z.agent.sync.log']._fetch_agent_rows()
                self.api_payload = json.dumps(rows)
            return json.loads(self.api_payload)
        if not self.agent_file:
            raise UserError(_('Please upload the agent CSV file first.'))
        return self._read_csv(self.agent_file, 'xagsl')

    def _parse_agents(self):
        """Return legacy rows as dicts, sorted parents-first (by xparent depth)."""
        self.ensure_one()
        raw_rows = self._load_raw_rows()

        # Several companies share one export and reuse agent codes, so importing
        # every row would collide AG-000001 six times over and corrupt the MLM
        # tree. Restrict to one company unless the user deliberately clears it.
        if self.bizid_filter and 'bizid' in (raw_rows[0] or {}):
            wanted = _clean(self.bizid_filter)
            raw_rows = [r for r in raw_rows if _clean(r.get('bizid')) == wanted]
            if not raw_rows:
                raise UserError(_(
                    'No rows in this file have bizid "%s". Check the value or '
                    'clear the field to import every company.', wanted))

        known_ids = {_clean(r['xagsl']) for r in raw_rows}
        parsed = []
        for row in raw_rows:
            agsl = _clean(row.get('xagsl'))
            refid = _clean(row.get('xrefid'))
            xparent = _clean(row.get('xparent'))
            code = _clean(row.get('xagent'))
            name = _clean(row.get('xshort')) or code
            issues = []
            if not agsl or not code:
                issues.append(_('missing agent serial/code'))
            if refid not in ('', '0'):
                if refid not in known_ids:
                    issues.append(_('referrer %s not in file', refid))
                if xparent and xparent.split(',')[-1] != refid:
                    issues.append(_(
                        'chain mismatch (xrefid=%s, xparent=%s)',
                        refid, xparent))
            religion_raw = _clean(row.get('xreligion')).lower()
            parsed.append({
                'agsl': agsl,
                'depth': len(xparent.split(',')) if xparent else 0,
                'code': code,
                'name': name,
                'designation': _clean(row.get('xdoctype')),
                'refid': refid if refid not in ('', '0') else '',
                'active': _clean(row.get('xrecflag')) != 'Deleted',
                'work_email': _clean(row.get('xemail')),
                'mobile_phone': _clean(row.get('xmobile')),
                'work_phone': _clean(row.get('xphone')),
                'identification_id': _clean(row.get('xnid')),
                'tin_number': _clean(row.get('xtaxno')),
                'birthday': _parse_dob(row.get('xdob')),
                'father_name': _clean(row.get('xbillingadd')),
                'mother_name': _clean(row.get('xdeliveryadd')),
                'private_street': _clean(row.get('xadd1')),
                'private_street2': _clean(row.get('xadd2')),
                'occupation': _clean(row.get('xoccupation')),
                'religion': RELIGION_MAP.get(
                    religion_raw, 'others' if religion_raw else False),
                'first_joining_date':
                    _clean(row.get('ztime')).split(' ')[0] or False,
                'issues': ', '.join(issues),
            })
        parsed.sort(key=lambda r: (r['depth'], int(r['agsl'] or 0)))
        return parsed

    def _designation_names(self, parsed_agents):
        names = {r['designation'] for r in parsed_agents if r['designation']}
        if self.designation_file:
            for row in self._read_csv(self.designation_file, 'xdoctype'):
                if _clean(row.get('xdoctype')):
                    names.add(_clean(row['xdoctype']))
        return names

    # ------------------------------------------------------------------
    # Step 1 — Preview
    # ------------------------------------------------------------------
    def action_preview(self):
        self.ensure_one()
        parsed = self._parse_agents()
        existing = {
            emp.legacy_agent_code: emp
            for emp in self.env['hr.employee'].with_context(
                active_test=False).search([('legacy_agent_code', '!=', False)])
        }
        agsl_to_code = {r['agsl']: r['code'] for r in parsed}
        self.line_ids.unlink()
        lines, n_new, n_upd, n_arch, n_bad = [], 0, 0, 0, 0
        for row in parsed:
            if row['issues']:
                status = 'invalid'
                n_bad += 1
            elif row['code'] in existing:
                status = 'update'
                n_upd += 1
                if self.only_new:
                    # Counted, but shown as untouched so the preview does not
                    # promise a change that will not happen.
                    pass
            else:
                status = 'new'
                n_new += 1
            if not row['active']:
                n_arch += 1
            lines.append((0, 0, {
                'agent_code': row['code'],
                'name': row['name'],
                'designation': row['designation'],
                # xrefid is the legacy SERIAL, not the number inside the
                # agent code (serial 662 is AG-000637), so it must be
                # translated through the file's own serial->code map. Showing
                # the raw serial here would print an upline that does not exist.
                'manager_code': agsl_to_code.get(row['refid'], ''),
                'mobile': row['mobile_phone'],
                'status': status,
                'note': row['issues'] or (
                    _('already exists — left untouched')
                    if (status == 'update' and self.only_new)
                    else ('' if row['active'] else _('will be archived'))),
            }))
        self.write({
            'line_ids': lines,
            'count_total': len(parsed),
            'count_new': n_new,
            'count_update': n_upd,
            'count_archived': n_arch,
            'count_invalid': n_bad,
            'state': 'preview',
        })
        return self._reopen()

    # ------------------------------------------------------------------
    # Step 2 — Import
    # ------------------------------------------------------------------
    def action_import(self):
        self.ensure_one()
        started = time.monotonic()
        parsed = self._parse_agents()

        # 1) Designations -> hr.job
        Job = self.env['hr.job']
        jobs = {}
        for name in self._designation_names(parsed):
            job = Job.search([('name', '=', name)], limit=1)
            if not job:
                level = DESIGNATION_LADDER.get(name, 0)
                job = Job.create({
                    'name': name,
                    'hierarchy_level': level,
                    'enable_commission': bool(level),
                })
            jobs[name] = job

        # 2) Employees, parents first (rows are already depth-sorted)
        Employee = self.env['hr.employee'].with_context(active_test=False)
        existing = {
            emp.legacy_agent_code: emp
            for emp in Employee.search([('legacy_agent_code', '!=', False)])
        }
        by_agsl, created, updated, skipped, untouched = {}, 0, 0, 0, 0
        created_ids = []

        # Uplines must resolve against employees ALREADY in Odoo too, not only
        # against rows in this file. On a top-up import the referrer of a new
        # agent is almost always someone imported months ago, and the original
        # code would have silently left those new employees with no upline at
        # all — breaking the MLM chain exactly where it matters.
        by_code = dict(existing)
        agsl_to_code = {r['agsl']: r['code'] for r in parsed}
        for row in parsed:
            if not row['issues'] and row['code'] in existing:
                by_agsl[row['agsl']] = existing[row['code']]

        for row in parsed:
            if row['issues']:
                skipped += 1
                continue
            parent = by_agsl.get(row['refid'])
            if not parent and row['refid']:
                # xrefid is the legacy SERIAL (xagsl), which is NOT the number
                # inside the agent code — serial 662 is AG-000637, not
                # AG-000662. So the serial has to be translated through the
                # file's own serial->code map before looking the employee up.
                parent = by_code.get(agsl_to_code.get(row['refid']))
            values = {
                'name': row['name'],
                'legacy_agent_code': row['code'],
                'job_id': jobs.get(row['designation']) and
                          jobs[row['designation']].id or False,
                'parent_id': parent and parent.id or False,
                'active': row['active'],
                'work_email': row['work_email'] or False,
                'mobile_phone': row['mobile_phone'] or False,
                'work_phone': row['work_phone'] or False,
                'identification_id': row['identification_id'] or False,
                'tin_number': row['tin_number'] or False,
                'birthday': row['birthday'],
                'father_name': row['father_name'] or False,
                'mother_name': row['mother_name'] or False,
                'private_street': row['private_street'] or False,
                'private_street2': row['private_street2'] or False,
                'occupation': row['occupation'] or False,
                'religion': row['religion'],
                'first_joining_date': row['first_joining_date'],
            }
            employee = existing.get(row['code'])
            if employee:
                if self.only_new:
                    # Deliberately no write(): a top-up import must not revert
                    # corrections made in Odoo since the last import.
                    untouched += 1
                else:
                    employee.write(values)
                    updated += 1
            else:
                employee = Employee.create(values)
                created += 1
                created_ids.append(employee.id)
            by_agsl[row['agsl']] = employee
            by_code[row['code']] = employee

        self.write({
            'state': 'done',
            'count_total': len(parsed),
            'count_created': created,
            'count_untouched': untouched,
            'count_skipped': skipped,
            'created_employee_ids': [(6, 0, created_ids)],
            'result_summary': _(
                '<b>Import finished.</b><br/>'
                'Designations ensured: %(jobs)s<br/>'
                'Employees created: %(created)s<br/>'
                'Employees updated: %(updated)s<br/>'
                'Existing employees left untouched: %(untouched)s<br/>'
                'Rows skipped (invalid): %(skipped)s',
                jobs=len(jobs), created=created, updated=updated,
                untouched=untouched, skipped=skipped),
        })
        if self.source == 'api' and not self.env.context.get('a2z_sync_no_log'):
            self.env['a2z.agent.sync.log']._log_wizard_import(self, started)
        return self._reopen()

    def action_back(self):
        # Going back and previewing again should read the A2Z side afresh.
        self.write({'state': 'upload', 'api_payload': False})
        return self._reopen()

    def action_open_employees(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _('Imported Agents'),
            'res_model': 'hr.employee',
            'view_mode': 'kanban,list,form',
            'domain': [('legacy_agent_code', '!=', False)],
        }

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window',
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }


class A2zAgentImportLine(models.TransientModel):
    _name = 'a2z.agent.import.line'
    _description = 'A2Z Legacy Agent Import Preview Line'
    _order = 'id'

    wizard_id = fields.Many2one(
        'a2z.agent.import.wizard', required=True, ondelete='cascade')
    agent_code = fields.Char(string='Agent Code')
    name = fields.Char(string='Name')
    designation = fields.Char(string='Designation')
    manager_code = fields.Char(string='Upline (Manager)')
    mobile = fields.Char(string='Mobile')
    status = fields.Selection([
        ('new', 'New'),
        ('update', 'Update'),
        ('invalid', 'Invalid'),
    ], string='Action')
    note = fields.Char(string='Note')
