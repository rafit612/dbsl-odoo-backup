# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from .utils import Domain

from .utils import clean_number, number_tail

OPEN_STATES = ('calling', 'ringing', 'ongoing')

# How long after a click-to-dial the phone's "Outgoing Call" event is still
# taken to be that same call (dial plans and slow phones add a few seconds).
DESK_DIAL_WINDOW = timedelta(seconds=90)
# A desk-phone call that never got a closing event is left open at most this
# long before the next event on the same phone closes it.
DESK_STALE_AFTER = timedelta(hours=4)


class DotbdVoipCall(models.Model):
    _name = 'dotbd.voip.call'
    _description = 'Phone Call'
    _inherit = ['mail.thread']
    _order = 'create_date desc, id desc'

    phone_number = fields.Char(required=True, readonly=True, index='btree_not_null')
    direction = fields.Selection(
        [('incoming', 'Incoming'), ('outgoing', 'Outgoing')],
        default='outgoing', required=True, readonly=True)
    state = fields.Selection(
        [('calling', 'Calling'), ('ringing', 'Ringing'), ('ongoing', 'Ongoing'),
         ('terminated', 'Done'), ('missed', 'Missed'), ('rejected', 'Rejected'),
         ('aborted', 'Cancelled')],
        default='calling', required=True, readonly=True, index=True, tracking=True)
    source = fields.Selection(
        [('softphone', 'Softphone'), ('desk_phone', 'Desk phone'), ('asterisk', 'Managed Asterisk'),
         ('demo', 'Demo')],
        default='softphone', required=True, readonly=True)
    asterisk_uniqueid = fields.Char(string='Asterisk Call ID', readonly=True, copy=False, index=True)
    user_id = fields.Many2one('res.users', string='User', default=lambda self: self.env.user,
                              index=True, readonly=True)
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company, readonly=True)
    partner_id = fields.Many2one('res.partner', string='Contact', index=True)
    desk_phone_id = fields.Many2one('dotbd.voip.desk.phone', string='Desk Phone', index=True,
                                    readonly=True, ondelete='set null')
    res_model = fields.Char(string='Related Model', readonly=True)
    res_id = fields.Many2oneReference(string='Related Record', model_field='res_model', readonly=True)
    activity_name = fields.Char(string='Activity', readonly=True)
    start_date = fields.Datetime(readonly=True, help='When the call was answered.')
    end_date = fields.Datetime(readonly=True)
    duration = fields.Float(string='Duration (min)', compute='_compute_duration', store=True,
                            aggregator='sum')
    note = fields.Text()

    _sql_constraints = [
        ('asterisk_uniqueid_unique', 'UNIQUE(asterisk_uniqueid)', 'An Asterisk call recording can only be attached once.'),
    ]

    @api.depends('start_date', 'end_date')
    def _compute_duration(self):
        for call in self:
            if call.start_date and call.end_date:
                call.duration = (call.end_date - call.start_date).total_seconds() / 60
            else:
                call.duration = 0.0

    @api.depends('partner_id', 'phone_number', 'direction', 'activity_name')
    def _compute_display_name(self):
        for call in self:
            who = call.partner_id.name or call.phone_number
            if call.activity_name:
                call.display_name = f'{call.activity_name} ({who})'
            elif call.direction == 'incoming':
                call.display_name = _('Call from %s', who)
            else:
                call.display_name = _('Call to %s', who)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @api.model
    def _find_partner(self, number):
        """Best contact for a number: an exact sanitized match first, then the
        trailing digits. Companies lose to people, older records win ties."""
        tail = number_tail(number)
        if not tail:
            return self.env['res.partner']
        Partner = self.env['res.partner'].with_context(active_test=True)
        phone_domain = Domain('phone_sanitized', '=like', f'%{tail}') | Domain('phone', 'ilike', tail[-4:])
        if 'mobile' in Partner._fields:
            phone_domain |= Domain('mobile', 'ilike', tail[-4:])
        candidates = Partner.search(
            phone_domain,
            limit=50, order='is_company, id')
        for partner in candidates:
            phone_values = [partner.phone_sanitized, partner.phone]
            if 'mobile' in partner._fields:
                phone_values.append(partner.mobile)
            if any(number_tail(value) == tail for value in phone_values):
                return partner
        return self.env['res.partner']

    def _format(self):
        self.ensure_one()
        partner = self.partner_id
        return {
            'id': self.id,
            'display_name': self.display_name,
            'phone_number': self.phone_number,
            'direction': self.direction,
            'state': self.state,
            'source': self.source,
            'create_date': fields.Datetime.to_string(self.create_date),
            'start_date': fields.Datetime.to_string(self.start_date) if self.start_date else False,
            'end_date': fields.Datetime.to_string(self.end_date) if self.end_date else False,
            'duration': self.duration,
            'activity_name': self.activity_name or False,
            'res_model': self.res_model or False,
            'res_id': self.res_id or False,
            'partner': partner and {
                'id': partner.id,
                'name': partner.name,
                'email': partner.email or False,
                'phone': partner.phone or False,
                'company_name': partner.parent_id.name or False,
                'function': partner.function or False,
            } or False,
        }

    def _check_own(self):
        """Softphone endpoints act on the caller's own calls only."""
        if self.env.su:
            return
        if not self.env.user.has_group('dotbd_voip.group_voip_manager') and \
                any(call.user_id != self.env.user for call in self):
            raise UserError(_('You can only change your own calls.'))

    def _external_sync(self):
        """Hook: called after every state change (the Enterprise bridge
        mirrors desk-phone calls into Enterprise's call log here)."""

    def _notify_user(self, users, kind):
        for call in self:
            payload = {'kind': kind, 'call': call._format()}
            for user in users:
                user._bus_send('dotbd_voip/call', payload)

    # ------------------------------------------------------------------
    # Softphone API (called by the browser)
    # ------------------------------------------------------------------

    @api.model
    def create_and_format(self, phone_number, direction='outgoing', partner_id=False,
                          res_model=False, res_id=False, activity_id=False, source='softphone'):
        number = clean_number(phone_number)
        if not number:
            if direction != 'incoming':
                raise UserError(_('There is no number to call.'))
            number = _('Unknown')  # Withheld caller ID.
        partner = self.env['res.partner'].browse(partner_id).exists() if partner_id else \
            self._find_partner(number)
        activity = self.env['mail.activity'].browse(activity_id).exists() if activity_id else False
        if activity and not res_model:
            res_model, res_id = activity.res_model, activity.res_id
        if res_model and res_model not in self.env:
            res_model, res_id = False, False
        call = self.create({
            'phone_number': number,
            'direction': direction if direction in ('incoming', 'outgoing') else 'outgoing',
            'state': 'calling' if direction == 'outgoing' else 'ringing',
            'source': source if source in ('softphone', 'demo') else 'softphone',
            'partner_id': partner.id or False,
            'res_model': res_model or False,
            'res_id': res_id or False,
            'activity_name': activity.summary or activity.activity_type_id.name if activity else False,
        })
        return call._format()

    def action_start(self):
        self._check_own()
        self.filtered(lambda c: c.state in ('calling', 'ringing')).write(
            {'state': 'ongoing', 'start_date': fields.Datetime.now()})
        self._external_sync()
        return [call._format() for call in self]

    def action_end(self, note=False):
        self._check_own()
        now = fields.Datetime.now()
        for call in self.filtered(lambda c: c.state in OPEN_STATES):
            if call.state == 'ongoing':
                call.write({'state': 'terminated', 'end_date': now})
            elif call.direction == 'incoming':
                call.write({'state': 'missed', 'end_date': now})
            else:
                call.write({'state': 'aborted', 'end_date': now})
        if note:
            self.write({'note': note})
        self._external_sync()
        return [call._format() for call in self]

    def action_reject(self):
        self._check_own()
        self.filtered(lambda c: c.state in OPEN_STATES).write(
            {'state': 'rejected', 'end_date': fields.Datetime.now()})
        self._external_sync()
        return [call._format() for call in self]

    def action_miss(self):
        self._check_own()
        self.filtered(lambda c: c.state in OPEN_STATES).write(
            {'state': 'missed', 'end_date': fields.Datetime.now()})
        self._external_sync()
        return [call._format() for call in self]

    def action_abort(self):
        self._check_own()
        self.filtered(lambda c: c.state in OPEN_STATES).write(
            {'state': 'aborted', 'end_date': fields.Datetime.now()})
        self._external_sync()
        return [call._format() for call in self]

    def action_set_partner(self, partner_id):
        self._check_own()
        self.write({'partner_id': partner_id or False})
        return [call._format() for call in self]

    @api.model
    def get_recent_calls(self, search='', offset=0, limit=30):
        domain = Domain('user_id', '=', self.env.uid)
        if search:
            domain &= Domain('phone_number', 'ilike', search) | Domain('partner_id.name', 'ilike', search)
        return [call._format() for call in self.search(domain, offset=offset, limit=limit)]

    @api.model
    def get_missed_count(self):
        last_seen = self.env.user.dotbd_voip_last_seen_call_id
        domain = Domain('user_id', '=', self.env.uid) & Domain('state', '=', 'missed')
        if last_seen:
            domain &= Domain('id', '>', last_seen.id)
        return self.search_count(domain)

    @api.model
    def mark_all_seen(self):
        last = self.search([('user_id', '=', self.env.uid)], limit=1)
        self.env.user.sudo().dotbd_voip_last_seen_call_id = last
        return True

    def action_open_record(self):
        """Open the contact, or the record the call was started from."""
        self.ensure_one()
        if self.res_model and self.res_id and self.res_model in self.env:
            model, res_id = self.res_model, self.res_id
        elif self.partner_id:
            model, res_id = 'res.partner', self.partner_id.id
        else:
            return {
                'type': 'ir.actions.act_window', 'res_model': 'res.partner', 'views': [[False, 'form']],
                'target': 'current', 'context': {'default_phone': self.phone_number},
            }
        return {'type': 'ir.actions.act_window', 'res_model': model, 'res_id': res_id,
                'views': [[False, 'form']], 'target': 'current'}

    # ------------------------------------------------------------------
    # Desk phone events
    # ------------------------------------------------------------------

    @api.model
    def _desk_open_call(self, phone, number=None, states=OPEN_STATES):
        domain = (Domain('desk_phone_id', '=', phone.id) & Domain('state', 'in', list(states))
                  # create_date is the transaction's timestamp: compare with the same clock.
                  & Domain('create_date', '>=', self.env.cr.now() - DESK_STALE_AFTER))
        calls = self.search(domain, order='create_date desc, id desc', limit=10)
        if number:
            tail = number_tail(number)
            matching = calls.filtered(lambda c: number_tail(c.phone_number) == tail)
            if matching:
                return matching[0]
        return calls[:1]

    @api.model
    def _handle_desk_event(self, phone, event, params):
        """Turn one Action URL event into call-log changes. Runs as superuser
        (the phone is not an Odoo user); ``phone.user_ids`` own the calls."""
        now = fields.Datetime.now()
        number = clean_number(params.get('remote'))
        user = phone.user_ids[:1]
        base_values = {
            'desk_phone_id': phone.id,
            'source': 'desk_phone',
            'user_id': user.id or False,
            'company_id': phone.company_id.id or self.env.company.id,
        }

        if event == 'incoming':
            if not number:
                return self
            call = self.create({
                **base_values, 'phone_number': number, 'direction': 'incoming',
                'state': 'ringing', 'partner_id': self._find_partner(number).id or False,
            })
            call._notify_user(phone.user_ids, 'incoming')
            call._external_sync()
            return call

        if event == 'outgoing':
            if not number:
                return self
            # A click-to-dial from Odoo already created the call: adopt it.
            call = self.search([
                ('desk_phone_id', '=', phone.id), ('state', '=', 'calling'),
                ('direction', '=', 'outgoing'),
                ('create_date', '>=', self.env.cr.now() - DESK_DIAL_WINDOW),
            ], order='create_date desc, id desc', limit=5).filtered(
                lambda c: number_tail(c.phone_number) == number_tail(number))[:1]
            if not call:
                call = self.create({
                    **base_values, 'phone_number': number, 'direction': 'outgoing',
                    'state': 'calling', 'partner_id': self._find_partner(number).id or False,
                })
            call._notify_user(phone.user_ids, 'outgoing')
            call._external_sync()
            return call

        call = self._desk_open_call(phone, number)
        if not call:
            return self
        if event in ('answered', 'established'):
            if call.state != 'ongoing':
                call.write({'state': 'ongoing', 'start_date': now})
            call._notify_user(phone.user_ids, 'answered')
        elif event == 'terminated':
            if call.state == 'ongoing':
                call.write({'state': 'terminated', 'end_date': now})
            elif call.direction == 'incoming':
                # Most firmware also sends "Missed Call"; whichever arrives
                # first closes the call and the other finds nothing open.
                call.write({'state': 'missed', 'end_date': now})
            else:
                call.write({'state': 'aborted', 'end_date': now})
            call._notify_user(phone.user_ids, 'ended')
        elif event == 'missed':
            call.write({'state': 'missed', 'end_date': now})
            call._notify_user(phone.user_ids, 'missed')
        elif event in ('rejected', 'forwarded'):
            call.write({'state': 'rejected', 'end_date': now})
            call._notify_user(phone.user_ids, 'ended')
        call._external_sync()
        return call

    @api.model
    def desk_dial(self, phone_number, partner_id=False, res_model=False, res_id=False,
                  activity_id=False):
        """Click-to-dial on the current user's desk phone."""
        phone = self.env.user.dotbd_voip_desk_phone_id
        if not phone:
            raise UserError(_('No desk phone is assigned to you. Ask your administrator to '
                              'set one in your user preferences (VoIP tab).'))
        formatted = self.create_and_format(phone_number, 'outgoing', partner_id, res_model,
                                           res_id, activity_id)
        call = self.browse(formatted['id'])
        call.sudo().write({'source': 'desk_phone', 'desk_phone_id': phone.id})
        phone_sudo = phone.sudo()
        if phone_sudo.dial_from == 'browser':
            return {'call': call._format(), 'browser_url': phone_sudo._browser_dial_url(call.phone_number)}
        # A refusal raises a UserError, which rolls the new call back too.
        phone_sudo._gs_dial(call.phone_number)
        call._external_sync()
        return {'call': call._format(), 'browser_url': False}

    @api.model
    def desk_dial_code(self, code):
        """Dial a PBX feature code (queue log-in/out) on the desk phone,
        without logging it as a call."""
        phone = self.env.user.dotbd_voip_desk_phone_id
        if not phone:
            raise UserError(_('No desk phone is assigned to you.'))
        phone.sudo()._gs_dial(code)
        return True

    @api.model
    def desk_operation(self, command, call_id=False):
        if command not in ('endcall', 'holdcall', 'acceptcall', 'rejectcall', 'cancel'):
            raise UserError(_('Unknown phone command.'))
        phone = self.env.user.dotbd_voip_desk_phone_id
        if not phone:
            raise UserError(_('No desk phone is assigned to you.'))
        if command == 'endcall' and call_id:
            call = self.browse(call_id).exists()
            call.ensure_one()
            call._check_own()
            if call.source != 'desk_phone' or call.desk_phone_id != phone:
                raise UserError(_('This call is not on your assigned desk phone.'))
            if call.state in OPEN_STATES and call.state != 'ongoing':
                lines = phone.sudo()._gs_request('api-get_line_status')
                connected = any(
                    isinstance(line, dict) and str(line.get('state', '')).lower() == 'connected'
                    for line in (lines if isinstance(lines, list) else [])
                )
                if connected:
                    # The phone is the source of truth when its Action URL
                    # notifications have not reached Odoo.
                    call.action_start()
        phone.sudo()._gs_operation(command)
        return True
