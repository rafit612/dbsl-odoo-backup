# -*- coding: utf-8 -*-
"""Live agent sync from the A2Z mother software (``getAgents.php``).

New agents registered in the A2Z software are brought into Employees
automatically every 12 hours, on demand from the Employees app, and from the
Investment / Installment forms at the moment a salesperson needs to pick one.

All three routes feed the SAME import engine as the legacy CSV wizard
(``a2z.agent.import.wizard.action_import``) with "add new employees only"
forced on, so the rules that already protect the MLM tree apply unchanged:

* one company only (``bizid``) — the endpoint returns six companies that reuse
  agent codes;
* ``xrefid`` is the legacy SERIAL and is translated through the payload's own
  serial -> code map, parents first, so a new agent referred by another new
  agent in the same run is still linked;
* existing employees are never written to, so a correction made in Odoo (an
  upline moved, a name fixed) survives every sync.
"""
import json
import logging
import time
from datetime import timedelta

import requests

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

_logger = logging.getLogger(__name__)

DEFAULT_AGENT_API_URL = 'https://a2zbusinesssolution.org/api/getAgents.php'
DEFAULT_BIZID = '100'

# Arbitrary fixed key for pg_try_advisory_xact_lock: the 12-hour cron and a
# salesperson's click can otherwise run concurrently and both try to create
# the same new agent (the second would hit the unique agent-code constraint).
SYNC_LOCK_KEY = 190013702601

# Keys the endpoint returns that must never be persisted, even in a transient
# wizard row: zpassword is each agent's login password hash.
SENSITIVE_KEYS = ('zpassword', 'zemail')

# Who may trigger a sync from a form: anyone who can set the employee on a
# draft — HR users, and the investment/installment create, EDIT, manager and
# admin groups. Two production users create investments without any HR group,
# so HR alone would lock them out; the sync itself runs as superuser.
SYNC_GROUPS = (
    'hr.group_hr_user',
    'installment_management.group_feature_investment_create',
    'installment_management.group_feature_investment_edit',
    'installment_management.group_feature_installment_create',
    'installment_management.group_feature_installment_edit',
    'installment_management.group_investment_manager',
    'installment_management.group_investment_admin',
    'installment_management.group_installment_manager',
    'installment_management.group_installment_admin',
)


