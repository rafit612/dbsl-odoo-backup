# -*- coding: utf-8 -*-
"""Provider-specific PBX rate cards and immutable per-call cost snapshots."""
import math
import re

from odoo import api, fields, models, _
from odoo.exceptions import ValidationError


ROUTE_TYPES = [
    ('ip_phone', 'IP phone to IP phone'),
    ('mobile', 'IP phone to cellphone / GSM'),
    ('btcl', 'IP phone to BTCL / landline'),
    ('other', 'Other destination'),
]
BUNDLE_ROUTE_TYPES = [('any', 'All route types')] + ROUTE_TYPES


class DotbdVoipCostRate(models.Model):
    _name = 'dotbd.voip.cost.rate'
    _description = 'PBX Call Cost Rate'
    _order = 'company_id, provider_id, sequence, destination_prefix'
    _check_company_auto = True

    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 index=True)
    provider_id = fields.Many2one('dotbd.voip.provider', required=True, ondelete='restrict',
                                  check_company=True, index=True)
    country_id = fields.Many2one('res.country', string='Destination country', ondelete='restrict')
    destination_type = fields.Selection(ROUTE_TYPES, required=True, default='mobile')
    destination_prefix = fields.Char(
        string='Dial prefix', required=True,
        help='Digits as sent to the PBX, e.g. 8801, 01, or an extension prefix. Use * as a catch-all.')
    currency_id = fields.Many2one('res.currency', required=True,
                                  default=lambda self: self.env.company.currency_id)
    # Carriers quote a price per minute and bill in pulses (e.g. 0.50 BDT/min,
    # 1-second pulse). The pulses only round the call time; the price is per
    # minute. (The column keeps its old name so existing rates stay linked.)
    amount_per_pulse = fields.Monetary(string='Price per minute', currency_field='currency_id', required=True,
                                       help='Carrier price for one minute, e.g. 0.50 BDT. The pulse settings only '
                                            'decide how call time is rounded before this price is applied.')
    initial_pulse_seconds = fields.Integer(string='First pulse (seconds)', required=True, default=1,
                                           help='Minimum first block of call time. 60/1 billing: 60.')
    pulse_seconds = fields.Integer(string='Next pulse (seconds)', required=True, default=1,
                                   help='Time is rounded up to this step after the first pulse. Per-second billing: 1.')
    minimum_seconds = fields.Integer(string='Minimum billable seconds', default=0)
    connection_fee = fields.Monetary(currency_field='currency_id', default=0)
    tax_percent = fields.Float(string='Tax / surcharge (%)', default=0)
    valid_from = fields.Date(required=True, default=fields.Date.context_today, index=True)
    valid_until = fields.Date(index=True)
    _sql_constraints = [
        ('rate_company_provider_prefix_unique', 'UNIQUE(company_id, provider_id, destination_prefix, destination_type, valid_from)', 'A rate for this provider, route, prefix and start date already exists.'),
    ]

    @api.onchange('provider_id')
    def _onchange_provider_company(self):
        if self.provider_id.company_id:
            self.company_id = self.provider_id.company_id

    @api.constrains('provider_id', 'company_id', 'valid_from', 'valid_until',
                    'initial_pulse_seconds', 'pulse_seconds', 'minimum_seconds', 'tax_percent', 'amount_per_pulse')
    def _check_rate(self):
        for rate in self:
            if rate.provider_id.company_id and rate.provider_id.company_id != rate.company_id:
                raise ValidationError(_('The PBX provider belongs to another company.'))
            if rate.valid_until and rate.valid_until < rate.valid_from:
                raise ValidationError(_('The end date must be on or after the start date.'))
            if rate.pulse_seconds < 1 or rate.initial_pulse_seconds < 1 or rate.minimum_seconds < 0:
                raise ValidationError(_('Both pulses must be at least one second and minimum duration cannot be negative.'))
            if rate.amount_per_pulse < 0 or rate.connection_fee < 0 or rate.tax_percent < 0:
                raise ValidationError(_('Rate, connection fee and tax cannot be negative.'))
            if rate.destination_prefix != '*' and not re.fullmatch(r'\d{1,24}', rate.destination_prefix or ''):
                raise ValidationError(_('Use digits for the dial prefix, or * for a catch-all prefix.'))

