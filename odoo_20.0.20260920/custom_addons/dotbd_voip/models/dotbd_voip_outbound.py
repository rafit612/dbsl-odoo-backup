# -*- coding: utf-8 -*-
"""Admin-gated outbound customer notifications over a managed Asterisk trunk."""
import base64
import json
import re
from datetime import datetime, timedelta
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

import babel.dates
import pytz
from markupsafe import Markup, escape

import odoo
from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError
from odoo.tools.binary import BinaryBytes

from .utils import AiProvidersCoolingDown, api_request, clean_number, translated_company_name


class DotbdVoipOutboundCall(models.Model):
    _name = 'dotbd.voip.outbound.call'
    _description = 'AI Outbound Customer Call'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc, id desc'

    name = fields.Char(required=True, tracking=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company, index=True)
    partner_id = fields.Many2one('res.partner', string='Customer', index=True)
    phone_number = fields.Char(required=True, index=True)
    event_type = fields.Selection([
        ('order_verification', 'Website Order Verification'),
        ('order_confirmation', 'Sales Order Confirmation'),
        ('sale_lifecycle', 'Quotation / Order Follow-up'),
        ('appointment_confirmation', 'Appointment Confirmation'),
        ('delivery_update', 'Delivery Update'),
        ('invoice_reminder', 'Overdue Invoice Reminder'),
    ], required=True, index=True, tracking=True)
    source_ref = fields.Reference(selection='_selection_sources', string='Source Document')
    event_key = fields.Char(required=True, index=True, copy=False)
    scheduled_at = fields.Datetime(string='Scheduled At', index=True, copy=False)
    pending_reason = fields.Char(string='Pending Reason', readonly=True, copy=False,
                                 help='Explains why this call is waiting, including its next scheduled time.')
    force_send = fields.Boolean(string='Force Send Once', readonly=True, copy=False)
    script_text = fields.Text(readonly=True, copy=False)
    call_language = fields.Selection([('bn', 'Bengali'), ('en', 'English')], readonly=True, copy=False)
    opening_prompt_id = fields.Many2one('dotbd.voip.audio.prompt', readonly=True, copy=False,
                                        ondelete='set null', check_company=True)
    closing_prompt_id = fields.Many2one('dotbd.voip.audio.prompt', readonly=True, copy=False,
                                        ondelete='set null', check_company=True)
    audio_uses_cached_bookends = fields.Boolean(readonly=True, copy=False)
    audio_binary = fields.Binary(string='Generated Call Audio', attachment=True, readonly=True, copy=False)
    audio_filename = fields.Char(readonly=True, copy=False)
    state = fields.Selection([
        ('queued', 'Waiting for Speech Generation'),
        ('ready', 'Ready to Call'), ('sent', 'Call Started'),
        ('completed', 'Call Completed'),
        ('failed', 'Failed'), ('cancelled', 'Cancelled'), ('done', 'Done Manually'),
    ], default='queued', required=True, index=True, tracking=True, readonly=True)
    attempt_count = fields.Integer(default=0, readonly=True, copy=False)
    last_error = fields.Text(readonly=True, copy=False)
    error_title = fields.Char(compute='_compute_error_help', string='What happened')
    error_help = fields.Text(compute='_compute_error_help', string='How to fix it')
    error_needs_settings = fields.Boolean(compute='_compute_error_help')
    call_started = fields.Datetime(readonly=True, copy=False)
    call_finished_at = fields.Datetime(string='Call Finished', readonly=True, copy=False)
    external_call_id = fields.Char(string='Vapi Call ID', readonly=True, copy=False, index=True)
    external_call_status = fields.Char(string='Vapi Status', readonly=True, copy=False)
    external_transcript = fields.Text(string='Vapi Transcript', readonly=True, copy=False)
    external_recording_attachment_id = fields.Many2one(
        'ir.attachment', string='Vapi Recording', readonly=True, copy=False, ondelete='set null')
    recording_attachment_id = fields.Many2one(
        'ir.attachment', string='Asterisk Recording', readonly=True, copy=False, ondelete='set null')
    external_synced_at = fields.Datetime(readonly=True, copy=False)
    verification_status = fields.Selection([
        ('not_required', 'Not Required'), ('pending', 'Awaiting Customer'),
        ('confirmed', 'Customer Confirmed'), ('review', 'Needs Review'),
        ('no_response', 'No Key Pressed'),
    ], default='not_required', readonly=True, copy=False, tracking=True)
    verification_digit = fields.Selection([
        ('1', 'Confirm Order'), ('2', 'Not My Order'),
    ], readonly=True, copy=False)
    quotation_decision = fields.Selection([
        ('not_applicable', 'Not Applicable'), ('pending', 'Awaiting Clear Answer'),
        ('confirmed', 'Quotation Confirmed'), ('cancelled', 'Quotation Cancelled'),
        ('review', 'Needs Staff Review'), ('no_response', 'No Clear Answer'),
    ], string='Quotation Voice Decision', default='not_applicable', readonly=True,
        copy=False, tracking=True)
    appointment_decision = fields.Selection([
        ('not_applicable', 'Not Applicable'), ('pending', 'Awaiting Clear Answer'),
        ('confirmed', 'Appointment Confirmed'), ('cancelled', 'Appointment Declined'),
        ('review', 'Needs Staff Review'), ('no_response', 'No Clear Answer'),
    ], string='Appointment Voice Decision', default='not_applicable', readonly=True,
        copy=False, tracking=True)
    invoice_count = fields.Integer(string='Overdue Invoices', readonly=True, copy=False)
    invoice_due_total = fields.Monetary(string='Total Due', currency_field='invoice_currency_id',
                                        readonly=True, copy=False)
    invoice_currency_id = fields.Many2one('res.currency', readonly=True, copy=False)

    _event_key_unique = models.Constraint('UNIQUE(event_key)', 'This automated call already exists.')

    @api.model_create_multi
    def create(self, vals_list):
        """Space new automated calls apart so the PBX sees a queue, not a burst."""
        last_by_company = {}
        for vals in vals_list:
            company = self.env['res.company'].browse(vals.get('company_id') or self.env.company.id)
            if not company.dotbd_voip_outbound_spacing_enabled:
                continue
            if company.id not in last_by_company:
                last = self.sudo().search([
                    ('company_id', '=', company.id), ('state', 'in', ('queued', 'ready')),
                    ('scheduled_at', '!=', False)], order='scheduled_at desc', limit=1)
                last_by_company[company.id] = last.scheduled_at
            gap = timedelta(minutes=max(1, company.dotbd_voip_outbound_spacing_minutes or 2))
            base = fields.Datetime.to_datetime(vals.get('scheduled_at')) or fields.Datetime.now()
            previous = last_by_company[company.id]
            vals['scheduled_at'] = max(base, previous + gap) if previous else base
            last_by_company[company.id] = vals['scheduled_at']
        return super().create(vals_list)

    @api.model
    def _selection_sources(self):
        choices = []
        for model, label in (('sale.order', _('Sales Order')), ('stock.picking', _('Delivery')),
                             ('account.move', _('Customer Invoice')),
                             ('calendar.event', _('Appointment'))):
            if model in self.env:
                choices.append((model, label))
        return choices

    @api.model
    def _can_manage(self):
        if not self.env.user.has_group('dotbd_voip.group_voip_manager'):
            raise AccessError(_('Only a VoIP administrator can manage automated outbound calls.'))

    @api.model
    def _create_event_once(self, company, event_type, source, key, partner=None, extra_values=None):
        # ASVS V2.2/V2.3: reject uncallable numbers and use a stable unique key to prevent replayed cron events.
        partner = partner or (source.partner_id if source and 'partner_id' in source._fields else False)
        if not source or not partner:
            return self.browse()
        phone = clean_number((partner.mobile if 'mobile' in partner._fields else False)
                             or partner.phone or '')
        if len(re.sub(r'\D', '', phone)) < 8:
            return self.browse()
        existing = self.search([('event_key', '=', key)], limit=1)
        if existing:
            return existing
        record = self.create({
            'name': _('%(kind)s: %(source)s',
                      kind=dict(self._fields['event_type'].selection).get(event_type, event_type),
                      source=source.display_name),
            'company_id': company.id, 'partner_id': partner.id, 'phone_number': phone,
            'event_type': event_type, 'source_ref': f'{source._name},{source.id}', 'event_key': key,
            'verification_status': 'pending' if event_type == 'order_verification' else 'not_required',
            'quotation_decision': (
                'pending' if event_type == 'sale_lifecycle'
                and company.dotbd_voip_outbound_quote_voice_confirmation else 'not_applicable'),
            'appointment_decision': (
                'pending' if event_type == 'appointment_confirmation'
                and company.dotbd_voip_outbound_appointment_voice_confirmation else 'not_applicable'),
            **(extra_values or {}),
        })
        if hasattr(source, 'message_post'):
            detail = (_('The AI will ask the customer to confirm or cancel this draft quotation by voice. ')
                      if record.quotation_decision == 'pending' else
                      _('The AI will ask the attendee to confirm or decline this appointment by voice. ')
                      if record.appointment_decision == 'pending' else '')
            source.message_post(body=_('%(detail)sCustomer notification call queued in VoIP: %(call)s',
                                       detail=detail, call=record.display_name))
        return record

    def _is_human_internal_creator(self, source):
        creator = source.create_uid
        root_user = self.env.ref('base.user_root', raise_if_not_found=False)
        return bool(creator and creator.active and not creator.share
                    and (not root_user or creator != root_user))

    @api.model
    def _scan_order_progress(self, company, recent, settled_before, delay_minutes):
        """One more call when a followed order is delivered or invoiced later.

        The call always reads the order's current delivery, invoice and due
        status, so a call that is still waiting already covers the change.
        """
        now = fields.Datetime.now()
        stages = []
        if 'stock.picking' in self.env:
            for picking in self.env['stock.picking'].sudo().with_company(company).search([
                    ('company_id', '=', company.id), ('state', '=', 'done'),
                    ('picking_type_code', '=', 'outgoing'), ('date_done', '>=', recent),
                    ('date_done', '<=', settled_before), ('sale_id', '!=', False)], order='id', limit=1000):
                stages.append((picking.sale_id, f'delivered:{picking.id}', picking.date_done,
                               _('Delivery update: %s', picking.sale_id.name)))
        if 'account.move' in self.env:
            for move in self.env['account.move'].sudo().with_company(company).search([
                    ('company_id', '=', company.id), ('state', '=', 'posted'),
                    ('move_type', '=', 'out_invoice'), ('create_date', '>=', recent),
                    ('create_date', '<=', settled_before)], order='id', limit=1000):
                for order in move.invoice_line_ids.sale_line_ids.order_id:
                    stages.append((order, f'invoiced:{move.id}', move.create_date,
                                   _('Invoice update: %(invoice)s (%(order)s)',
                                     invoice=move.name, order=order.name)))
        for order, stage_key, happened_at, title in stages:
            if order.state not in ('sale', 'done') or not self._is_human_internal_creator(order):
                continue
            calls = self.search([('event_type', '=', 'sale_lifecycle'),
                                 ('source_ref', '=', f'sale.order,{order.id}')])
            if not calls or calls.filtered(lambda job: job.state in ('queued', 'ready', 'sent')):
                continue    # never followed, or a waiting call will say it
            last_call = max(calls.filtered(lambda job: job.state == 'completed').mapped(
                lambda job: job.call_finished_at or job.write_date), default=False)
            if last_call and last_call >= happened_at:
                continue    # the customer already heard this status
            job = self._create_event_once(
                company, 'sale_lifecycle', order, f'sale.order:{order.id}:{stage_key}',
                extra_values={'scheduled_at': now + timedelta(minutes=delay_minutes),
                              'quotation_decision': 'not_applicable'})
            if job and job.event_key == f'sale.order:{order.id}:{stage_key}':
                job.name = title

    @api.model
    def _scan_source_events(self, company):
        now = fields.Datetime.now()
        recent = now - timedelta(days=2)
        delay_minutes = max(0, company.dotbd_voip_outbound_delay_minutes or 0)
        settled_before = now - timedelta(minutes=delay_minutes)
        if company.dotbd_voip_outbound_quote_followup and 'sale.order' in self.env:
            order_domain = [
                ('company_id', '=', company.id), ('state', 'in', ('draft', 'sent', 'sale', 'done')),
                ('create_date', '>=', recent),
            ]
            if 'website_id' in self.env['sale.order']._fields:
                order_domain.append(('website_id', '=', False))
            orders = self.env['sale.order'].sudo().with_company(company).search(
                order_domain, order='id', limit=1000)
            for order in orders:
                if self._is_human_internal_creator(order):
                    self._create_event_once(company, 'sale_lifecycle', order,
                                            f'sale.order:{order.id}:customer_lifecycle',
                                            extra_values={
                                                'scheduled_at': (order.create_date or now) + timedelta(minutes=delay_minutes),
                                            })
            self._scan_order_progress(company, recent, settled_before, delay_minutes)
        if company.dotbd_voip_outbound_order_confirmation and not company.dotbd_voip_outbound_quote_followup and 'sale.order' in self.env:
            order_domain = [
                ('company_id', '=', company.id), ('state', '=', 'sale'), ('date_order', '>=', recent),
            ]
            if (company.dotbd_voip_outbound_order_verification
                    and 'website_id' in self.env['sale.order']._fields):
                order_domain.append(('website_id', '=', False))
            orders = self.env['sale.order'].sudo().with_company(company).search(
                order_domain, order='id', limit=1000)
            for order in orders:
                self._create_event_once(company, 'order_confirmation', order,
                                        f'sale.order:{order.id}:confirmed')
        if (company.dotbd_voip_outbound_order_verification and 'sale.order' in self.env
                and 'website_id' in self.env['sale.order']._fields):
            orders = self.env['sale.order'].sudo().with_company(company).search([
                ('company_id', '=', company.id), ('website_id', '!=', False),
                ('state', 'in', ('draft', 'sent', 'sale')), ('create_date', '>=', recent),
            ], order='id', limit=1000)
            for order in orders:
                self._create_event_once(company, 'order_verification', order,
                                        f'sale.order:{order.id}:website_verification')
        if company.dotbd_voip_outbound_delivery_update and not company.dotbd_voip_outbound_quote_followup and 'stock.picking' in self.env:
            deliveries = self.env['stock.picking'].sudo().with_company(company).search([
                ('company_id', '=', company.id), ('state', '=', 'done'),
                ('picking_type_code', '=', 'outgoing'), ('date_done', '>=', recent),
            ], order='id', limit=1000)
            for delivery in deliveries:
                self._create_event_once(company, 'delivery_update', delivery,
                                        f'stock.picking:{delivery.id}:done',
                                        extra_values={
                                            'scheduled_at': (delivery.date_done or now) + timedelta(minutes=delay_minutes),
                                        })
        if (company.dotbd_voip_outbound_appointment_confirmation
                and 'calendar.event' in self.env):
            meetings = self.env['calendar.event'].sudo().with_company(company).search([
                ('active', '=', True), ('create_date', '>=', recent),
                ('create_date', '<=', settled_before), ('start', '>=', now),
            ], order='id', limit=1000)
            for meeting in meetings:
                if not self._is_human_internal_creator(meeting):
                    continue
                attendees = meeting.partner_ids.filtered(
                    lambda partner: not partner.user_ids
                    and ((partner.mobile if 'mobile' in partner._fields else False) or partner.phone))
                if attendees:
                    self._create_event_once(
                        company, 'appointment_confirmation', meeting,
                        f'calendar.event:{meeting.id}:customer_confirmation',
                        partner=attendees[0], extra_values={
                            'scheduled_at': (meeting.create_date or now) + timedelta(minutes=delay_minutes),
                        })
        if company.dotbd_voip_outbound_invoice_reminder and 'account.move' in self.env:
            today = fields.Date.context_today(self)
            invoice_domain = [
                ('company_id', '=', company.id), ('state', '=', 'posted'),
                ('move_type', '=', 'out_invoice'), ('payment_state', 'not in', ['paid', 'reversed']),
                ('invoice_date_due', '<', today), ('amount_residual', '>', 0),
            ]
            invoice_groups = self.env['account.move'].sudo().with_company(company)._read_group(
                invoice_domain, groupby=['partner_id', 'currency_id'],
                aggregates=['id:recordset', 'amount_residual:sum', '__count'])
            period = (today.strftime('%G-W%V') if company.dotbd_voip_outbound_invoice_frequency == 'weekly'
                      else today.strftime('%Y-%m'))
            period_start_date = (today - timedelta(days=today.weekday())
                                 if company.dotbd_voip_outbound_invoice_frequency == 'weekly'
                                 else today.replace(day=1))
            period_start = fields.Datetime.to_datetime(period_start_date)
            groups = {}
            for partner, currency, invoices, amount, count in invoice_groups:
                summary = groups.setdefault(partner.id, {
                    'partner': partner, 'first_invoice': self.env['account.move'],
                    'count': 0, 'amounts': {},
                })
                summary['first_invoice'] = summary['first_invoice'] or invoices[:1]
                summary['count'] += count
                summary['amounts'][currency.id] = amount
            for partner_id, summary in groups.items():
                first_invoice = summary['first_invoice']
                total_due = sum(
                    self.env['res.currency'].browse(currency_id)._convert(
                        amount, company.currency_id, company, today)
                    for currency_id, amount in summary['amounts'].items())
                event_key = f'company:{company.id}:invoice:partner:{partner_id}:overdue:{period}'
                values = {
                    'invoice_count': summary['count'],
                    'invoice_due_total': total_due,
                    'invoice_currency_id': company.currency_id.id,
                    'source_ref': f'account.move,{first_invoice.id}',
                }
                # An order call that is waiting, or was made this period, already
                # tells this customer what is due: do not ring twice for it.
                order_calls = self.search([
                    ('company_id', '=', company.id), ('event_type', '=', 'sale_lifecycle'),
                    ('partner_id.commercial_partner_id', '=', summary['partner'].commercial_partner_id.id),
                    '|', ('state', 'in', ('queued', 'ready', 'sent')),
                    '&', ('state', '=', 'completed'), ('write_date', '>=', period_start)])
                if any(call._source_record() and call._source_record()._name == 'sale.order'
                       and call._source_record().state in ('sale', 'done') for call in order_calls):
                    self.search([
                        ('company_id', '=', company.id), ('event_type', '=', 'invoice_reminder'),
                        ('partner_id', '=', partner_id), ('state', 'in', ('queued', 'ready')),
                    ]).write({'state': 'cancelled'})
                    continue
                same_period = self.search([
                    ('company_id', '=', company.id), ('event_type', '=', 'invoice_reminder'),
                    ('partner_id', '=', partner_id),
                    ('create_date', '>=', period_start), ('state', '!=', 'cancelled'),
                ], order='id')
                sent = same_period.filtered(lambda job: job.state in ('sent', 'completed'))
                if sent:
                    same_period.filtered(lambda job: job.state in ('queued', 'ready')).write(
                        {'state': 'cancelled'})
                    continue
                pending = same_period.filtered(lambda job: job.state in ('queued', 'ready'))
                canonical = pending.filtered(lambda job: job.event_key == event_key)[:1] or pending[:1]
                if canonical:
                    if canonical.event_key != event_key:
                        canonical.event_key = event_key
                    current_source = canonical._source_record()
                    expected_source_model, expected_source_id = values['source_ref'].split(',', 1)
                    changed = (
                        canonical.invoice_count != values['invoice_count']
                        or canonical.invoice_due_total != values['invoice_due_total']
                        or canonical.invoice_currency_id.id != values['invoice_currency_id']
                        or not current_source
                        or current_source._name != expected_source_model
                        or current_source.id != int(expected_source_id)
                    )
                    update = dict(values)
                    if not canonical.scheduled_at:
                        update['scheduled_at'] = now + timedelta(minutes=delay_minutes)
                    if changed:
                        update.update({'state': 'queued', 'script_text': False,
                                       'audio_binary': False, 'audio_filename': False})
                    if update:
                        canonical.write(update)
                    (pending - canonical).write({'state': 'cancelled'})
                    continue
                self._create_event_once(
                    company, 'invoice_reminder', first_invoice, event_key,
                    partner=summary['partner'], extra_values={
                        **values, 'scheduled_at': now + timedelta(minutes=delay_minutes),
                    })

    def _dashboard_stage_summary(self):
        """Return current source stages for the manager-only call queue dashboard."""
        self.ensure_one()
        source = self._source_record()
        if not source:
            return _('Source document unavailable')
        if source._name == 'sale.order':
            state_labels = {
                'draft': _('Quotation draft'), 'sent': _('Quotation sent'),
                'sale': _('Sales order confirmed'), 'done': _('Sales order locked'),
                'cancel': _('Cancelled'),
            }
            stages = [state_labels.get(source.state, source.state)]
            invoices = source.invoice_ids.filtered(
                lambda invoice: invoice.move_type == 'out_invoice') if 'invoice_ids' in source._fields else []
            if invoices:
                invoice_states = set()
                for invoice in invoices:
                    if invoice.state != 'posted':
                        invoice_states.add(_('Draft invoice'))
                    elif invoice.payment_state == 'paid':
                        invoice_states.add(_('Invoice paid'))
                    elif invoice.payment_state in ('partial', 'in_payment'):
                        invoice_states.add(_('Invoice partially paid'))
                    else:
                        invoice_states.add(_('Invoice due'))
                stages.extend(sorted(invoice_states))
            pickings = source.picking_ids.filtered(
                lambda picking: picking.picking_type_code == 'outgoing') if 'picking_ids' in source._fields else []
            if pickings:
                picking_states = set()
                for picking in pickings:
                    picking_states.add({
                        'waiting': _('Delivery waiting'), 'confirmed': _('Delivery confirmed'),
                        'assigned': _('Delivery ready'), 'done': _('Delivered'),
                        'cancel': _('Delivery cancelled'),
                    }.get(picking.state, picking.state))
                stages.extend(sorted(picking_states))
            return ' · '.join(stages)
        if source._name == 'account.move':
            if source.state != 'posted':
                return _('Invoice draft')
            return {
                'paid': _('Invoice paid'), 'partial': _('Invoice partially paid'),
                'in_payment': _('Invoice payment in progress'),
            }.get(source.payment_state, _('Invoice due'))
        if source._name == 'stock.picking':
            return {
                'waiting': _('Delivery waiting'), 'confirmed': _('Delivery confirmed'),
                'assigned': _('Delivery ready'), 'done': _('Delivered'),
                'cancel': _('Delivery cancelled'),
            }.get(source.state, source.state)
        return source.display_name

    def _automation_enabled(self, company, event_type):
        flags = {
            'order_verification': company.dotbd_voip_outbound_order_verification,
            'order_confirmation': company.dotbd_voip_outbound_order_confirmation
            and not company.dotbd_voip_outbound_quote_followup,
            'sale_lifecycle': company.dotbd_voip_outbound_quote_followup,
            'appointment_confirmation': company.dotbd_voip_outbound_appointment_confirmation,
            'delivery_update': company.dotbd_voip_outbound_delivery_update
            and not company.dotbd_voip_outbound_quote_followup,
            'invoice_reminder': company.dotbd_voip_outbound_invoice_reminder,
        }
        return bool(flags.get(event_type, False))

    def _refresh_invoice_summary(self):
        self.ensure_one()
        today = fields.Date.context_today(self)
        invoice_groups = self.env['account.move'].sudo().with_company(self.company_id)._read_group([
            ('company_id', '=', self.company_id.id), ('partner_id', '=', self.partner_id.id),
            ('state', '=', 'posted'),
            ('move_type', '=', 'out_invoice'), ('payment_state', 'not in', ['paid', 'reversed']),
            ('invoice_date_due', '<', today), ('amount_residual', '>', 0),
        ], groupby=['currency_id'], aggregates=['amount_residual:sum', '__count'])
        if not invoice_groups:
            return False
        total = sum(
            currency._convert(amount, self.company_id.currency_id, self.company_id, today)
            for currency, amount, _count in invoice_groups)
        count = sum(group_count for _currency, _amount, group_count in invoice_groups)
        self.write({
            'invoice_count': count,
            'invoice_due_total': total,
            'invoice_currency_id': self.company_id.currency_id.id,
        })
        return True

    def _source_record(self):
        self.ensure_one()
        # Odoo Reference fields are returned as a recordset by the ORM; the
        # stored "model,id" string is only the database/cache representation.
        source = self.source_ref
        return source.sudo().exists() if source else False

    def _order_status_sentences(self, order, is_bangla):
        """Delivery, invoice payment and earlier dues of a confirmed order, as spoken sentences."""
        if not order or order._name != 'sale.order' or order.state not in ('sale', 'done'):
            return ''
        parts = []
        currency = order.currency_id
        if 'picking_ids' in order._fields:
            deliveries = order.picking_ids.filtered(
                lambda picking: picking.picking_type_code == 'outgoing' and picking.state != 'cancel')
            done = deliveries.filtered(lambda picking: picking.state == 'done')
            if deliveries and len(done) == len(deliveries):
                parts.append('পণ্য ডেলিভারি সম্পন্ন হয়েছে।' if is_bangla else 'The delivery is complete.')
            elif done:
                parts.append('পণ্যের একটি অংশ ডেলিভারি হয়েছে, বাকি অংশ প্রক্রিয়াধীন।' if is_bangla
                             else 'Part of the order has been delivered; the rest is being prepared.')
            elif deliveries:
                parts.append('পণ্য এখনো ডেলিভারি হয়নি, প্রক্রিয়াধীন আছে।' if is_bangla
                             else 'The delivery has not been made yet; it is being prepared.')
        if 'invoice_ids' not in order._fields:
            return ' '.join(parts) + (' ' if parts else '')
        invoices = order.invoice_ids.filtered(
            lambda move: move.state == 'posted' and move.move_type == 'out_invoice')
        order_due = 0.0
        if invoices:
            billed = sum(invoices.mapped('amount_total'))
            order_due = currency.round(sum(invoices.mapped('amount_residual')))
            paid = currency.round(billed - order_due)
            if order_due <= 0:
                parts.append(f'এই অর্ডারের ইনভয়েস {currency.format(billed)} সম্পূর্ণ পরিশোধিত।' if is_bangla
                             else f'The invoice of {currency.format(billed)} for this order is fully paid.')
            elif paid > 0:
                parts.append(
                    f'এই অর্ডারের ইনভয়েস {currency.format(billed)}; {currency.format(paid)} পরিশোধ হয়েছে, '
                    f'{currency.format(order_due)} বাকি আছে।' if is_bangla else
                    f'The invoice for this order is {currency.format(billed)}; {currency.format(paid)} is paid '
                    f'and {currency.format(order_due)} is still due.')
            else:
                parts.append(
                    f'এই অর্ডারের ইনভয়েস {currency.format(billed)} এখনো পরিশোধ হয়নি।' if is_bangla else
                    f'The invoice of {currency.format(billed)} for this order has not been paid yet.')
        # Earlier unpaid invoices are said on their own, never mixed into this order.
        partner = order.partner_id.commercial_partner_id
        earlier = self.env['account.move'].sudo().search([
            ('company_id', '=', order.company_id.id), ('state', '=', 'posted'),
            ('move_type', '=', 'out_invoice'), ('payment_state', 'not in', ['paid', 'reversed', 'in_payment']),
            ('commercial_partner_id', '=', partner.id), ('amount_residual', '>', 0),
            ('id', 'not in', order.invoice_ids.ids)])
        if earlier:
            today = fields.Date.context_today(self)
            earlier_due = currency.round(sum(
                move.currency_id._convert(move.amount_residual, currency, order.company_id, today)
                for move in earlier))
            count = len(earlier)
            parts.append(
                f'এছাড়া আগের {count}টি ইনভয়েসে {currency.format(earlier_due)} বাকি আছে।' if is_bangla else
                f'Separately, {count} earlier invoice(s) have {currency.format(earlier_due)} outstanding.')
            if order_due > 0:
                total_due = currency.format(currency.round(order_due + earlier_due))
                parts.append(f'সব মিলিয়ে মোট বাকি {total_due}।' if is_bangla
                             else f'In total {total_due} is due.')
        return ' '.join(parts) + (' ' if parts else '')

    def _order_items_summary(self, source):
        """Summarize sale, invoice, and delivery items with explicit variant attributes."""
        if not source:
            return ''
        pieces = []
        if source._name == 'sale.order':
            lines = source.order_line
        elif source._name == 'account.move':
            lines = source.invoice_line_ids
        elif source._name == 'stock.picking':
            lines = source.move_ids
        else:
            return ''
        currency = source.currency_id if 'currency_id' in source._fields else self.company_id.currency_id
        for line in lines.filtered(lambda item: not getattr(item, 'display_type', False))[:12]:
            if source._name == 'stock.picking':
                quantity = (getattr(line, 'quantity', 0) or getattr(line, 'product_uom_qty', 0))
            else:
                quantity = getattr(line, 'quantity', 0) or getattr(line, 'product_uom_qty', 0)
            if not quantity and not getattr(line, 'price_total', 0):
                continue
            product = line.product_id
            # Odoo 20 stock moves have no `name`; sale lines do.
            raw_description = (getattr(line, 'name', None) if 'name' in line._fields
                               else getattr(line, 'description_picking', None))
            line_description = raw_description if isinstance(raw_description, str) else ''
            variant_values = product.product_template_attribute_value_ids if product else []
            labeled_attributes = ', '.join(
                f'{value.attribute_id.name}: {value.name}' for value in variant_values
                if value.attribute_id and value.attribute_id.create_variant != 'no_variant')
            product_label = (product.product_tmpl_id.name or product.name) if product else ''
            if product_label and labeled_attributes:
                product_label = f'{product_label} ({labeled_attributes})'
            is_discount_line = bool(
                (getattr(line, 'price_total', 0) or 0) < 0
                and ('discount' in f'{product_label} {line_description}'.casefold()
                     or 'ডিসকাউন্ট' in f'{product_label} {line_description}')
            )
            if is_discount_line or (hasattr(line, '_is_global_discount') and line._is_global_discount()):
                continue
            product_name = product_label or line_description.strip(' -\n') or _('item')
            description = ''
            if product_label:
                for label in (product_label, product.name):
                    if label and label in line_description:
                        description = line_description.replace(label, '', 1).strip(' -\n')
                        break
            uom_field = getattr(line, 'product_uom_id', False) or getattr(line, 'product_uom', False)
            uom = uom_field.name if uom_field else ''
            item = f'{quantity:g} {uom} {product_name}'.strip()
            if description and description != product_name and line._name != 'stock.move':
                # A delivery move's description is the product's own picking text.
                item += f' ({description[:300]})'
            discount = getattr(line, 'discount', 0) or 0
            if discount and hasattr(line, 'price_unit') and hasattr(line, 'price_subtotal'):
                saved = currency.round(line.price_unit * quantity * discount / 100.0)
                item += _('; %(percent)s%% discount, saving %(saving)s; line after discount %(subtotal)s',
                          percent=f'{discount:g}', saving=currency.format(saved),
                          subtotal=currency.format(line.price_subtotal))
            pieces.append(item)
        return '; '.join(pieces)

    def _order_discount_summary(self, source):
        """Return totals before discounts, discount amount, and final total."""
        if not source or source._name != 'sale.order':
            return {'before': '', 'discount': '', 'after': ''}
        currency = source.currency_id
        discount_total = 0.0
        for line in source.order_line.filtered(lambda item: not item.display_type):
            line_label = f'{line.product_id.name if line.product_id else ""} {line.name or ""}'.casefold()
            is_global_discount = hasattr(line, '_is_global_discount') and line._is_global_discount()
            if line.price_total < 0 and (
                    is_global_discount or 'discount' in line_label or 'ডিসকাউন্ট' in line_label):
                discount_total += abs(line.price_total)
            elif line.discount:
                base = line._prepare_base_line_for_taxes_computation(discount=0)
                self.env['account.tax']._add_tax_details_in_base_line(base, line.company_id or self.env.company)
                self.env['account.tax']._round_base_lines_tax_details([base], line.company_id or self.env.company)
                undiscounted = base['tax_details']['total_included_currency']
                discount_total += max(undiscounted - line.price_total, 0.0)
        discount_total = currency.round(discount_total)
        after = currency.round(source.amount_total)
        return {'before': currency.format(after + discount_total),
                'discount': currency.format(discount_total), 'after': currency.format(after)}

    def _call_script_legacy(self):
        self.ensure_one()
        company = self.company_id
        source = self._source_record()
        company_en = (company.name if company.dotbd_voip_ai_company_name_from_odoo
                      else company.dotbd_voip_ai_company_name_en or company.name)
        company_bn = (translated_company_name(company, 'bn_BD') if company.dotbd_voip_ai_company_name_from_odoo
                      else company.dotbd_voip_ai_company_name_bn or company_en)
        is_bangla = self._call_language() == 'bn'
        company_name = company_bn if is_bangla else company_en
        customer = self.partner_id.name or ''
        reference = source.name if source and 'name' in source._fields else self.name
        if self.event_type == 'order_verification':
            if is_bangla:
                return (f'আসসালামু আলাইকুম। {company_name} থেকে বলছি। এই নম্বর ব্যবহার করে একটি অনলাইন অর্ডার '
                        'পেয়েছি। অর্ডারটি আপনি করে থাকলে নিশ্চিত করতে ১ চাপুন। '
                        'আপনি অর্ডারটি না করলে ২ চাপুন, আমাদের টিম যাচাই করবে।')
            return (f'Hello. This is {company_name}. We received an online order using this phone number. '
                    'Press 1 if you placed an order. Press 2 if you do not '
                    'recognize it so our team can review it.')
        if self.event_type == 'sale_lifecycle':
            items = self._order_items_summary(source)
            amounts = self._order_discount_summary(source)
            ask_to_confirm = bool(
                source and source.state in ('draft', 'sent')
                and self.company_id.dotbd_voip_outbound_quote_voice_confirmation)
            total = source.currency_id.format(source.amount_total) if source else ''
            if ask_to_confirm:
                template = (company.dotbd_voip_outbound_quote_prompt_bn if is_bangla
                            else company.dotbd_voip_outbound_quote_prompt_en)
                try:
                    question = (template or '').format_map({
                        'customer': customer, 'company': company_name, 'reference': reference,
                        'items': items or _('the selected products'), 'total': total,
                    }).strip()
                except (KeyError, ValueError) as error:
                    raise UserError(_('Quotation voice question has an invalid placeholder: %s', error))
                if is_bangla:
                    return (f'আসসালামু আলাইকুম {customer}, {company_name} থেকে বলছি। '
                            f'আপনার quotation-এ আছে: {items or "আপনার নির্বাচিত পণ্য"}। '
                            f'ছাড়ের আগে {amounts["before"]}, ছাড় {amounts["discount"]}, '
                            f'ছাড়ের পরে সর্বমোট {amounts["after"]}। '
                            f'{question} আপনার স্পষ্ট হ্যাঁ না পাওয়া পর্যন্ত order confirm হবে না.')
                return (f'Hello {customer}, this is {company_name} calling about quotation {reference}. '
                        f'It contains {items or "your selected items"}. Before discount: {amounts["before"]}; '
                        f'discount: {amounts["discount"]}; total after discount: {amounts["after"]}. {question} '
                        'We will not change the order unless you clearly confirm.')
            status = self._order_status_sentences(source, is_bangla)
            if is_bangla:
                stage = ('একটি খসড়া কোটেশন' if not source or source.state in ('draft', 'sent')
                         else 'একটি নিশ্চিত অর্ডার')
                return (f'আসসালামু আলাইকুম {customer}, {company_name} থেকে বলছি। '
                        f'আপনার {reference} বর্তমানে {stage} হিসেবে আছে। '
                        f'পণ্যের তালিকা: {items or "আপনার অর্ডারের পণ্যসমূহ"}। '
                        f'সর্বমোট {total}। {status}'
                        'কোনো পরিবর্তন বা সহায়তা চাইলে আমাদের প্রতিনিধির সঙ্গে কথা বলতে বলুন। ধন্যবাদ।')
            stage = ('a draft quotation' if not source or source.state in ('draft', 'sent')
                     else 'a confirmed sales order')
            return (f'Hello {customer}. This is {company_name} calling about {reference}. '
                    f'Our latest record shows {stage}. The items are: {items or "the items on your order"}. '
                    f'The total is {total}. {status}'
                    'If you need a change or help, ask to speak with our team. Thank you.')
        if self.event_type == 'appointment_confirmation':
            appointment_name = source.name if source and source.name else _('your appointment')
            appointment_time = ''
            if source and source.start:
                # The cron user has no time zone of its own: speak the company's calling time zone.
                try:
                    zone = pytz.timezone(self.company_id.dotbd_voip_outbound_timezone or 'Asia/Dhaka')
                except pytz.UnknownTimeZoneError:
                    zone = pytz.utc
                local_start = pytz.utc.localize(source.start).astimezone(zone)
                if is_bangla:
                    appointment_time = babel.dates.format_datetime(
                        local_start, "EEEE, d MMMM, h:mm a", locale='bn')
                else:
                    appointment_time = local_start.strftime('%A, %d %B at %I:%M %p')
            location = source.location if source and 'location' in source._fields else ''
            kind = ', '.join(source.categ_ids.mapped('name')) if source and 'categ_ids' in source._fields else ''
            ask_to_confirm = bool(
                source and self.appointment_decision == 'pending'
                and self.company_id.dotbd_voip_outbound_appointment_voice_confirmation)
            template = (self.company_id.dotbd_voip_outbound_appointment_prompt_bn if is_bangla
                        else self.company_id.dotbd_voip_outbound_appointment_prompt_en)
            try:
                question = (template or '').format_map({
                    'customer': customer, 'company': company_name, 'appointment': appointment_name,
                    'appointment_time': appointment_time, 'location': location or _('not specified'),
                }).strip()
            except (KeyError, ValueError) as error:
                raise UserError(_('Appointment voice question has an invalid placeholder: %s', error))
            if is_bangla:
                location_detail = (f', ধরন {kind}' if kind else '') + (f', স্থান {location}' if location else '')
                details = f'{appointment_name} অ্যাপয়েন্টমেন্টটি {appointment_time} সময়ে নির্ধারিত{location_detail}।'
                if ask_to_confirm:
                    return f'আসসালামু আলাইকুম {customer}, {company_name} থেকে বলছি। {details} {question}'
                return (f'আসসালামু আলাইকুম {customer}, {company_name} থেকে বলছি। {details} '
                        'সময় পরিবর্তন করতে চাইলে আমাদের প্রতিনিধির সঙ্গে যোগাযোগ করুন। ধন্যবাদ।')
            location_detail = (f' ({kind})' if kind else '') + (f', at {location}' if location else '')
            details = f'{appointment_name} is scheduled for {appointment_time}{location_detail}.'
            if ask_to_confirm:
                return f'Hello {customer}. This is {company_name}. {details} {question}'
            return (f'Hello {customer}. This is {company_name}. {details} '
                    'Please contact our team if you need to change the time. Thank you.')
        if self.event_type == 'order_confirmation':
            items = self._order_items_summary(source)
            if is_bangla:
                return (f'আসসালামু আলাইকুম {customer}, {company_name} থেকে জানানো হচ্ছে, '
                        f'আপনার বিক্রয় অর্ডার {reference} নিশ্চিত হয়েছে। '
                        f'অর্ডারের পণ্য: {items or "আপনার অর্ডারের পণ্যসমূহ"}। '
                        'কোনো তথ্য সংশোধন করতে চাইলে আমাদের কাস্টমার সাপোর্টে যোগাযোগ করুন। ধন্যবাদ।')
            return (f'Hello {customer}. This is an automated update from {company_name}. '
                    f'Your sales order {reference} is confirmed. The order includes: '
                    f'{items or "the items in your order"}. If you need a correction, please contact '
                    'our customer support team. Thank you.')
        if self.event_type == 'delivery_update':
            items = self._order_items_summary(source)
            if is_bangla:
                return (f'আসসালামু আলাইকুম {customer}, {company_name} থেকে জানানো হচ্ছে, '
                    f'আপনার অর্ডার {source.origin if source and source.origin else reference}-এর '
                    f'{_("ডেলিভারি আমাদের সিস্টেমে সম্পন্ন হিসেবে চিহ্নিত হয়েছে।")} '
                    f'{_("পণ্য: %(items)s", items=items or _("অর্ডারের পণ্যসমূহ"))}। '
                    f'{_("সহায়তার জন্য কাস্টমার সাপোর্টে যোগাযোগ করুন।")}')
            return (f'Hello {customer}. This is an automated update from {company_name}. '
                    f'The delivery for order {source.origin if source and source.origin else reference} '
                    f'{_("has been marked complete in our system.")} '
                    f'{_("Items: %(items)s", items=items or _("the items in your order"))} '
                    f'{_("If you need help, please contact customer support.")}')
        due = source.invoice_date_due if source and source.invoice_date_due else ''
        currency = self.invoice_currency_id or (source.currency_id if source else False)
        due_total = currency.round(self.invoice_due_total) if currency else self.invoice_due_total
        currency_name = currency.name if currency else ''
        invoice_items = self._order_items_summary(source) if self.invoice_count == 1 else ''
        if is_bangla:
            invoice_summary = (f'{self.invoice_count}টি ইনভয়েসে মোট বকেয়া {due_total:.2f} {currency_name}'
                               if self.invoice_count > 1 else
                               f'ইনভয়েস {reference}-এ বকেয়া {due_total:.2f} {currency_name}')
            due_summary = ('এক বা একাধিক ইনভয়েসের পরিশোধের তারিখ পেরিয়েছে'
                           if self.invoice_count > 1 else f'পরিশোধের নির্ধারিত তারিখ {due} পেরিয়েছে')
            return (f'আসসালামু আলাইকুম {customer}, {company_name} থেকে জানানো হচ্ছে, '
                    f'আপনার {invoice_summary} আছে; {due_summary}। '
                    f'{_("পণ্যের বিবরণ: %(items)s।", items=invoice_items) if invoice_items else ""}'
                    'ইতিমধ্যে পরিশোধ করে থাকলে এই বার্তাটি উপেক্ষা করুন। সহায়তার জন্য আমাদের সঙ্গে যোগাযোগ করুন।')
        invoice_summary = (f'{self.invoice_count} invoices with a total remaining balance of '
                           f'{due_total:.2f} {currency_name}') if self.invoice_count > 1 else (
                               f'invoice {reference} with a remaining balance of {due_total:.2f} {currency_name}')
        due_summary = ('one or more invoice due dates have passed' if self.invoice_count > 1
                       else f'the due date was {due}')
        return (f'Hello {customer}. This is an automated reminder from {company_name}. '
                f'You have {invoice_summary} overdue; {due_summary}. If you have already paid, '
                f'{_("Invoice items: %(items)s. ", items=invoice_items) if invoice_items else ""}'
                'please ignore this message. Contact our team if you need help.')

    def _call_language(self):
        """Prefer a supported language inferred from an international caller prefix."""
        self.ensure_one()
        number = re.sub(r'\D', '', self.phone_number or '')
        provider = self._provider()
        countries = self.env['res.country'].sudo().search([('phone_code', '!=', False)])
        caller_country = False
        international = number[2:] if number.startswith('00') else number
        explicit_international = (number.startswith('00') or (self.phone_number or '').strip().startswith('+'))
        if not explicit_international:
            explicit_international = any(
                number.startswith(str(country.phone_code or ''))
                and len(number) > len(str(country.phone_code or '')) + 6
                for country in countries)
        if explicit_international:
            matches = countries.filtered(
                lambda country: international.startswith(str(country.phone_code or '')))
            caller_country = max(matches, key=lambda country: len(str(country.phone_code or '')),
                                 default=False)
        pbx_country = provider.trunk_country_id if provider else self.company_id.country_id
        country = caller_country or pbx_country
        if country and country.code == 'BD':
            return 'bn'
        language = (self.partner_id.lang or '').lower().split('_', 1)[0].split('-', 1)[0]
        if language in ('bn', 'en'):
            return language
        return 'en'

    def _call_script_parts(self):
        """Build editable opening/closing around the existing localized document message."""
        self.ensure_one()
        language = self._call_language()
        legacy = self._call_script_legacy()
        if language == 'bn':
            body = re.sub(r'^আসসালামু আলাইকুম(?: [^,।]+)?[,।]\s*', '', legacy, count=1)
            body = re.sub(r'\s*ধন্যবাদ।\s*$', '', body)
        else:
            body = re.sub(r'^Hello(?: [^.]+)?\.\s*', '', legacy, count=1)
            body = re.sub(r'\s*Thank you\.\s*$', '', body)
        company = self.company_id
        source = self._source_record()
        if company.dotbd_voip_ai_company_name_from_odoo:
            company_name = (translated_company_name(company, 'bn_BD') if language == 'bn' else company.name)
        else:
            company_name = ((company.dotbd_voip_ai_company_name_bn or company.name) if language == 'bn'
                            else company.dotbd_voip_ai_company_name_en or company.name)
        customer = self.partner_id.name or _('there')
        reference = source.name if source and 'name' in source._fields else self.name
        assistant = company.dotbd_voip_ai_name or _('AI Assistant')
        if language == 'bn' and company.dotbd_voip_ai_secondary_language == 'bn':
            assistant = company.dotbd_voip_ai_secondary_name or assistant
        values = {'customer': customer, 'company': company_name, 'reference': reference or self.name,
                  'assistant': assistant, 'assistant_name': assistant}
        opening_template = (company.dotbd_voip_outbound_opening_bn if language == 'bn'
                            else company.dotbd_voip_outbound_opening_en)
        closing_mode = company.dotbd_voip_outbound_closing_language
        if closing_mode == 'english':
            closing_language = 'en'
            closing_template = company.dotbd_voip_outbound_closing_en
        elif closing_mode == 'secondary' and company.dotbd_voip_outbound_closing_secondary:
            closing_language = 'other'
            closing_template = company.dotbd_voip_outbound_closing_secondary
        else:
            closing_language = language
            closing_template = (company.dotbd_voip_outbound_closing_bn if language == 'bn'
                                else company.dotbd_voip_outbound_closing_en)
        interactive_confirmation = bool(
            ((self.event_type == 'sale_lifecycle' and source and source.state in ('draft', 'sent')
              and company.dotbd_voip_outbound_quote_voice_confirmation)
             or (self.event_type == 'appointment_confirmation' and self.appointment_decision == 'pending'
                 and company.dotbd_voip_outbound_appointment_voice_confirmation)))
        try:
            opening = (opening_template or '').format_map(values).strip()
            closing = (closing_template or '').format_map(values).strip()
        except (KeyError, ValueError) as error:
            raise UserError(_('Automated call templates contain an invalid placeholder: %s', error))
        if language == 'bn' and assistant:
            opening = opening.replace('আমি এআই সহকারী', f'আমি {assistant}').replace(
                'আমি AI সহকারী', f'আমি {assistant}')
        elif language == 'en' and assistant:
            opening = re.sub(r'\bI am the AI assistant\b', lambda _match: f'I am {assistant}', opening,
                             flags=re.IGNORECASE)
        configured_closing = closing
        if interactive_confirmation:
            # Vapi must hear the customer's answer before it delivers the closing.
            closing = ''
        if body.strip():
            body = (f'{customer}, আমি {body.strip()}' if language == 'bn'
                    else f'Hello {customer}. {body.strip()}')
        else:
            body = customer
        return {'language': language, 'body': body, 'opening': opening,
                'closing': closing, 'configured_closing': configured_closing,
                'closing_language': closing_language,
                'full': ' '.join(part for part in (opening, body.strip(), closing) if part)}

    def _call_script(self):
        return self._call_script_parts()['full']

    DEFAULT_RECORDING_NOTICE = 'This call may be recorded for service quality and training.'
    DEFAULT_RECORDING_NOTICE_BN = 'এই কলটি সেবার মান ও প্রশিক্ষণের জন্য রেকর্ড করা হতে পারে।'

    def _recording_notice_text(self):
        """Recording notice for calls where the customer speaks, in the call's language.

        Off unless the administrator asks for it on automated outbound calls.

        A one-way announcement (delivery, invoice, order notice) records only our
        own voice, so it starts straight with the message.
        """
        self.ensure_one()
        provider = self._provider()
        if not (provider and provider.recording_policy == 'always'
                and self.company_id.dotbd_voip_enable_recording
                and self.company_id.dotbd_voip_recording_notice
                and self.company_id.dotbd_voip_outbound_recording_notice
                and self._requires_interactive_voice_confirmation()):
            return ''
        text = (self.company_id.dotbd_voip_recording_notice_text or '').strip() or self.DEFAULT_RECORDING_NOTICE
        if text == self.DEFAULT_RECORDING_NOTICE and self._call_language() == 'bn':
            return self.DEFAULT_RECORDING_NOTICE_BN
        return text

    def _call_script_with_notice(self):
        self.ensure_one()
        notice = self._recording_notice_text()
        parts = self._call_script_parts()
        return ' '.join(part for part in (
            notice, parts['opening'], parts['body'], parts['closing']) if part)

    def _requires_interactive_voice_confirmation(self):
        self.ensure_one()
        source = self._source_record()
        company = self.company_id
        return bool(
            (self.event_type == 'sale_lifecycle' and source and source.state in ('draft', 'sent')
             and self.quotation_decision == 'pending'
             and company.dotbd_voip_outbound_quote_voice_confirmation)
            or (self.event_type == 'appointment_confirmation' and self.appointment_decision == 'pending'
                and company.dotbd_voip_outbound_appointment_voice_confirmation))

    def _generate_audio(self):
        self.ensure_one()
        company = self.company_id.sudo()
        parts = self._call_script_parts()
        notice = self._recording_notice_text()
        # Keep speech-generation text byte-for-byte aligned with the text the
        # dispatcher later uses to detect stale audio. In particular the
        # recording notice must precede the configured AI greeting.
        script = self._call_script_with_notice()
        if self._requires_interactive_voice_confirmation():
            # The live agent speaks and listens over AudioSocket. Do not make
            # a TTS quota a prerequisite for placing an interactive call.
            self.write({'script_text': script, 'call_language': parts['language'],
                        'opening_prompt_id': False, 'closing_prompt_id': False,
                        'audio_uses_cached_bookends': False, 'audio_binary': False,
                        'audio_filename': False, 'state': 'ready', 'last_error': False})
            return
        if company.dotbd_voip_outbound_call_provider == 'vapi':
            self.write({'script_text': script, 'call_language': parts['language'],
                        'opening_prompt_id': False, 'closing_prompt_id': False,
                        'audio_uses_cached_bookends': False,
                        'audio_binary': False, 'audio_filename': False,
                        'state': 'ready', 'last_error': False})
            return
        prompts = self.env['dotbd.voip.audio.prompt'].search([
            ('company_id', '=', self.company_id.id), ('active', '=', True),
            ('audio_binary', '!=', False),
        ])
        opening = prompts.filtered(lambda prompt: prompt.audio_slot ==
                                   f'outbound_opening_{parts["language"]}'
                                   and (not prompt.ai_script or prompt.ai_script.strip() == parts['opening']))[:1]
        closing_slot = ('outbound_closing_other' if parts['closing_language'] == 'other'
                        else f'outbound_closing_{parts["closing_language"]}')
        closing = prompts.filtered(lambda prompt: prompt.audio_slot ==
                                   closing_slot
                                   and (not prompt.ai_script or prompt.ai_script.strip() == parts['closing']))[:1]
        # Reusable clips must come as a pair. A recording notice must precede
        # the assistant greeting, so synthesize the complete ordered script in
        # that case instead of playing the cached greeting first.
        use_cached_bookends = bool(opening and closing and not notice)
        speech = parts['body'] if use_cached_bookends else script
        if notice and use_cached_bookends:
            speech = f'{notice} {speech}'
        spoken_script = (' '.join(part for part in (notice, parts['opening'], parts['body'], parts['closing']) if part)
                         if use_cached_bookends else script)
        audio = company._dotbd_voip_generate_tts_wav(speech)
        if not audio or not bytes(audio).startswith(b'RIFF'):
            raise UserError(_('The configured speech provider did not return a valid WAV file.'))
        self.write({
            'script_text': spoken_script, 'call_language': parts['language'],
            'opening_prompt_id': opening.id if use_cached_bookends else False,
            'closing_prompt_id': closing.id if use_cached_bookends else False,
            'audio_uses_cached_bookends': use_cached_bookends,
            'audio_binary': BinaryBytes(bytes(audio), filename=f'voip-outbound-{self.id}.wav'),
            'audio_filename': f'voip-outbound-{self.id}.wav',
            'state': 'ready', 'last_error': False,
        })

    def _defer_provider_cooldown(self, error):
        """Keep a temporarily rate-limited speech job queued without consuming an attempt."""
        self.ensure_one()
        self.write({'state': 'queued', 'scheduled_at': error.retry_at,
                    'last_error': str(error)[:2000]})
        self.message_post(body=_(
            'All eligible speech providers are temporarily rate-limited. This call is queued to retry at %s.',
            fields.Datetime.to_string(error.retry_at)))

    def _provider(self):
        self.ensure_one()
        return self.env['dotbd.voip.provider'].sudo().search([
            ('company_id', '=', self.company_id.id), ('pbx_managed', '=', True),
            ('trunk_host', '!=', False), ('trunk_username', '!=', False),
        ], limit=1)

    def _notify_outbound_failure(self, phase, error):
        """Put failed automation in the job chatter and notify this company's admins."""
        for job in self:
            error_text = str(error)[:1000]
            job.message_post(body=_(
                'Automated customer call %(phase)s failed: %(error)s',
                phase=phase, error=error_text))
            managers = self.env.ref('dotbd_voip.group_voip_manager').sudo().user_ids.filtered(
                lambda user: user.active and job.company_id in user.company_ids)
            for admin in managers:
                admin.partner_id.sudo().activity_schedule(
                    'mail.mail_activity_data_todo', user_id=admin.id,
                    summary=_('Automated customer call failed'),
                    note=_('%(job)s %(phase)s: %(title)s. %(help)s Technical: %(error)s',
                           job=job.display_name, phase=phase, title=job._explain_error()[0],
                           help=job._explain_error()[1], error=error_text))

    _ERROR_HINTS = [
        (r'extension does not exist|asterisk refused|dialplan sync|synchroni[sz]e with middleware',
         'Phone system (PBX) was not ready',
         'The phone system had not loaded this call yet, or it was restarting. Nothing needs changing in Settings: press Fix and Retry.',
         False),
        (r'quota|rate.?limit|429|resource.?exhausted|billing|insufficient',
         'AI provider limit reached',
         'The AI voice/text provider refused the request (quota or rate limit). Wait and retry, add a second API key, or switch the provider.',
         True),
        (r'api.?key|unauthori[sz]ed|401|403|permission|invalid.*key',
         'AI provider key problem',
         'The API key is missing, wrong or not allowed. Open Settings, paste a valid key, then press Fix and Retry.',
         True),
        (r'connection refused|timed? ?out|timeout|name or service|unreachable|ami|asterisk|originate',
         'Phone system (PBX) not reachable',
         'Odoo could not reach the phone system. Check the PBX is running and its provider settings, then retry.',
         True),
        (r'invalid number|no phone|phone|e164|dial',
         'Customer phone number problem',
         'The customer number is missing or not dialable. Fix the number on the contact, then retry.',
         False),
        (r'placeholder|template|keyerror',
         'Call template problem',
         'A call template has a wrong {placeholder}. Fix the opening/closing text in Settings, then retry.',
         True),
        (r"has no attribute|attributeerror|traceback|typeerror",
         'Software error',
         'This is a bug in the module, not your setup. Retry once; if it fails again send this error to your developer.',
         False),
    ]

    def _explain_error(self):
        """Return (title, help, needs_settings) in plain language for the last error."""
        self.ensure_one()
        # The first failure is the cause; the "fallback is unavailable" part that
        # follows mentions API keys and would hide a phone-system problem.
        text = re.split(r',? and \w+ fallback is unavailable', self.last_error or '', maxsplit=1)[0].lower()
        for pattern, title, help_text, needs_settings in self._ERROR_HINTS:
            if re.search(pattern, text):
                return _(title), _(help_text), needs_settings
        return (_('Unknown problem'),
                _('The system could not classify this error. Read the technical text below and retry.'), False)

    @api.depends('last_error')
    def _compute_error_help(self):
        for job in self:
            if job.last_error:
                title, help_text, needs_settings = job._explain_error()
                job.error_title, job.error_help, job.error_needs_settings = title, help_text, needs_settings
            else:
                job.error_title = job.error_help = False
                job.error_needs_settings = False

    def action_fix_and_retry(self):
        """Open Settings for config-type errors; otherwise retry straight away."""
        self._can_manage()
        job = self[:1]
        if job.last_error and job._explain_error()[2]:
            return self.env['ir.actions.act_window']._for_xml_id('dotbd_voip.action_dotbd_voip_settings')
        return self.action_retry()

    def _dial_number(self, provider):
        number = clean_number(self.phone_number)
        code = str(provider.trunk_country_id.phone_code or '')
        if number.startswith('+') and provider.trunk_plus_handling == 'national' and code:
            number = '0' + number[1 + len(code):] if number[1:].startswith(code) else number[1:]
        elif number.startswith('+') and provider.trunk_plus_handling == '00':
            number = '00' + number[1:]
        if not re.fullmatch(r'[0-9+*#]{8,32}', number):
            raise UserError(_('The customer phone number cannot be dialed in the configured trunk format.'))
        return number

    def _originate(self):
        self.ensure_one()
        if self._requires_interactive_voice_confirmation():
            # Managed Gemini Live is the primary bidirectional route. Vapi is
            # attempted only when Gemini/PBX cannot take this call.
            try:
                self._ensure_live_model_ready()
                return self._originate_asterisk()
            except (AiProvidersCoolingDown, UserError) as live_error:
                self.message_post(body=_(
                    'Managed Gemini Live is unavailable for this call (%s). Trying Vapi as a fallback.',
                    str(live_error)[:400]))
                try:
                    return self._originate_vapi_only()
                except AiProvidersCoolingDown as vapi_error:
                    retry_times = [live_error.retry_at if isinstance(live_error, AiProvidersCoolingDown)
                                   else False,
                                   vapi_error.retry_at]
                    retry_times = [fields.Datetime.to_datetime(value) for value in retry_times if value]
                    if retry_times:
                        raise AiProvidersCoolingDown(min(retry_times))
                    raise
                except UserError as vapi_error:
                    raise UserError(_(
                        'Gemini Live could not place the call (%(live)s), and Vapi fallback is unavailable (%(vapi)s).',
                        live=str(live_error)[:300], vapi=str(vapi_error)[:300])) from vapi_error
        if self.company_id.dotbd_voip_outbound_call_provider == 'vapi':
            return self._originate_vapi()
        return self._originate_asterisk()

    def _originate_asterisk(self):
        """Play the recorded message through the managed Asterisk line; the
        customer answers with keys."""
        self.ensure_one()
        if (not self.audio_binary and not self._requires_interactive_voice_confirmation()
                and self.event_type != 'marketing_campaign'):
            # Vapi jobs have no audio yet: this is the fallback path.
            audio = self.company_id.sudo()._dotbd_voip_generate_tts_wav(self.script_text or self._call_script())
            if not audio or not bytes(audio).startswith(b'RIFF'):
                raise UserError(_('The configured speech provider did not return a valid WAV file.'))
            self.write({'audio_binary': BinaryBytes(bytes(audio), filename=f'voip-outbound-{self.id}.wav'),
                        'audio_filename': f'voip-outbound-{self.id}.wav'})
        provider = self._provider()
        if not provider:
            raise UserError(_('No managed Asterisk provider with an outgoing trunk is configured for this company.'))
        provider = provider.sudo()
        self.write({'pbx_provider_id': provider.id})
        if provider.middleware_tenant_slug:
            # The middleware owns this PBX's generated files. Reloading AMI
            # alone leaves the new job extension absent until the next poll.
            provider.action_sync_middleware()
            provider.invalidate_recordset(['middleware_sync_status', 'middleware_sync_error'])
            if provider.middleware_sync_status != 'ok':
                raise UserError(_(
                    'Middleware did not confirm the latest outbound dialplan sync: %s',
                    provider.middleware_sync_error or 'no successful sync status'))
        else:
            provider.action_apply_asterisk()
        response, _events = provider._ami_run('Originate',
            Channel=f'PJSIP/{self._dial_number(provider)}@carrier',
            Context='dotbd-outbound', Exten=str(self.id), Priority='1', Timeout='60000',
            CallerID=provider.trunk_caller_id or provider.trunk_username, Async='true')
        if response.get('Response') != 'Success':
            raise UserError(_('Asterisk refused the customer notification call: %s', response.get('Message', '')))
        self.write({'state': 'sent', 'call_started': fields.Datetime.now(),
                    'attempt_count': self.attempt_count + 1, 'last_error': False})

    def _vapi_e164_number(self):
        self.ensure_one()
        number = clean_number(self.phone_number)
        digits = re.sub(r'\D', '', number)
        if number.startswith('+'):
            normalized = '+' + digits
        else:
            provider = self._provider()
            country_code = (provider.trunk_country_id.phone_code
                            if provider and provider.trunk_country_id else
                            self.company_id.country_id.phone_code)
            if not country_code:
                raise UserError(_('Set the company country so Vapi can format the customer phone number.'))
            country_code = re.sub(r'\D', '', str(country_code))
            national = digits
            if national.startswith('0'):
                national = national[1:]
            if national.startswith(country_code) and len(national) > len(country_code) + 7:
                normalized = '+' + national
            else:
                normalized = '+' + country_code + national
        if not re.fullmatch(r'\+[1-9][0-9]{7,14}', normalized):
            raise UserError(_('Vapi outbound calls require a valid international phone number.'))
        return normalized

    def _originate_vapi(self):
        self.ensure_one()
        if self._requires_interactive_voice_confirmation():
            return self._originate()
        return self._originate_vapi_only()

    def _ensure_live_model_ready(self):
        """Do not place a silent call when no quota-ready bidirectional model exists."""
        self.ensure_one()
        pbx = self._provider()
        Profile = self.env['dotbd.voip.speech.profile'].sudo()
        live_ready = Profile._ready(self.company_id, 'live')
        if live_ready and pbx and pbx._ai_agent_active():
            return True
        retry_times = [
            Profile._next_retry_at(self.company_id, 'live'),
            Profile._next_retry_at(self.company_id, 'phone_agent', provider_filter=['vapi']),
        ]
        retry_times = [fields.Datetime.to_datetime(value) for value in retry_times if value]
        if retry_times:
            raise AiProvidersCoolingDown(min(retry_times))
        if live_ready and (not pbx or not pbx._ai_agent_active()):
            raise UserError(_('Managed PBX Gemini Live is not enabled for this company.'))
        raise UserError(_(
            'No eligible Gemini Live model is configured for the managed PBX route. '
            'Vapi may be used as a fallback; speech-only models can announce the call but cannot hear the customer\'s answer.'))

    def _originate_vapi_only(self):
        self.ensure_one()
        company = self.company_id.sudo()
        if not self.script_text:
            raise UserError(_('Generate the customer call message before placing the Vapi call.'))
        interactive_decision = self._requires_interactive_voice_confirmation()
        assistant_overrides = {
            'firstMessage': self.script_text,
            'artifactPlan': {
                'recordingEnabled': bool(company.dotbd_voip_enable_recording),
                'transcriptPlan': {
                    # Verification needs the answer for fraud review even when
                    # the company has disabled transcript retention in Odoo.
                'enabled': bool(company.dotbd_voip_enable_transcription
                                    or self.event_type == 'order_verification'
                                    or self.quotation_decision == 'pending'),
                    'assistantName': company.dotbd_voip_ai_name or 'AI Assistant',
                    'userName': _('Customer'),
                },
            },
            'variableValues': {
                'odooCustomerName': self.partner_id.name or '',
                'odooCompanyName': company.name or '',
                'odooNotificationType': self.event_type,
                'odooSourceReference': self.source_ref.display_name if self.source_ref else self.name,
            },
        }
        if self.event_type == 'order_verification':
            assistant_overrides['keypadInputPlan'] = {
                'enabled': True, 'timeoutSeconds': 5, 'delimiters': [''],
            }
        Provider = self.env['dotbd.voip.speech.profile']

        def job(line, _model):
            if line.provider != 'vapi':
                if interactive_decision:
                    raise UserError(_('This provider cannot run the live yes/no conversation.'))
                # A voice provider ticked for automated calls: the fallback
                # through the managed Asterisk line.
                self._originate_asterisk()
                return {'asterisk': True}
            return Provider._post(
                'https://api.vapi.ai/call',
                {'Authorization': f'Bearer {line.api_key}', 'Content-Type': 'application/json'},
                json.dumps({
                    'assistantId': line.vapi_assistant_id,
                    'phoneNumberId': line.vapi_phone_number_id,
                    'customer': {'number': self._vapi_e164_number()},
                    'assistantOverrides': assistant_overrides,
                }, ensure_ascii=False).encode('utf-8'), timeout=30)

        done = Provider._run(
            company, 'phone_agent', job, preferred_provider='vapi',
            provider_filter=['vapi'] if interactive_decision else None)
        if not done:
            if interactive_decision:
                raise UserError(_('No available Vapi profile can place the interactive call.'))
            retry_at = Provider._next_retry_at(
                company, 'phone_agent', provider_filter=['vapi'] if interactive_decision else None)
            if retry_at:
                raise AiProvidersCoolingDown(retry_at)
            raise UserError(_('Every automated-call provider is resting on its limit. Try again in a few minutes.'))
        result = done[2]
        if result.get('asterisk'):
            self.message_post(body=_('Placed through the Asterisk line (%s) because Vapi could not take it.',
                                     done[0].name))
            return
        call_id = result.get('id')
        if not call_id:
            raise UserError(_('Vapi did not return a call ID.'))
        self.write({'external_call_id': call_id, 'state': 'sent',
                    'external_call_status': result.get('status') or 'queued',
                    'call_started': fields.Datetime.now(),
                    'attempt_count': self.attempt_count + 1, 'last_error': False})

    @api.model
    def _live_decision_from_transcript(self, transcript):
        """Classify only the final customer turn immediately after an AI turn."""
        turns = re.findall(
            r'(?ims)(?:^|\n)\s*(Customer|AI)\s*:\s*(.*?)(?=\n\s*(?:Customer|AI)\s*:|$)',
            transcript or '')
        # After the decision the assistant tells the customer what was recorded
        # and says goodbye. Skip those closing statements, never a new question.
        while (len(turns) > 2 and turns[-1][0].upper() == 'AI'
               and not re.search(r'[?؟]\s*$', turns[-1][1].strip())):
            turns.pop()
        if len(turns) < 2 or turns[-2][0].upper() != 'AI' or turns[-1][0].lower() != 'customer':
            return 'review'
        return self._vapi_quotation_outcome({'messages': [
            {'role': 'user', 'message': turns[-1][1].strip()}]})

    def _apply_live_voice_decision(self, decision):
        """Apply a clear Gemini Live decision only while the source is still actionable."""
        self.ensure_one()
        company = self.company_id
        decision = decision if decision in ('confirmed', 'cancelled') else 'review'
        if decision in ('confirmed', 'cancelled'):
            Call = self.env['dotbd.voip.call'].sudo()
            live_call = Call.search([('ai_agent_outbound_job_id', '=', self.id)],
                                    order='id desc', limit=1)
            # The assistant's tool call was checked against the customer's words when
            # it was made; what the assistant says afterwards must not undo it.
            tool_verified = bool(live_call and live_call.ai_agent_outbound_decision == decision)
            verified = decision if tool_verified else self._live_decision_from_transcript(
                live_call.transcript if live_call else '')
            if verified != decision:
                decision = 'review'
                self.message_post(body=_('The final customer response was not an explicit matching yes/no; '
                                         'the quotation or appointment was left unchanged.'))
        pbx_provider = self._provider()
        recording_required = bool(company.dotbd_voip_enable_recording and pbx_provider
                                  and pbx_provider.recording_policy == 'always')
        if (recording_required
                and not (self.recording_attachment_id or self.external_recording_attachment_id)):
            decision = 'review'
            self.message_post(body=_('The required call recording is not attached; the source record '
                                     'was left unchanged for staff review.'))
        if self.event_type == 'sale_lifecycle' and self.quotation_decision == 'pending':
            source = self._source_record()
            if not source or source._name != 'sale.order' or source.state not in ('draft', 'sent'):
                decision = 'review'
            if decision == 'review':
                self.write({'quotation_decision': 'review'})
                self._notify_quotation_decision_review(_('Gemini Live did not receive a clear answer or the quotation changed state.'))
                return
            try:
                if decision == 'confirmed':
                    source.sudo().with_company(company).action_confirm()
                    self.write({'quotation_decision': 'confirmed'})
                    note = _('Customer clearly confirmed quotation %s by voice.', source.display_name)
                else:
                    source.sudo().with_company(company).action_cancel()
                    self.write({'quotation_decision': 'cancelled'})
                    note = _('Customer clearly declined quotation %s by voice.', source.display_name)
                attachment = self.recording_attachment_id or self.external_recording_attachment_id
                attachments = [attachment.id] if attachment else []
                self.message_post(body=note, attachment_ids=attachments)
                source.sudo().message_post(body=note, attachment_ids=attachments)
            except Exception as error:
                self.write({'quotation_decision': 'review', 'last_error': str(error)[:2000]})
                self._notify_quotation_decision_review(_('Odoo could not apply the voice decision: %s', str(error)[:400]))
        elif self.event_type == 'appointment_confirmation' and self.appointment_decision == 'pending':
            source = self._source_record()
            if not source or source._name != 'calendar.event' or not source.active:
                decision = 'review'
            if decision == 'review':
                self.write({'appointment_decision': 'review'})
                self.message_post(body=_('Gemini Live did not receive a clear response; the appointment was left unchanged for review.'))
                return
            try:
                if decision == 'cancelled':
                    source.sudo().write({'active': False})
                self.write({'appointment_decision': decision})
                note = (_('Customer declined the appointment by voice; it was archived.')
                        if decision == 'cancelled' else _('Customer confirmed the appointment by voice.'))
                attachment = self.recording_attachment_id or self.external_recording_attachment_id
                attachments = [attachment.id] if attachment else []
                self.message_post(body=note, attachment_ids=attachments)
                source.sudo().message_post(body=note, attachment_ids=attachments)
            except Exception as error:
                self.write({'appointment_decision': 'review', 'last_error': str(error)[:2000]})
                self.message_post(body=_('Odoo could not apply the appointment voice decision: %s', str(error)[:400]))

    @api.model
    def _vapi_verification_outcome(self, artifact):
        """Use only an explicit customer turn or a structured customer-confirmation result."""
        artifact = artifact if isinstance(artifact, dict) else {}
        structured = artifact.get('structuredOutputs') or {}
        if isinstance(structured, dict):
            for output in structured.values():
                result = output.get('result') if isinstance(output, dict) else False
                if isinstance(result, dict) and isinstance(result.get('customer_confirmed'), bool):
                    return ('confirmed', '1') if result['customer_confirmed'] else ('review', '2')

        user_turns = []
        messages = artifact.get('messages') or []
        if isinstance(messages, list):
            for message in messages:
                if not isinstance(message, dict) or (message.get('role') or '').casefold() not in ('user', 'customer'):
                    continue
                text = message.get('message') or message.get('content')
                if isinstance(text, str) and text.strip():
                    user_turns.append(text.strip())
        if not user_turns:
            transcript = artifact.get('transcript') or ''
            if isinstance(transcript, str):
                turns = re.findall(
                    r'(?ims)(?:^|\n)\s*(?:user|customer)\s*:\s*(.*?)(?=\n\s*(?:assistant|ai|user|customer)\s*:|$)',
                    transcript)
                user_turns = [turn.strip() for turn in turns if turn.strip()]
        if not user_turns:
            return 'no_response', False

        raw_answer = re.sub(r'[^\w\s]+', ' ', user_turns[-1].casefold(), flags=re.UNICODE)
        raw_answer = ' '.join(raw_answer.split())
        bangla_key = re.sub(r'\s+', '', raw_answer)
        if bangla_key in {'১', 'one', 'এক'}:
            return 'confirmed', '1'
        if bangla_key in {'২', 'two', 'দুই'}:
            return 'review', '2'
        if raw_answer in {
            'হ্যাঁ', 'হ্যা', 'জি', 'হ্যাঁ আমি করেছি', 'জি আমি করেছি',
            'আমি অর্ডার করেছি', 'হ্যাঁ অর্ডার করেছি', 'অর্ডারটি আমি করেছি',
            'অর্ডার আমিই করেছি', 'আমি অর্ডার দিয়েছি', 'ঠিক আছে আমি করেছি',
        }:
            return 'confirmed', '1'
        if raw_answer in {
            'না', 'না আমি করিনি', 'আমি করিনি', 'আমি অর্ডার করিনি',
            'না আমি অর্ডার করিনি', 'অর্ডারটি আমি করিনি', 'এটি আমার অর্ডার নয়',
            'এটা আমার অর্ডার নয়', 'আমি এই অর্ডার করিনি',
        }:
            return 'review', '2'
        answer = re.sub(r'[^a-z0-9]+', ' ', raw_answer).strip()
        affirmative = re.fullmatch(
            r'(?:1|one|yes|yeah|yep|correct|confirm(?:ed)?)(?: i (?:did|placed (?:it|the order)|ordered it))?'
            r'|i did|i placed (?:it|the order)|i ordered it|i pressed 1|that was me|it was me', answer)
        negative = re.fullmatch(
            r'(?:2|two|no)(?: i (?:(?:did not|didn t)(?: place (?:it|the order)| order it)?|pressed 2))?'
            r'|i did not|i didn t|i did not place (?:it|the order)|'
            r'i didn t place (?:it|the order)|i did not order it|i didn t order it|'
            r'i pressed 2|not mine|not my order|that was not me|that wasn t me|it was not me|it wasn t me', answer)
        if affirmative:
            return 'confirmed', '1'
        if negative:
            return 'review', '2'
        return 'review', False

    @api.model
    def _vapi_quotation_outcome(self, artifact):
        """Accept only a clear yes/no from the final customer turn (ASVS V2.2/V2.3)."""
        artifact = artifact if isinstance(artifact, dict) else {}
        turns = []
        messages = artifact.get('messages') or []
        if isinstance(messages, list):
            for message in messages:
                if (isinstance(message, dict)
                        and (message.get('role') or '').casefold() in ('user', 'customer')):
                    text = message.get('message') or message.get('content')
                    if isinstance(text, str) and text.strip():
                        turns.append(text.strip())
        if not turns and isinstance(artifact.get('transcript'), str):
            turns = [turn.strip() for turn in re.findall(
                r'(?ims)(?:^|\n)\s*(?:user|customer)\s*:\s*(.*?)(?=\n\s*(?:assistant|ai|user|customer)\s*:|$)',
                artifact['transcript']) if turn.strip()]
        if not turns:
            return 'no_response'
        # Bengali vowel signs and virama are Unicode marks, not ``\w``; keep
        # the Bengali block so exact answers such as "হ্যাঁ" and "না" survive.
        answer = re.sub(r'[^\w\s\u0980-\u09ff]+', ' ', turns[-1].casefold(), flags=re.UNICODE)
        answer = ' '.join(answer.split())
        if answer in {
            'হ্যাঁ', 'হ্যা', 'জি', 'জ্বি', 'হ্যাঁ confirm', 'হ্যাঁ কনফার্ম',
            'জি confirm', 'জি কনফার্ম', 'confirm করুন', 'কনফার্ম করুন',
            'yes', 'yeah', 'yep', 'yes confirm', 'please confirm', 'confirm it',
            'confirm the quotation', 'i confirm', 'i agree', 'go ahead',
        }:
            return 'confirmed'
        if answer in {
            'না', 'নাহ', 'না cancel', 'না ক্যানসেল', 'বাতিল করুন', 'ক্যানসেল করুন',
            'no', 'no cancel', 'do not confirm', 'dont confirm', 'do not proceed',
            'cancel it', 'cancel the quotation', 'i do not agree',
        }:
            return 'cancelled'
        # Live Bengali answers are often complete sentences rather than a
        # single "না". Accept an explicit cancellation intent, while keeping
        # negated intent ("cancel korbo na") and conflicting answers for review.
        cancel_terms = ('cancel', 'cancellation', 'ক্যানসেল', 'বাতিল', 'বাদ দিতে')
        if any(term in answer for term in cancel_terms):
            if re.search(r'(?:cancel|ক্যানসেল|বাতিল|বাদ দিতে)(?:\s+\S+){0,3}\s+না$', answer):
                return 'review'
            return 'cancelled'
        confirm_terms = ('confirm', 'কনফার্ম', 'নিশ্চিত')
        if any(term in answer for term in confirm_terms):
            if re.search(r'(?:confirm|কনফার্ম|নিশ্চিত)(?:\s+\S+){0,3}\s+না$', answer):
                return 'review'
            if any(intent in answer for intent in ('করতে চাই', 'করুন', 'করবো', 'করব', 'করতে পারেন')):
                return 'confirmed'
        return 'review'

    def _notify_quotation_decision_review(self, reason):
        self.ensure_one()
        source = self._source_record()
        note = _('The customer did not give a clear quotation decision during %(call)s. %(reason)s '
                 'The quotation was left unchanged for staff review.',
                 call=self.display_name, reason=reason)
        transcript_html = Markup('')
        if self.external_transcript:
            transcript_html = Markup('<p><strong>%s</strong></p><pre>%s</pre>') % (
                escape(_('Call transcript')), escape(self.external_transcript))
        body = Markup('<p>%s</p>%s') % (escape(note), transcript_html)
        attachments = [self.external_recording_attachment_id.id] if self.external_recording_attachment_id else []
        self.message_post(body=body, attachment_ids=attachments)
        if source and source._name == 'sale.order':
            source.message_post(body=body, attachment_ids=attachments)
        managers = self.env.ref('dotbd_voip.group_voip_manager').sudo().user_ids.filtered(
            lambda user: user.active and self.company_id in user.company_ids)
        for admin in managers:
            admin.partner_id.sudo().activity_schedule(
                'mail.mail_activity_data_todo', user_id=admin.id,
                summary=_('Review customer quotation decision'), note=note)

    def _apply_quotation_voice_decision(self, artifact):
        """Apply a one-time explicit decision only while its source remains a quotation."""
        self.ensure_one()
        if (self.event_type != 'sale_lifecycle' or self.quotation_decision != 'pending'
                or not self.company_id.dotbd_voip_outbound_quote_voice_confirmation
                or self.state not in ('completed', 'failed')):
            return
        if self.state == 'failed':
            self.write({'quotation_decision': 'no_response'})
            self._notify_quotation_decision_review(_('The outbound call failed before the customer could answer.'))
            return
        if (self.company_id.dotbd_voip_enable_recording
                and not self.external_recording_attachment_id):
            self.write({'quotation_decision': 'review'})
            self._notify_quotation_decision_review(
                _('The configured call recording was not available, so no quotation action was taken.'))
            return
        source = self._source_record()
        if not source or source._name != 'sale.order':
            self.write({'quotation_decision': 'review'})
            self._notify_quotation_decision_review(_('The source quotation is unavailable.'))
            return
        if source.state not in ('draft', 'sent'):
            self.write({'quotation_decision': 'review'})
            self._notify_quotation_decision_review(
                _('Its current state is %s.', dict(source._fields['state'].selection).get(source.state, source.state)))
            return
        decision = self._vapi_quotation_outcome(artifact)
        if decision in ('no_response', 'review'):
            self.write({'quotation_decision': decision})
            self._notify_quotation_decision_review(
                _('No customer speech was detected.') if decision == 'no_response'
                else _('The final answer was ambiguous or unrelated.'))
            return
        recording = self.external_recording_attachment_id
        source_name = source.display_name
        try:
            if decision == 'confirmed':
                source.sudo().with_company(self.company_id).action_confirm()
                body = _('Customer clearly confirmed quotation %(order)s during outbound call %(call)s. '
                         'The quotation was confirmed as a sales order.', order=source_name, call=self.display_name)
                self.write({'quotation_decision': 'confirmed'})
            else:
                source.sudo().with_company(self.company_id).action_cancel()
                body = _('Customer clearly declined quotation %(order)s during outbound call %(call)s. '
                         'The draft quotation was cancelled.', order=source_name, call=self.display_name)
                self.write({'quotation_decision': 'cancelled'})
            attachments = [recording.id] if recording else []
            transcript_html = Markup('')
            if self.external_transcript:
                transcript_html = Markup('<p><strong>%s</strong></p><pre>%s</pre>') % (
                    escape(_('Call transcript')), escape(self.external_transcript))
            body_html = Markup('<p>%s</p>%s') % (escape(body), transcript_html)
            self.message_post(body=body_html, attachment_ids=attachments)
            source.sudo().message_post(body=body_html, attachment_ids=attachments)
        except Exception as error:
            self.write({'quotation_decision': 'review', 'last_error': str(error)[:2000]})
            self._notify_quotation_decision_review(_('Odoo could not apply the action: %s', str(error)[:500]))

    def _apply_appointment_voice_decision(self, artifact):
        """Record an explicit Vapi yes/no; archive an appointment only on a clear no."""
        self.ensure_one()
        company = self.company_id
        if (self.event_type != 'appointment_confirmation'
                or self.appointment_decision != 'pending'
                or not company.dotbd_voip_outbound_appointment_voice_confirmation
                or self.state not in ('completed', 'failed')):
            return
        if self.state == 'failed':
            self.write({'appointment_decision': 'no_response'})
            reason = _('The call failed before the attendee could answer.')
        elif company.dotbd_voip_enable_recording and not self.external_recording_attachment_id:
            self.write({'appointment_decision': 'review'})
            reason = _('The required call recording was not available, so the appointment was left unchanged.')
        else:
            source = self._source_record()
            if not source or source._name != 'calendar.event' or not source.active:
                self.write({'appointment_decision': 'review'})
                reason = _('The calendar event is unavailable or already archived.')
            else:
                decision = self._vapi_quotation_outcome(artifact)
                if decision in ('no_response', 'review'):
                    self.write({'appointment_decision': decision})
                    reason = (_('No attendee speech was detected.') if decision == 'no_response'
                              else _('The attendee response was unclear; the appointment was left unchanged.'))
                else:
                    try:
                        is_cancelled = decision == 'cancelled'
                        if is_cancelled:
                            source.sudo().write({'active': False})
                        self.write({'appointment_decision': 'cancelled' if is_cancelled else 'confirmed'})
                        text = (_('The attendee declined and the calendar appointment was archived.')
                                if is_cancelled else _('The attendee confirmed the calendar appointment.'))
                        attachments = ([self.external_recording_attachment_id.id]
                                       if self.external_recording_attachment_id else [])
                        transcript_html = Markup('')
                        if self.external_transcript:
                            transcript_html = Markup('<p><strong>%s</strong></p><pre>%s</pre>') % (
                                escape(_('Call transcript')), escape(self.external_transcript))
                        body = Markup('<p>%s</p>%s') % (escape(text), transcript_html)
                        self.message_post(body=body, attachment_ids=attachments)
                        source.sudo().message_post(body=body, attachment_ids=attachments)
                        return
                    except Exception as error:
                        self.write({'appointment_decision': 'review', 'last_error': str(error)[:2000]})
                        reason = _('Odoo could not apply the appointment response: %s', str(error)[:500])
        self.message_post(body=_('Appointment voice response needs staff review: %s', reason))
        managers = self.env.ref('dotbd_voip.group_voip_manager').sudo().user_ids.filtered(
            lambda user: user.active and company in user.company_ids)
        for admin in managers:
            admin.partner_id.sudo().activity_schedule(
                'mail.mail_activity_data_todo', user_id=admin.id,
                summary=_('Review appointment call response'),
                note=_('%(call)s: %(reason)s', call=self.display_name, reason=reason))

    def _notify_verification_result(self):
        self.ensure_one()
        if self.event_type != 'order_verification' or self.verification_status == 'confirmed':
            return
        status_label = dict(self._fields['verification_status'].selection).get(
            self.verification_status, self.verification_status)
        note = _('Vapi website order verification finished with result: %s.', status_label)
        self.message_post(body=note)
        source = self._source_record()
        if source and hasattr(source, 'message_post'):
            source.message_post(body=_('%(job)s — %(result)s', job=self.display_name, result=status_label))
        admins = self.env.ref('dotbd_voip.group_voip_manager').sudo().user_ids.filtered(
            lambda user: user.active and self.company_id in user.company_ids)
        for admin in admins:
            admin.partner_id.sudo().activity_schedule(
                'mail.mail_activity_data_todo', user_id=admin.id,
                summary=_('Website order verification needs review'), note=note)

    @api.model
    def _sync_vapi_results(self):
        jobs = self.sudo().search([
            ('state', '=', 'sent'), ('external_call_id', '!=', False),
            ('company_id.dotbd_voip_outbound_call_provider', '=', 'vapi'),
        ], order='call_started desc, id desc', limit=100)
        for job in jobs:
            result = None
            headers = None
            for line in self.env['dotbd.voip.speech.profile'].sudo().search([
                    ('company_id', '=', job.company_id.id), ('provider', '=', 'vapi'), ('api_key', '!=', False)]):
                try:
                    headers = {'Authorization': f'Bearer {line.api_key}'}
                    request = api_request(f'https://api.vapi.ai/call/{job.external_call_id}',
                                      headers=headers)
                    with urlopen(request, timeout=20) as response:
                        result = json.loads(response.read(2 * 1024 * 1024).decode('utf-8'))
                    break
                except (HTTPError, URLError, TimeoutError, ValueError):
                    continue
            if result is None:
                continue
            company = job.company_id.sudo()
            base_url = 'https://api.vapi.ai'
            artifact = result.get('artifact') or {}
            transcript = artifact.get('transcript')
            values = {
                'external_call_status': result.get('status') or job.external_call_status,
                'external_synced_at': fields.Datetime.now(),
            }
            ended_reason = str(result.get('endedReason') or '')
            if ended_reason:
                values['external_call_status'] = f"{result.get('status') or 'ended'}: {ended_reason}"[:250]
            account_limit = any(mark in ended_reason for mark in (
                'subscription-insufficient-credits', 'subscription-frozen', 'subscription-wallet-does-not-exist',
                'subscription-concurrency-limit-reached', 'outbound-daily-limit'))
            if account_limit:
                # Vapi accepted the request but the account could not place it:
                # rest the Vapi line and send the call again through the fallback.
                vapi_lines = self.env['dotbd.voip.speech.profile'].sudo().search([
                    ('company_id', '=', job.company_id.id), ('provider', '=', 'vapi')])
                vapi_lines._set_status({
                    'retry_after': fields.Datetime.now() + timedelta(
                        minutes=5 if 'concurrency' in ended_reason else 60 * 6),
                    'last_error': _('Vapi refused the call: %s', ended_reason)[:250],
                    'last_failure_kind': 'quota'})
                values.update({'state': 'ready' if job.audio_binary else 'queued',
                               'scheduled_at': fields.Datetime.now(), 'external_call_id': False,
                               'last_error': _('Vapi could not place the call (%s); retrying through the next provider.',
                                               ended_reason)})
                job.write(values)
                job.message_post(body=values['last_error'])
                continue
            unreached = (ended_reason in ('customer-busy', 'customer-did-not-answer', 'voicemail',
                                          'silence-timed-out', 'manually-canceled')
                         or ended_reason.startswith(('call.start.error', 'call.in-progress.error',
                                                     'pipeline-error', 'twilio-', 'vonage-')))
            if result.get('status') in ('ended', 'completed') and unreached:
                reason_text = {
                    'customer-busy': _('the customer was busy'),
                    'customer-did-not-answer': _('the customer did not answer'),
                    'voicemail': _('the call reached voicemail'),
                    'silence-timed-out': _('nobody spoke on the line'),
                    'manually-canceled': _('the call was cancelled in Vapi'),
                }.get(ended_reason, ended_reason)
                values.update({'state': 'failed', 'call_finished_at': fields.Datetime.now(),
                               'last_error': _('Vapi call ended without reaching the customer: %s.', reason_text)})
            elif result.get('status') in ('ended', 'completed'):
                values.update({'state': 'completed', 'call_finished_at': fields.Datetime.now()})
            elif result.get('status') == 'failed':
                values.update({'state': 'failed', 'call_finished_at': fields.Datetime.now(),
                               'last_error': _('Vapi reported that the call failed.')})
            if (job.event_type == 'order_verification'
                    and job.verification_status == 'pending'
                    and result.get('status') in ('ended', 'completed', 'failed')):
                verification_status, verification_digit = self._vapi_verification_outcome(artifact)
                values.update({
                    'verification_status': verification_status,
                    'verification_digit': verification_digit,
                })
            if ((company.dotbd_voip_enable_transcription or job.quotation_decision == 'pending'
                 or job.appointment_decision == 'pending')
                    and isinstance(transcript, str) and transcript):
                values['external_transcript'] = transcript[:200000]
            job.write(values)
            if 'verification_status' in values and verification_status != 'confirmed':
                job._notify_verification_result()
            if (company.dotbd_voip_enable_recording and not job.external_recording_attachment_id
                    and result.get('status') in ('ended', 'completed')):
                try:
                    recording_request = api_request(
                        f'{base_url}/call/{job.external_call_id}/mono-recording', headers=headers)
                    with urlopen(recording_request, timeout=45) as response:
                        content_type = response.headers.get_content_type()
                        audio = response.read(32 * 1024 * 1024 + 1)
                    if audio and len(audio) <= 32 * 1024 * 1024:
                        extension = 'wav' if audio.startswith(b'RIFF') else 'mp3'
                        attachment = self.env['ir.attachment'].sudo().create({
                            'name': f'vapi-call-{job.external_call_id}.{extension}',
                            'type': 'binary', 'datas': base64.b64encode(audio),
                            'mimetype': content_type if content_type in ('audio/wav', 'audio/mpeg')
                            else ('audio/wav' if extension == 'wav' else 'audio/mpeg'),
                            'res_model': job._name, 'res_id': job.id,
                        })
                        job.external_recording_attachment_id = attachment
                except (HTTPError, URLError, TimeoutError):
                    job.message_post(body=_('Call recording could not be downloaded from Vapi.'))
            if (job.event_type == 'sale_lifecycle' and job.quotation_decision != 'pending'
                    and job.external_recording_attachment_id
                    and result.get('status') in ('ended', 'completed')):
                source = job._source_record()
                if source and source._name == 'sale.order':
                    source.sudo().message_post(
                        body=_('Automated quotation call recording: %s', job.display_name),
                        attachment_ids=[job.external_recording_attachment_id.id])
            job._apply_quotation_voice_decision(artifact)
            job._apply_appointment_voice_decision(artifact)

    @api.model
    def _outbound_window(self, company, now=None):
        """Return (is_open, next_open_utc, timezone) for this company's daily window."""
        now = now or fields.Datetime.now()
        now = pytz.UTC.localize(now) if not now.tzinfo else now.astimezone(pytz.UTC)
        timezone = pytz.timezone(company.dotbd_voip_outbound_timezone or 'Asia/Dhaka')
        local_now = now.astimezone(timezone)
        start_minutes = round(company.dotbd_voip_outbound_start_hour * 60)
        end_minutes = round(company.dotbd_voip_outbound_end_hour * 60)
        start = (start_minutes // 60, start_minutes % 60)
        end = (end_minutes // 60, end_minutes % 60)
        current = (local_now.hour, local_now.minute)
        if start_minutes < end_minutes:
            is_open = start <= current < end
            next_day = local_now.date() if current < start else local_now.date() + timedelta(days=1)
        else:
            is_open = current >= start or current < end
            next_day = local_now.date() if end <= current < start else local_now.date() + timedelta(days=1)
        if is_open:
            return True, now.replace(tzinfo=None), timezone

        local_open = datetime.combine(next_day, datetime.min.time()).replace(
            hour=start[0], minute=start[1])
        try:
            utc_open = timezone.localize(local_open, is_dst=None).astimezone(pytz.UTC)
        except pytz.AmbiguousTimeError:
            utc_open = timezone.localize(local_open, is_dst=False).astimezone(pytz.UTC)
        except pytz.NonExistentTimeError:
            # DST transitions can skip a local wall-clock time; move to the first valid minute.
            for minute in range(1, 181):
                candidate = local_open + timedelta(minutes=minute)
                try:
                    utc_open = timezone.localize(candidate, is_dst=None).astimezone(pytz.UTC)
                    break
                except (pytz.AmbiguousTimeError, pytz.NonExistentTimeError):
                    continue
            else:
                raise UserError(_('Could not resolve the next AI calling-window opening time.'))
        return False, utc_open.replace(tzinfo=None), timezone

    def _defer_outside_call_window(self, now=None):
        """Keep an outbound job queued until its configured local-time window opens."""
        self.ensure_one()
        company = self.company_id
        if (not company.dotbd_voip_outbound_hours_enabled or self.force_send
                or self.state not in ('queued', 'ready')):
            return False
        is_open, next_open, timezone = self._outbound_window(company, now)
        if is_open:
            if self.pending_reason:
                self.write({'pending_reason': False})
            return False
        local_open = pytz.UTC.localize(next_open).astimezone(timezone)
        reason = _('Outside AI calling hours (%(start)s–%(end)s, %(tz)s). Scheduled for %(next)s.',
                   start=self._format_company_hour(company.dotbd_voip_outbound_start_hour),
                   end=self._format_company_hour(company.dotbd_voip_outbound_end_hour),
                   tz=timezone.zone, next=local_open.strftime('%Y-%m-%d %H:%M'))
        changed = self.pending_reason != reason or self.scheduled_at != next_open
        self.write({'scheduled_at': next_open, 'pending_reason': reason})
        if changed:
            self.message_post(body=reason)
        return True

    @api.model
    def _format_company_hour(self, hour):
        minutes = round(hour * 60)
        return f'{minutes // 60:02d}:{minutes % 60:02d}'

    @api.model
    def _cron_outbound_calls(self):
        self = self.sudo()
        self._sync_vapi_results()
        companies = self.env['res.company'].sudo().search([
            ('dotbd_voip_enable_outbound_automation', '=', True),
        ])
        for company in companies:
            abandoned = self.search([('company_id', '=', company.id), ('state', '=', 'sent'),
                                     ('call_started', '<', fields.Datetime.now() - timedelta(hours=3))])
            if abandoned:
                abandoned._repair_stuck(_('Closed automatically: no end-of-call signal for 3 hours.'))
            self._scan_source_events(company)
            # Dispatch only audio prepared by a previous cron transaction; the
            # PBX's independent HTTP fetch must see committed audio attachments.
            due_time = fields.Datetime.now()
            ready_domain = [
                '&', ('company_id', '=', company.id),
                '&', ('state', '=', 'ready'),
                '|', ('scheduled_at', '=', False), ('scheduled_at', '<=', due_time),
            ]
            # Mark due ready calls as pending even when every provider slot is busy.
            # This makes the schedule and its chatter reason visible immediately.
            if company.dotbd_voip_outbound_hours_enabled:
                for waiting_job in self.search(ready_domain, order='scheduled_at, id', limit=1000):
                    waiting_job._defer_outside_call_window(due_time)
            # `sent` jobs remain active until the PBX hangup callback (or Vapi
            # status sync) marks them complete. Ignore legacy orphaned jobs
            # older than the three-hour fail-safe window.
            dispatch_slots = self._outbound_dispatch_slots(company, due_time)
            ready = (self.search(ready_domain, order='scheduled_at, id', limit=dispatch_slots)
                     if dispatch_slots else self.browse())
            spacing = (timedelta(minutes=max(1, company.dotbd_voip_outbound_spacing_minutes or 2))
                       if company.dotbd_voip_outbound_spacing_enabled else None)
            last_started = self.search([
                ('company_id', '=', company.id), ('call_started', '!=', False)],
                order='call_started desc', limit=1).call_started if spacing else False
            for job in ready:
                if job._defer_outside_call_window(due_time):
                    continue
                if (spacing and not job.force_send and last_started
                        and fields.Datetime.now() < last_started + spacing):
                    # One call per gap; wake the dispatcher exactly when the gap ends. Keep
                    # going: a call an administrator forced may be further down the list.
                    self.env.ref('dotbd_voip.ir_cron_dotbd_voip_outbound_calls').sudo()._trigger(
                        last_started + spacing)
                    continue
                if not job._automation_enabled(company, job.event_type):
                    job.state = 'cancelled'
                    continue
                if job.event_type == 'invoice_reminder' and not job._refresh_invoice_summary():
                    job.state = 'cancelled'
                    continue
                if job.event_type in ('sale_lifecycle', 'appointment_confirmation'):
                    source = job._source_record()
                    if (not source or (job.event_type == 'sale_lifecycle' and source.state == 'cancel')
                            or (job.event_type == 'appointment_confirmation'
                                and (not source.active or not source.start
                                     or source.start < fields.Datetime.now()))):
                        job.state = 'cancelled'
                        continue
                    if (job.event_type == 'sale_lifecycle' and source.state in ('draft', 'sent')
                            and company.dotbd_voip_outbound_quote_voice_confirmation
                            and job.quotation_decision == 'not_applicable'):
                        # A not-yet-dialed queued quotation can adopt the current opt-in setting.
                        job.quotation_decision = 'pending'
                latest_script = job._call_script_with_notice()
                if latest_script != job.script_text:
                    job.write({'state': 'queued', 'audio_binary': False,
                               'audio_filename': False, 'script_text': False,
                               'opening_prompt_id': False, 'closing_prompt_id': False,
                               'audio_uses_cached_bookends': False})
                    continue
                if (job.audio_uses_cached_bookends
                        and not (job.opening_prompt_id and job.closing_prompt_id
                                 and job.opening_prompt_id.active and job.closing_prompt_id.active
                                 and job.opening_prompt_id.audio_binary
                                 and job.closing_prompt_id.audio_binary)):
                    job.write({'state': 'queued', 'audio_binary': False, 'audio_filename': False,
                               'script_text': False, 'opening_prompt_id': False,
                               'closing_prompt_id': False, 'audio_uses_cached_bookends': False})
                    continue
                try:
                    job._originate()
                    if job.force_send:
                        job.write({'force_send': False, 'pending_reason': False})
                    dispatch_slots -= 1
                    if spacing:
                        last_started = fields.Datetime.now()
                except AiProvidersCoolingDown as error:
                    job.write({'state': 'ready', 'scheduled_at': error.retry_at,
                               'last_error': str(error)[:2000]})
                    job.message_post(body=_(
                        'AI provider cooldown prevented dialing. This call is queued to retry at %s.',
                        fields.Datetime.to_string(error.retry_at)))
                except Exception as error:
                    if job._is_transient_dispatch_error(error) and job.attempt_count + 1 < self.UNANSWERED_MAX_ATTEMPTS:
                        # Middleware or PBX briefly unreachable: delay the call, do not lose it.
                        job.write({'state': 'ready', 'attempt_count': job.attempt_count + 1,
                                   'scheduled_at': fields.Datetime.now() + timedelta(minutes=5),
                                   'last_error': _('The phone system could not be reached; retrying in 5 minutes. %s',
                                                   str(error)[:1500])})
                        job.message_post(body=_('Dialing postponed 5 minutes: the phone system could not be reached.'))
                    else:
                        job.write({'state': 'failed', 'attempt_count': job.attempt_count + 1,
                                   'last_error': str(error)[:2000]})
                        job._notify_outbound_failure(_('dispatch'), error)
                # A dialed call must stay "sent" even if a later job breaks the
                # run: a rollback would put it back to ready and call twice.
                self._commit_progress()
            queued = self.search([
                '&', ('company_id', '=', company.id),
                '&', ('state', '=', 'queued'),
                '|', ('scheduled_at', '=', False), ('scheduled_at', '<=', due_time),
            ], limit=20)
            for job in queued:
                if job._defer_outside_call_window(due_time):
                    continue
                if not job._automation_enabled(company, job.event_type):
                    job.state = 'cancelled'
                    continue
                if job.event_type == 'invoice_reminder' and not job._refresh_invoice_summary():
                    job.state = 'cancelled'
                    continue
                if job.event_type in ('sale_lifecycle', 'appointment_confirmation'):
                    source = job._source_record()
                    if (not source or (job.event_type == 'sale_lifecycle' and source.state == 'cancel')
                            or (job.event_type == 'appointment_confirmation'
                                and (not source.active or not source.start
                                     or source.start < fields.Datetime.now()))):
                        job.state = 'cancelled'
                        continue
                    if (job.event_type == 'sale_lifecycle' and source.state in ('draft', 'sent')
                            and company.dotbd_voip_outbound_quote_voice_confirmation
                            and job.quotation_decision == 'not_applicable'):
                        job.quotation_decision = 'pending'
                try:
                    job._generate_audio()
                except AiProvidersCoolingDown as error:
                    job._defer_provider_cooldown(error)
                except Exception as error:
                    job.write({'state': 'failed', 'attempt_count': job.attempt_count + 1,
                               'last_error': str(error)[:2000]})
                    job._notify_outbound_failure(_('speech generation'), error)
                # Keep each prepared WAV (up to 90 s of provider time) and release locks.
                self._commit_progress()

    UNANSWERED_RETRY_MINUTES = 30
    UNANSWERED_MAX_ATTEMPTS = 3
    STUCK_SENT_MINUTES = 30
    STUCK_WAITING_HOURS = 2

    def _unanswered_values(self, disposition):
        """State for a call the customer did not pick up; busy / no answer is retried twice."""
        self.ensure_one()
        reason = {'BUSY': _('the line was busy'), 'NO ANSWER': _('nobody answered'),
                  'CHANUNAVAIL': _('the number could not be reached'),
                  'CONGESTION': _('the carrier network was congested'),
                  'CANCEL': _('the call was cancelled before it was answered')}.get(
            disposition, _('the PBX reported %s', disposition))
        attempts = self.attempt_count + 1
        if disposition in ('BUSY', 'NO ANSWER', 'CONGESTION') and attempts < self.UNANSWERED_MAX_ATTEMPTS:
            return {'state': 'ready' if self.audio_binary else 'queued', 'attempt_count': attempts,
                    'scheduled_at': fields.Datetime.now() + timedelta(minutes=self.UNANSWERED_RETRY_MINUTES),
                    'call_started': False, 'pending_reason': False,
                    'last_error': _('Not reached (%(reason)s); trying again in %(minutes)s minutes (attempt %(n)s of %(max)s).',
                                    reason=reason, minutes=self.UNANSWERED_RETRY_MINUTES,
                                    n=attempts + 1, max=self.UNANSWERED_MAX_ATTEMPTS)}
        return {'state': 'failed', 'attempt_count': attempts,
                'last_error': _('The customer was not reached: %s.', reason)}

    @staticmethod
    def _is_transient_dispatch_error(error):
        text = str(error).lower()
        return any(mark in text for mark in (
            'connection refused', 'timed out', 'timeout', 'could not synchronize with middleware',
            'middleware did not confirm', 'temporarily unavailable', 'network is unreachable',
            'could not reach', 'errno 111', 'errno 113'))

    @api.model
    def _stuck_domain(self, company=None):
        now = fields.Datetime.now()
        domain = ['|',
                  '&', ('state', '=', 'sent'),
                  '|', ('call_started', '=', False), ('call_started', '<', now - timedelta(minutes=self.STUCK_SENT_MINUTES)),
                  '&', ('state', 'in', ('queued', 'ready')),
                  '&', ('scheduled_at', '!=', False),
                  '&', ('scheduled_at', '<', now - timedelta(hours=self.STUCK_WAITING_HOURS)),
                  ('pending_reason', '=', False)]
        if company:
            domain = ['&', ('company_id', '=', company.id)] + domain
        return domain

    def _repair_stuck(self, reason):
        """Free stuck calls so the queue moves on. Returns how many were repaired."""
        repaired = 0
        for job in self.sudo():
            if job.state == 'sent':
                answered = bool(job.pbx_billsec) or job.external_call_status in ('ended', 'completed')
                job.write({'state': 'completed' if answered else 'failed',
                           'call_finished_at': fields.Datetime.now(),
                           'last_error': False if answered else _(
                               'No end-of-call signal arrived from the phone system; the call was closed so the '
                               'queue can continue. Use Retry if the customer still needs this call.')})
            else:
                # A call that keeps missing its time: rebuild its audio and try again now.
                job.write({'state': 'queued', 'script_text': False, 'audio_binary': False,
                           'audio_filename': False, 'scheduled_at': fields.Datetime.now(),
                           'last_error': False, 'pending_reason': False})
            job.message_post(body=reason)
            repaired += 1
        return repaired

    def action_fix_stuck_queue(self):
        """Dashboard and list button: repair every stuck call of this company and wake the queue."""
        self._can_manage()
        company = self.env.company
        stuck = self.sudo().search(self._stuck_domain(company))
        count = stuck._repair_stuck(_('Repaired by %s with Fix Queue.', self.env.user.name))
        self.env.ref('dotbd_voip.ir_cron_dotbd_voip_outbound_calls').sudo()._trigger()
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'title': _('Outbound queue repaired'), 'type': 'success' if count else 'info',
            'message': (_('%s stuck calls were repaired; the queue is running again.', count) if count
                        else _('Nothing was stuck. The queue was woken up.')),
            'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}

    def _commit_progress(self):
        if not odoo.modules.module.current_test:
            self.env.cr.commit()

    @api.model
    def _outbound_dispatch_slots(self, company, now=None):
        """Return spare provider call slots; unfinished legacy calls expire after three hours."""
        now = now or fields.Datetime.now()
        active_count = self.search_count([
            ('company_id', '=', company.id), ('state', '=', 'sent'),
            ('call_started', '>=', now - timedelta(hours=3)),
        ])
        limit = max(1, min(100, company.dotbd_voip_outbound_max_parallel or 1))
        return max(0, limit - active_count)

    def action_retry(self):
        self._can_manage()
        retryable = self.filtered(lambda job: job.state == 'failed')
        for job in retryable:
            next_state = 'ready' if job.audio_binary else 'queued'
            job.write({'state': next_state, 'scheduled_at': fields.Datetime.now(),
                       'last_error': False, 'pending_reason': False, 'force_send': False})
            job.message_post(body=_('Manual retry requested. The calling-hours schedule still applies.'))
        for job in retryable.filtered(lambda item: item.event_type == 'sale_lifecycle'):
            source = job._source_record()
            if (job.company_id.dotbd_voip_outbound_quote_voice_confirmation
                    and source and source._name == 'sale.order' and source.state in ('draft', 'sent')):
                job.quotation_decision = 'pending'

    def action_force_send(self):
        """Prepare speech now and wake the dispatcher for one forced attempt."""
        self._can_manage()
        has_ready_jobs = False
        for job in self.filtered(lambda item: item.state in ('queued', 'ready')):
            job.write({'scheduled_at': fields.Datetime.now(), 'force_send': True,
                       'pending_reason': False})
            job.message_post(body=_('Administrator forced this call to send outside the normal calling window.'))
            if not job.audio_binary and job.state == 'queued':
                try:
                    # Generate in this request so a successful result is committed
                    # before the PBX is asked to fetch its attachment.
                    job._generate_audio()
                except AiProvidersCoolingDown as error:
                    job._defer_provider_cooldown(error)
                except Exception as error:
                    job.write({'state': 'failed', 'attempt_count': job.attempt_count + 1,
                               'last_error': str(error)[:2000]})
                    job._notify_outbound_failure(_('speech generation'), error)
            has_ready_jobs = has_ready_jobs or job.state == 'ready'

        if has_ready_jobs:
            # The cron dispatches committed audio and honors parallel-call
            # capacity; triggering it avoids waiting for its five-minute cycle.
            cron = self.env.ref('dotbd_voip.ir_cron_dotbd_voip_outbound_calls').sudo()
            cron._trigger()

    def action_restore_to_queue(self):
        """Restore a cancelled job to its normal queued/ready state and schedule."""
        self._can_manage()
        for job in self.filtered(lambda item: item.state == 'cancelled'):
            job.write({'state': 'ready' if job.audio_binary else 'queued',
                       'scheduled_at': fields.Datetime.now(), 'last_error': False,
                       'pending_reason': False, 'force_send': False})
            job.message_post(body=_('Administrator restored this cancelled call to the normal queue. Calling hours apply.'))

    def action_cancel(self):
        self._can_manage()
        self.filtered(lambda job: job.state in ('queued', 'ready')).write({'state': 'cancelled'})

    def action_done(self):
        """Stop a queued, ready, or failed automation from ever being called again."""
        self._can_manage()
        done_jobs = self.filtered(lambda job: job.state in ('queued', 'ready', 'failed'))
        for job in done_jobs:
            job.write({'state': 'done'})
            job.message_post(body=_(
                'Marked done manually. This automated call will not be retried or dialed.'))

    @api.model
    def _cron_cleanup_outbound_audio(self):
        cutoff = fields.Datetime.now() - timedelta(days=30)
        old_jobs = self.sudo().search([('create_date', '<', cutoff), ('audio_binary', '!=', False)])
        old_jobs.write({'audio_binary': False, 'audio_filename': False, 'script_text': False})
        companies = self.env['res.company'].sudo().search([
            ('dotbd_voip_auto_delete_recordings', '=', True),
            ('dotbd_voip_recording_retention_days', '>', 0),
        ])
        for company in companies:
            retention_days = company.dotbd_voip_recording_retention_days
            recording_cutoff = fields.Datetime.now() - timedelta(days=retention_days)
            expired = self.sudo().search([
                ('company_id', '=', company.id),
                '|', ('call_started', '<', recording_cutoff),
                     '&', ('call_started', '=', False), ('create_date', '<', recording_cutoff),
                '|', ('external_recording_attachment_id', '!=', False),
                     ('recording_attachment_id', '!=', False),
            ])
            attachments = expired.mapped('external_recording_attachment_id')
            attachments |= expired.mapped('recording_attachment_id')
            expired.write({'external_recording_attachment_id': False,
                           'recording_attachment_id': False})
            attachments.unlink()