class A2zAgentSyncLog(models.Model):
    _name = 'a2z.agent.sync.log'
    _description = 'A2Z Agent Sync Log'
    _order = 'id desc'

    trigger = fields.Selection([
        ('cron', 'Scheduled (every 12 hours)'),
        ('wizard', 'Employees: Fetch from A2Z'),
        ('investment', 'Investment form'),
        ('installment', 'Installment form'),
        ('manual', 'Manual'),
    ], required=True, readonly=True)
    user_id = fields.Many2one(
        'res.users', string='Run By', readonly=True,
        default=lambda self: self.env.user)
    state = fields.Selection([
        ('success', 'Success'),
        ('failed', 'Failed'),
        ('skipped', 'Skipped'),
    ], required=True, readonly=True)
    bizid = fields.Char(string='Company (bizid)', readonly=True)
    count_fetched = fields.Integer(string='Agents Checked', readonly=True)
    count_created = fields.Integer(string='Created', readonly=True)
    count_untouched = fields.Integer(string='Already Existed', readonly=True)
    count_invalid = fields.Integer(string='Invalid (Skipped)', readonly=True)
    created_employee_ids = fields.Many2many(
        'hr.employee', 'a2z_agent_sync_log_employee_rel', 'log_id',
        'employee_id', string='Employees Created', readonly=True)
    message = fields.Text(readonly=True)
    duration = fields.Float(string='Duration (s)', digits=(16, 2), readonly=True)

    @api.depends('trigger', 'create_date')
    def _compute_display_name(self):
        labels = dict(self._fields['trigger'].selection)
        for log in self:
            log.display_name = '%s — %s' % (
                labels.get(log.trigger, ''),
                fields.Datetime.to_string(log.create_date) if log.create_date else '')

    # ------------------------------------------------------------------
    # Configuration and fetch
    # ------------------------------------------------------------------
    @api.model
    def _get_sync_config(self):
        ICP = self.env['ir.config_parameter'].sudo()
        return {
            'url': ICP.get_param('employee_information_a2z.agent_api_url')
                   or DEFAULT_AGENT_API_URL,
            'bizid': ICP.get_param('employee_information_a2z.agent_api_bizid')
                     or DEFAULT_BIZID,
        }

    @api.model
    def _fetch_agent_rows(self):
        """Return the endpoint's agent rows as plain ``{str: str}`` dicts.

        Raises UserError with something a person can act on. An empty agent
        list is treated as a failure, not as "no new agents": the endpoint
        never legitimately returns zero agents, and quietly accepting an empty
        answer would hide an outage.
        """
        url = self._get_sync_config()['url']
        try:
            response = requests.get(
                url, timeout=(10, 60),
                headers={'User-Agent': 'Odoo A2Z agent sync'})
        except requests.exceptions.RequestException as exc:
            _logger.warning('A2Z agent fetch failed: %s', exc)
            raise UserError(_('Could not reach the A2Z software: %s', exc))
        if response.status_code != 200:
            raise UserError(_(
                'The A2Z software returned HTTP %s for the agent list.',
                response.status_code))
        try:
            payload = response.json()
        except ValueError:
            raise UserError(_(
                'The A2Z software returned an invalid (non-JSON) response.'))
        if not isinstance(payload, dict) or payload.get('success') is not True:
            message = isinstance(payload, dict) and payload.get('message')
            raise UserError(_(
                'The A2Z software reported an error: %s',
                message or _('unknown error')))
        rows = payload.get('data')
        if not isinstance(rows, list) or not rows:
            raise UserError(_(
                'The A2Z software returned no agents at all. Nothing was '
                'changed; this usually means the A2Z side is having a problem.'))
        if not isinstance(rows[0], dict) or not {'xagsl', 'xagent'} <= set(rows[0]):
            raise UserError(_(
                'The agent list from the A2Z software is missing the agent '
                'serial/code columns (xagsl, xagent).'))
        return [
            {key: '' if value is None else str(value)
             for key, value in row.items() if key not in SENSITIVE_KEYS}
            for row in rows if isinstance(row, dict)
        ]

    # ------------------------------------------------------------------
    # Running a sync
    # ------------------------------------------------------------------
    @api.model
    def _run_sync(self, trigger):
        """Fetch and import new agents. Always returns a log record and never
        raises for an A2Z-side problem, so the cron keeps running and a form
        click can report the outcome instead of a traceback."""
        started = time.monotonic()
        config = self._get_sync_config()
        vals = {'trigger': trigger, 'user_id': self.env.uid,
                'bizid': config['bizid']}
        Log = self.sudo()

        self.env.cr.execute('SELECT pg_try_advisory_xact_lock(%s)', (SYNC_LOCK_KEY,))
        if not self.env.cr.fetchone()[0]:
            vals.update(state='skipped', message=_(
                'Another agent sync was already running, so this one did '
                'nothing. Try again in a moment.'))
            return Log.create(vals)

        try:
            with self.env.cr.savepoint():
                rows = Log._fetch_agent_rows()
                wizard = self.env['a2z.agent.import.wizard'].sudo().with_company(
                    self.env.company).create({
                        'source': 'api',
                        'only_new': True,
                        'bizid_filter': config['bizid'],
                        'api_payload': json.dumps(rows),
                    })
                wizard.with_context(a2z_sync_no_log=True).action_import()
            vals.update(
                state='success',
                count_fetched=wizard.count_total,
                count_created=wizard.count_created,
                count_untouched=wizard.count_untouched,
                count_invalid=wizard.count_skipped,
                created_employee_ids=[(6, 0, wizard.created_employee_ids.ids)],
            )
        except UserError as exc:
            vals.update(state='failed', message=str(exc.args[0] if exc.args else exc))
        except Exception as exc:  # never let one bad run kill the cron
            _logger.exception('A2Z agent sync failed')
            vals.update(state='failed', message=_('Unexpected error: %s', exc))
        vals['duration'] = time.monotonic() - started
        log = Log.create(vals)
        if log.state == 'success':
            _logger.info('A2Z agent sync (%s): %s checked, %s created',
                         trigger, log.count_fetched, log.count_created)
        return log

    @api.model
    def _cron_sync_agents(self):
        self._run_sync('cron')

    @api.model
    def _check_sync_access(self):
        user = self.env.user
        if self.env.is_superuser() or user.has_group('base.group_system'):
            return
        for xmlid in SYNC_GROUPS:
            if self.env.ref(xmlid, raise_if_not_found=False) and user.has_group(xmlid):
                return
        raise AccessError(_(
            'You are not allowed to fetch agents from the A2Z software.'))

    @api.model
    def action_sync_from_form(self, model_name=None):
        """Called by the "Fetch new agents from A2Z" widget. Does not touch the
        record being edited, so an unsaved investment keeps its input."""
        self._check_sync_access()
        trigger = {
            'investment.record': 'investment',
            'installment.plan': 'installment',
        }.get(model_name, 'manual')
        return self._run_sync(trigger)._notification_values()

    def _notification_values(self):
        self.ensure_one()
        if self.state == 'failed':
            return {'type': 'danger', 'title': _('Could not fetch agents'),
                    'message': self.message}
        if self.state == 'skipped':
            return {'type': 'warning', 'title': _('Sync already running'),
                    'message': self.message}
        if not self.count_created:
            return {'type': 'info', 'title': _('Already up to date'),
                    'message': _('No new agents in the A2Z software '
                                 '(%s checked).', self.count_fetched)}
        names = ', '.join(
            '%s %s' % (e.legacy_agent_code, e.name)
            for e in self.created_employee_ids[:8])
        more = len(self.created_employee_ids) - 8
        if more > 0:
            names += _(' and %s more', more)
        return {'type': 'success',
                'title': _('%s new agent(s) added', self.count_created),
                'message': _('%s — you can select them now.', names)}

    @api.model
    def _log_wizard_import(self, wizard, started):
        return self.sudo().create({
            'trigger': 'wizard',
            'user_id': self.env.uid,
            'state': 'success',
            'bizid': wizard.bizid_filter,
            'count_fetched': wizard.count_total,
            'count_created': wizard.count_created,
            'count_untouched': wizard.count_untouched,
            'count_invalid': wizard.count_skipped,
            'created_employee_ids': [(6, 0, wizard.created_employee_ids.ids)],
            'duration': time.monotonic() - started,
        })

    @api.autovacuum
    def _gc_empty_sync_logs(self):
        """Two scheduled runs a day that find nothing new add up; keep the
        ones that created employees or failed, drop old no-op successes."""
        self.sudo().search([
            ('state', '=', 'success'),
            ('count_created', '=', 0),
            ('create_date', '<', fields.Datetime.now() - timedelta(days=30)),
        ]).unlink()