class DotbdVoipCostBundle(models.Model):
    _name = 'dotbd.voip.cost.bundle'
    _description = 'PBX Purchased Minute Bundle'
    _order = 'valid_until, id'
    _check_company_auto = True

    name = fields.Char(required=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 index=True)
    provider_id = fields.Many2one('dotbd.voip.provider', required=True, ondelete='restrict',
                                  check_company=True, index=True)
    country_id = fields.Many2one('res.country', string='Destination country', ondelete='restrict')
    destination_type = fields.Selection(BUNDLE_ROUTE_TYPES, required=True, default='any')
    currency_id = fields.Many2one('res.currency', required=True,
                                  default=lambda self: self.env.company.currency_id)
    purchase_amount = fields.Monetary(required=True, currency_field='currency_id')
    purchased_minutes = fields.Float(required=True)
    purchased_seconds = fields.Integer(compute='_compute_usage')
    consumed_seconds = fields.Integer(compute='_compute_usage')
    remaining_seconds = fields.Integer(compute='_compute_usage')
    consumed_minutes = fields.Float(compute='_compute_usage', digits=(16, 2))
    remaining_minutes = fields.Float(compute='_compute_usage', digits=(16, 2))
    valid_from = fields.Date(required=True, default=fields.Date.context_today, index=True)
    valid_until = fields.Date(index=True)
    active = fields.Boolean(default=True)
    cost_ids = fields.One2many('dotbd.voip.call.cost', 'bundle_id', string='Usage')

    @api.onchange('provider_id')
    def _onchange_provider_company(self):
        if self.provider_id.company_id:
            self.company_id = self.provider_id.company_id

    def write(self, vals):
        frozen = {'provider_id', 'country_id', 'destination_type', 'currency_id', 'purchase_amount',
                  'purchased_minutes', 'valid_from'}
        if frozen.intersection(vals) and any(bundle.cost_ids for bundle in self):
            raise ValidationError(_('A bundle with recorded use cannot have its purchase details edited. Create a new bundle for a new purchase.'))
        return super().write(vals)

    @api.depends('purchased_minutes', 'cost_ids.bundle_seconds')
    def _compute_usage(self):
        for bundle in self:
            purchased = max(0, int(round((bundle.purchased_minutes or 0) * 60)))
            consumed = sum(bundle.cost_ids.mapped('bundle_seconds'))
            bundle.purchased_seconds = purchased
            bundle.consumed_seconds = consumed
            bundle.remaining_seconds = max(0, purchased - consumed)
            bundle.consumed_minutes = round(consumed / 60.0, 2)
            bundle.remaining_minutes = round(max(0, purchased - consumed) / 60.0, 2)

    @api.constrains('provider_id', 'company_id', 'purchased_minutes', 'purchase_amount', 'valid_from', 'valid_until')
    def _check_bundle(self):
        for bundle in self:
            if bundle.provider_id.company_id and bundle.provider_id.company_id != bundle.company_id:
                raise ValidationError(_('The PBX provider belongs to another company.'))
            if bundle.purchased_minutes <= 0 or bundle.purchase_amount < 0:
                raise ValidationError(_('Purchased minutes must be greater than zero and price cannot be negative.'))
            if bundle.valid_until and bundle.valid_until < bundle.valid_from:
                raise ValidationError(_('The end date must be on or after the start date.'))


class DotbdVoipCallCost(models.Model):
    _name = 'dotbd.voip.call.cost'
    _description = 'PBX Call Cost Snapshot'
    _order = 'call_date desc, id desc'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    call_id = fields.Many2one('dotbd.voip.call', ondelete='cascade', index=True, check_company=True)
    outbound_call_id = fields.Many2one('dotbd.voip.outbound.call', ondelete='cascade', index=True, check_company=True)
    company_id = fields.Many2one('res.company', required=True, index=True)
    provider_id = fields.Many2one('dotbd.voip.provider', ondelete='restrict', index=True, check_company=True)
    partner_id = fields.Many2one('res.partner', ondelete='set null', index=True)
    phone_number = fields.Char(required=True, index=True)
    direction = fields.Selection([('incoming', 'Incoming'), ('outgoing', 'Outgoing')], required=True, index=True)
    call_date = fields.Date(required=True, index=True)
    destination_country_id = fields.Many2one('res.country', ondelete='set null', index=True)
    destination_type = fields.Selection(ROUTE_TYPES + [('unknown', 'Unknown / unrated')], required=True, index=True)
    source = fields.Selection([('pbx_cdr', 'PBX CDR'), ('odoo_duration', 'Odoo call duration')], required=True)
    status = fields.Selection([('confirmed', 'PBX measured'), ('estimated', 'Estimated'), ('unrated', 'No matching rate')], required=True, index=True)
    actual_seconds = fields.Integer(string='Connected seconds', required=True)
    billed_seconds = fields.Integer(string='Billed seconds', required=True)
    initial_pulse_seconds = fields.Integer(string='Initial pulse (seconds)')
    pulse_seconds = fields.Integer(string='Next pulse (seconds)')
    rate_id = fields.Many2one('dotbd.voip.cost.rate', ondelete='restrict', check_company=True)
    rate_name_snapshot = fields.Char()
    amount_per_pulse_snapshot = fields.Monetary(currency_field='rate_currency_id')
    rate_currency_id = fields.Many2one('res.currency', ondelete='restrict')
    connection_fee_snapshot = fields.Monetary(currency_field='rate_currency_id')
    tax_percent_snapshot = fields.Float()
    bundle_id = fields.Many2one('dotbd.voip.cost.bundle', ondelete='restrict', check_company=True)
    bundle_seconds = fields.Integer()
    payg_seconds = fields.Integer()
    rate_amount = fields.Monetary(currency_field='rate_currency_id', help='Cost before conversion to company currency.')
    cost_company_amount = fields.Monetary(currency_field='company_currency_id', string='Cost (company currency)')
    company_currency_id = fields.Many2one(related='company_id.currency_id', store=True)
    _sql_constraints = [
        ('call_cost_call_unique', 'UNIQUE(call_id)', 'A call can have only one cost snapshot.'),
        ('call_cost_outbound_unique', 'UNIQUE(outbound_call_id)', 'An outbound job can have only one cost snapshot.'),
    ]

    @api.depends('call_id.display_name', 'outbound_call_id.name', 'phone_number')
    def _compute_name(self):
        for row in self:
            row.name = (row.call_id.display_name if row.call_id else
                        row.outbound_call_id.name if row.outbound_call_id else row.phone_number)

    @api.model
    def _number_forms(self, digits, country):
        """The dialled digits plus their other form: 01712... <-> 8801712....

        Rates may be written with a national prefix (01) or a country prefix
        (880); a locally dialled mobile number must match either.
        """
        forms = [digits]
        code = str(country.phone_code or '') if country else ''
        if code:
            if digits.startswith('0') and not digits.startswith('00'):
                forms.append(code + digits[1:])
            elif digits.startswith(code):
                forms.append('0' + digits[len(code):])
        return forms

    @api.model
    def _destination_country(self, phone_number, provider, company):
        digits = re.sub(r'\D', '', phone_number or '')
        international = (phone_number or '').strip().startswith('+') or digits.startswith('00')
        if digits.startswith('00'):
            digits = digits[2:]
        if international:
            countries = self.env['res.country'].sudo().search([('phone_code', '!=', False)])
            matches = countries.filtered(lambda country: digits.startswith(str(country.phone_code)))
            country = max(matches, key=lambda item: len(str(item.phone_code)), default=self.env['res.country'])
            return country, digits
        return (provider.trunk_country_id or company.country_id), digits

    @api.model
    def _create_snapshot(self, *, call=False, outbound=False, company, provider, partner, phone_number,
                         direction, call_date, actual_seconds, source):
        if not company.dotbd_voip_enable_call_costing or not provider:
            return self.browse()
        if call or outbound:
            existing = self.sudo().search([('call_id', '=', call.id if call else False),
                                           ('outbound_call_id', '=', outbound.id if outbound else False)], limit=1)
            if existing:
                return existing
        call_day = fields.Date.to_date(call_date) or fields.Date.context_today(self)
        country, digits = self._destination_country(phone_number, provider, company)
        if direction == 'incoming':
            # The carrier charges the calling side; an incoming call costs this line nothing.
            return self.browse()
        forms = self._number_forms(digits, country)
        rates = self.env['dotbd.voip.cost.rate'].sudo().search([
            ('company_id', '=', company.id), ('provider_id', '=', provider.id), ('active', '=', True),
            ('valid_from', '<=', call_day), '|', ('valid_until', '=', False), ('valid_until', '>=', call_day),
        ], order='sequence, id')
        matching = rates.filtered(lambda rate: (not rate.country_id or rate.country_id == country)
                                  and (rate.destination_prefix == '*'
                                       or any(form.startswith(rate.destination_prefix) for form in forms)))
        code = str(country.phone_code or '') if country else ''

        def specificity(prefix):
            # 017 means 88017: compare prefixes in their international form.
            if code and prefix.startswith('0') and not prefix.startswith('00'):
                return len(code) + len(prefix) - 1
            return len(prefix)
        rate = max(matching, key=lambda item: (
            bool(item.country_id), item.destination_prefix != '*',
            specificity(item.destination_prefix or ''), item.valid_from, -item.sequence), default=False)
        base_values = {
            'call_id': call.id if call else False,
            'outbound_call_id': outbound.id if outbound else False,
            'company_id': company.id, 'provider_id': provider.id,
            'partner_id': partner.id if partner else False,
            'phone_number': phone_number, 'direction': direction,
            'call_date': call_day, 'destination_country_id': country.id if country else False,
            'destination_type': rate.destination_type if rate else 'unknown',
            'source': source, 'status': 'unrated' if not rate else ('confirmed' if source == 'pbx_cdr' else 'estimated'),
            'actual_seconds': max(0, int(actual_seconds or 0)),
            'billed_seconds': 0, 'bundle_seconds': 0, 'payg_seconds': 0,
        }
        if rate:
            seconds = base_values['actual_seconds']
            if seconds:
                initial = max(rate.initial_pulse_seconds, rate.minimum_seconds or 0)
                rated_seconds = max(seconds, initial)
                rounded_seconds = initial + int(math.ceil(max(0, rated_seconds - initial) / rate.pulse_seconds) * rate.pulse_seconds)
            else:
                rounded_seconds = 0
            bundle = self._lock_matching_bundle(company, provider, country, rate.destination_type, call_day)
            bundle_seconds = min(rounded_seconds, bundle.remaining_seconds) if bundle else 0
            payg_seconds = max(0, rounded_seconds - bundle_seconds)
            # Bundle usage is valued at its purchased average unit cost; remaining time is free of PAYG charges.
            bundle_amount_rate_currency = (
                bundle.currency_id._convert(bundle.purchase_amount, rate.currency_id, company, call_day)
                if bundle and bundle_seconds else 0.0)
            bundle_amount = (bundle_amount_rate_currency / max(bundle.purchased_minutes * 60, 1) * bundle_seconds
                             if bundle and bundle_seconds else 0.0)
            total = self._priced_total(payg_seconds, rate.amount_per_pulse, rate.connection_fee if rounded_seconds else 0,
                                       rate.tax_percent, bundle_amount)
            company_amount = rate.currency_id._convert(total, company.currency_id, company, call_day)
            base_values.update({
                'destination_type': rate.destination_type,
                'billed_seconds': rounded_seconds, 'pulse_seconds': rate.pulse_seconds,
                'rate_id': rate.id, 'rate_name_snapshot': rate.name,
                'amount_per_pulse_snapshot': rate.amount_per_pulse,
                'rate_currency_id': rate.currency_id.id,
                'connection_fee_snapshot': rate.connection_fee,
                'tax_percent_snapshot': rate.tax_percent,
                'bundle_id': bundle.id if bundle and bundle_seconds else False,
                'bundle_seconds': bundle_seconds, 'payg_seconds': payg_seconds,
                'rate_amount': total, 'cost_company_amount': company_amount,
            })
        return self.sudo().create(base_values)

    @api.model
    def _priced_total(self, payg_seconds, price_per_minute, connection_fee, tax_percent, bundle_amount=0.0):
        """Rounded pay-as-you-go seconds at the per-minute price, plus fee and tax."""
        subtotal = bundle_amount + (payg_seconds / 60.0) * (price_per_minute or 0) + (connection_fee or 0)
        return subtotal * (1 + (tax_percent or 0) / 100.0)

    def action_recalculate_cost(self):
        """Re-price saved records with the per-minute rule, using each record's own tariff.

        Records priced before 2026-10-03 charged the per-minute price for every
        pulse (60 times too much with 1-second pulses).
        """
        if not self.env.user.has_group('dotbd_voip.group_voip_manager'):
            raise ValidationError(_('Only a VoIP administrator can recalculate call costs.'))
        changed = 0
        for row in self.sudo().filtered(lambda item: item.status in ('confirmed', 'estimated') and item.rate_currency_id):
            bundle_amount = 0.0
            if row.bundle_id and row.bundle_seconds:
                purchase = row.bundle_id.currency_id._convert(row.bundle_id.purchase_amount, row.rate_currency_id,
                                                              row.company_id, row.call_date)
                bundle_amount = purchase / max(row.bundle_id.purchased_minutes * 60, 1) * row.bundle_seconds
            total = self._priced_total(row.payg_seconds, row.amount_per_pulse_snapshot,
                                       row.connection_fee_snapshot if row.billed_seconds else 0,
                                       row.tax_percent_snapshot, bundle_amount)
            company_amount = row.rate_currency_id._convert(total, row.company_id.currency_id, row.company_id,
                                                           row.call_date)
            if row.rate_currency_id.compare_amounts(total, row.rate_amount):
                super(DotbdVoipCallCost, row).write({'rate_amount': total, 'cost_company_amount': company_amount})
                changed += 1
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'title': _('Call costs recalculated'), 'type': 'success',
            'message': _('%s cost records were re-priced at the per-minute rate.', changed),
            'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}

    @api.model
    def _lock_matching_bundle(self, company, provider, country, route_type, call_day):
        bundles = self.env['dotbd.voip.cost.bundle'].sudo().search([
            ('company_id', '=', company.id), ('provider_id', '=', provider.id), ('active', '=', True),
            ('valid_from', '<=', call_day), '|', ('valid_until', '=', False), ('valid_until', '>=', call_day),
            '|', ('country_id', '=', False), ('country_id', '=', country.id if country else False),
                ('destination_type', 'in', ['any', route_type]),
        ], order='valid_until, id')
        bundles = bundles.sorted(key=lambda item: (
            not bool(item.country_id), item.destination_type == 'any',
            item.valid_until or fields.Date.to_date('9999-12-31'), item.id))
        for bundle in bundles:
            self.env.cr.execute('SELECT id FROM dotbd_voip_cost_bundle WHERE id = %s FOR UPDATE', [bundle.id])
            self.env.cr.execute('SELECT COALESCE(SUM(bundle_seconds), 0) FROM dotbd_voip_call_cost WHERE bundle_id = %s', [bundle.id])
            consumed = self.env.cr.fetchone()[0]
            remaining = max(0, int(bundle.purchased_minutes * 60) - consumed)
            if remaining:
                bundle.invalidate_recordset(['consumed_seconds', 'remaining_seconds'])
                return bundle
        return self.env['dotbd.voip.cost.bundle']


class DotbdVoipCallCostCapture(models.Model):
    _inherit = 'dotbd.voip.call'

    cost_snapshot_ids = fields.One2many('dotbd.voip.call.cost', 'call_id', string='PBX Cost')

    def write(self, vals):
        result = super().write(vals)
        if {'end_date', 'state'}.intersection(vals):
            for call in self.filtered(lambda row: row.state == 'terminated' and row.end_date
                                      and not row.ai_agent_outbound_job_id):
                provider = (call.user_id.sudo().dotbd_voip_provider_id
                            or call.desk_phone_id.user_ids[:1].sudo().dotbd_voip_provider_id)
                if not provider:
                    continue
                seconds = max(0, int((call.end_date - call.start_date).total_seconds())) if call.start_date else 0
                self.env['dotbd.voip.call.cost']._create_snapshot(
                    call=call, company=call.company_id, provider=provider,
                    partner=call.partner_id, phone_number=call.phone_number,
                    direction=call.direction, call_date=call.start_date or call.end_date,
                    actual_seconds=seconds, source='odoo_duration')
        return result


class DotbdVoipOutboundCostCapture(models.Model):
    _inherit = 'dotbd.voip.outbound.call'

    pbx_provider_id = fields.Many2one('dotbd.voip.provider', string='PBX Provider', readonly=True,
                                      copy=False, ondelete='restrict', check_company=True, index=True)
    pbx_billsec = fields.Integer(string='PBX connected seconds', readonly=True, copy=False)
    pbx_disposition = fields.Char(readonly=True, copy=False)
    cost_snapshot_ids = fields.One2many('dotbd.voip.call.cost', 'outbound_call_id', string='PBX Cost')

    def write(self, vals):
        result = super().write(vals)
        if 'pbx_billsec' in vals:
            for job in self.filtered(lambda row: row.pbx_provider_id and row.call_started):
                self.env['dotbd.voip.call.cost']._create_snapshot(
                    outbound=job, company=job.company_id, provider=job.pbx_provider_id,
                    partner=job.partner_id, phone_number=job.phone_number,
                    direction='outgoing', call_date=job.call_started,
                    actual_seconds=job.pbx_billsec, source='pbx_cdr')
        return result


class DotbdVoipProviderCosting(models.Model):
    _inherit = 'dotbd.voip.provider'

    cost_rate_ids = fields.One2many('dotbd.voip.cost.rate', 'provider_id', string='PBX call rates')
    cost_bundle_ids = fields.One2many('dotbd.voip.cost.bundle', 'provider_id', string='Purchased minute bundles')
