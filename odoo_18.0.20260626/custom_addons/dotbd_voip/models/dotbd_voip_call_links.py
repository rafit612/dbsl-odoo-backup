# -*- coding: utf-8 -*-
from markupsafe import Markup, escape
from datetime import datetime, time, timedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError
from .utils import Domain

from .utils import number_tail

FINAL_STATES = ('terminated', 'missed', 'rejected', 'aborted')


class DotbdVoipCallTag(models.Model):
    _name = 'dotbd.voip.call.tag'
    _description = 'Call Outcome'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    color = fields.Integer()
    active = fields.Boolean(default=True)

    _sql_constraints = [
        ('name_unique', 'UNIQUE(name)', 'This outcome already exists.'),
    ]


class DotbdVoipCall(models.Model):
    _inherit = 'dotbd.voip.call'

    @api.model
    def get_call_dashboard_data(self, days=30, cost_date_from=False, cost_date_to=False):
        if not self.env.user.has_group('dotbd_voip.group_voip_manager'):
            raise AccessError(_('Only VoIP administrators can view the call dashboard.'))
        company = self.env.company
        if not company.dotbd_voip_enable_call_dashboard:
            raise UserError(_('The call dashboard is disabled in Phone settings.'))
        try:
            days = int(days)
        except (TypeError, ValueError):
            days = 30
        days = min(365, max(1, days))
        now = fields.Datetime.now()
        since = datetime.combine(now.date() - timedelta(days=days - 1), time.min)
        domain = [('company_id', '=', company.id), ('create_date', '>=', since)]
        if days <= 30:
            bucket_kind = 'day'
            group_field = 'create_date:day'
        elif days <= 120:
            bucket_kind = 'week'
            group_field = 'create_date:week'
        else:
            bucket_kind = 'month'
            group_field = 'create_date:month'
        volume_groups = self._read_group(domain, groupby=[group_field], aggregates=['__count'])
        volume_by_bucket = {
            (group_date.date() if hasattr(group_date, 'date') else group_date): count
            for group_date, count in volume_groups if group_date
        }
        if bucket_kind == 'day':
            bucket_dates = [since.date() + timedelta(days=offset) for offset in range(days)]
        elif bucket_kind == 'week':
            # Odoo's datetime week grouping starts on Sunday in this locale.
            first_bucket = since.date() - timedelta(days=(since.weekday() + 1) % 7)
            current_bucket = now.date() - timedelta(days=(now.weekday() + 1) % 7)
            bucket_dates = []
            bucket = first_bucket
            while bucket <= current_bucket:
                bucket_dates.append(bucket)
                bucket += timedelta(days=7)
        else:
            first_bucket = since.date().replace(day=1)
            current_bucket = now.date().replace(day=1)
            bucket_dates = []
            bucket = first_bucket
            while bucket <= current_bucket:
                bucket_dates.append(bucket)
                bucket = bucket.replace(year=bucket.year + (bucket.month == 12),
                                        month=1 if bucket.month == 12 else bucket.month + 1)
        label_stride = max(1, len(bucket_dates) // 6)
        call_volume = [{
            'label': bucket_date.strftime('%b %Y' if bucket_kind == 'month' else '%d %b'),
            'count': volume_by_bucket.get(bucket_date, 0),
            'show_label': index % label_stride == 0 or index == len(bucket_dates) - 1,
        } for index, bucket_date in enumerate(bucket_dates)]
        calls = self.search(domain, order='create_date desc', limit=8)

        def when(value):
            # Show times in the viewer's timezone, not raw UTC strings.
            return fields.Datetime.context_timestamp(self, value).strftime('%d %b %Y, %H:%M') if value else ''

        def selection_label(record, field):
            return dict(record._fields[field]._description_selection(self.env)).get(record[field], record[field] or '')
        recordings = self.env['dotbd.voip.recording'].sudo().search(
            [('company_id', '=', company.id), ('recorded_at', '>=', since)], order='recorded_at desc', limit=8)
        recording_count = self.env['dotbd.voip.recording'].sudo().search_count(
            [('company_id', '=', company.id), ('recorded_at', '>=', since)])
        answered_domain = domain + [('state', '=', 'terminated')]
        duration_stats = self._read_group(answered_domain, [], ['duration:avg'])
        average_minutes = (duration_stats[0][0] or 0.0) if duration_stats else 0.0
        by_agent = [(user.id, count) for user, count in self._read_group(
            domain, ['user_id'], ['__count'], limit=10, order='__count desc')]
        request_count = 0
        opportunity_count = 0
        quotation_count = 0
        inbound_sms = sms_forwarded = sms_failed = outgoing_sms = outgoing_sms_failed = outgoing_sms_delivered = 0
        automated_calls = automated_calls_failed = vapi_calls = 0
        order_verifications = verification_confirmed = verification_review = 0
        recent_verifications = []
        pending_ai_calls = failed_ai_calls = stuck_ai_calls = 0
        recent_ai_calls = []
        campaign_data = {'total': 0, 'scheduled': 0, 'running': 0, 'completed': 0,
                         'answered': 0, 'heard_5': 0, 'heard_10': 0, 'failed': 0,
                         'recent': []}
        if 'dotbd.voip.voice.campaign' in self.env:
            Campaign = self.env['dotbd.voip.voice.campaign'].sudo()
            c_domain = [('company_id', '=', company.id), ('create_date', '>=', since)]
            recent_campaigns = Campaign.search(c_domain, order='create_date desc, id desc', limit=8)
            Recipient = self.env['dotbd.voip.voice.campaign.recipient'].sudo()
            recipient_domain = [('campaign_id.create_date', '>=', since),
                                ('campaign_id.company_id', '=', company.id)]
            campaign_data.update({
                'total': Campaign.search_count(c_domain),
                'scheduled': Campaign.search_count(c_domain + [('state', '=', 'queued')]),
                'running': Campaign.search_count(c_domain + [('state', '=', 'running')]),
                'completed': Campaign.search_count(c_domain + [('state', '=', 'done')]),
                'answered': Recipient.search_count(recipient_domain + [('answered', '=', True)]),
                'heard_5': Recipient.search_count(recipient_domain + [('connected_seconds', '>=', 5)]),
                'heard_10': Recipient.search_count(recipient_domain + [('connected_seconds', '>=', 10)]),
                'failed': Recipient.search_count(recipient_domain + [('state', 'in', ['failed', 'busy', 'no_answer', 'rejected'])]),
                'recent': [{
                    'id': row.id, 'name': row.name, 'state': selection_label(row, 'state'),
                    'scheduled_at': when(row.scheduled_at), 'state_key': row.state,
                    'total': row.total_count, 'queued': row.queued_count,
                    'answered': row.answered_count, 'heard_10': row.heard_10_count,
                    'completed_audio': row.completed_audio_count, 'failed': row.failed_count,
                } for row in recent_campaigns],
            })
        costing_data = {
            'enabled': company.dotbd_voip_enable_call_costing,
            'currency': company.currency_id.name,
            'currency_symbol': company.currency_id.symbol or company.currency_id.name,
            'date_from': cost_date_from or fields.Date.to_string(since.date()),
            'date_to': cost_date_to or fields.Date.to_string(now.date()),
            'calls': 0, 'confirmed_amount': 0.0, 'estimated_amount': 0.0,
            'unrated_calls': 0, 'by_provider': [], 'by_route': [], 'recent': [], 'bundles': [],
        }
        if company.dotbd_voip_enable_call_costing and 'dotbd.voip.call.cost' in self.env:
            Ledger = self.env['dotbd.voip.call.cost']
            try:
                cost_from = fields.Date.to_date(cost_date_from) if cost_date_from else since.date()
                cost_to = fields.Date.to_date(cost_date_to) if cost_date_to else now.date()
            except (TypeError, ValueError):
                raise UserError(_('Invalid call-cost date filter.'))
            if not cost_from or not cost_to or cost_from > cost_to:
                raise UserError(_('Call-cost date range is invalid: start date must be before end date.'))
            if (cost_to - cost_from).days > 3660:
                raise UserError(_('Call-cost reports are limited to ten years per query.'))
            cost_domain = [('company_id', '=', company.id), ('call_date', '>=', cost_from),
                           ('call_date', '<=', cost_to)]
            confirmed_groups = Ledger._read_group(
                cost_domain + [('status', '=', 'confirmed')], groupby=[],
                aggregates=['cost_company_amount:sum'])
            estimated_groups = Ledger._read_group(
                cost_domain + [('status', '=', 'estimated')], groupby=[],
                aggregates=['cost_company_amount:sum'])
            costing_data.update(date_from=fields.Date.to_string(cost_from),
                                date_to=fields.Date.to_string(cost_to),
                                calls=Ledger.search_count(cost_domain),
                                confirmed_amount=(confirmed_groups[0][0] or 0.0) if confirmed_groups else 0.0,
                                estimated_amount=(estimated_groups[0][0] or 0.0) if estimated_groups else 0.0,
                                unrated_calls=Ledger.search_count(cost_domain + [('status', '=', 'unrated')]))
            for provider, amount, billed_seconds, bundle_seconds, payg_seconds, count in Ledger._read_group(
                    cost_domain, groupby=['provider_id'],
                    aggregates=['cost_company_amount:sum', 'billed_seconds:sum',
                                'bundle_seconds:sum', 'payg_seconds:sum', '__count']):
                costing_data['by_provider'].append({
                    'id': provider.id if provider else 0,
                    'name': provider.display_name if provider else _('Provider not identified'),
                    'amount': amount or 0.0, 'billed_seconds': billed_seconds or 0,
                    'bundle_seconds': bundle_seconds or 0, 'payg_seconds': payg_seconds or 0,
                    'calls': count or 0,
                })
            for route, amount, count in Ledger._read_group(
                    cost_domain, groupby=['destination_type'],
                    aggregates=['cost_company_amount:sum', '__count']):
                costing_data['by_route'].append({
                    'name': dict(Ledger._fields['destination_type'].selection).get(route, route),
                    'amount': amount or 0.0, 'calls': count or 0,
                })
            costing_data['recent'] = [{
                'id': row.id, 'date': fields.Date.to_string(row.call_date),
                'provider': row.provider_id.display_name or _('Unknown'),
                'phone': row.phone_number, 'country': row.destination_country_id.name or _('Unknown'),
                'route': dict(row._fields['destination_type'].selection).get(row.destination_type),
                'seconds': row.actual_seconds, 'billed_seconds': row.billed_seconds,
                'status': dict(row._fields['status'].selection).get(row.status),
                'amount': row.cost_company_amount,
            } for row in Ledger.search(cost_domain, order='call_date desc, id desc', limit=12)]
            bundles = self.env['dotbd.voip.cost.bundle'].search([
                ('company_id', '=', company.id), ('active', '=', True),
            ], order='valid_until, id', limit=20)
            costing_data['bundles'] = [{
                'name': bundle.name, 'provider': bundle.provider_id.display_name,
                'country': bundle.country_id.name or _('All countries'),
                'route': dict(bundle._fields['destination_type'].selection).get(bundle.destination_type),
                'purchase_amount': bundle.purchase_amount, 'currency': bundle.currency_id.name,
                'purchased_minutes': bundle.purchased_minutes,
                'remaining_seconds': bundle.remaining_seconds,
            } for bundle in bundles]
        if 'dotbd.voip.request' in self.env:
            request_domain = [('company_id', '=', company.id), ('create_date', '>=', since)]
            request_count = self.env['dotbd.voip.request'].search_count(request_domain)
            opportunity_count = self.env['dotbd.voip.request'].search_count(
                request_domain + [('crm_lead_ref', '!=', False)])
            quotation_count = self.env['dotbd.voip.request'].search_count(
                request_domain + [('sale_order_ref', '!=', False)])
        if 'dotbd.voip.sms.log' in self.env:
            sms_domain = [('company_id', '=', company.id), ('received_at', '>=', since)]
            SmsLog = self.env['dotbd.voip.sms.log']
            inbound_sms = SmsLog.search_count(sms_domain + [('direction', '=', 'incoming')])
            sms_forwarded = SmsLog.search_count(sms_domain + [('direction', '=', 'incoming'), ('status', '=', 'forwarded')])
            sms_failed = SmsLog.search_count(sms_domain + [('direction', '=', 'incoming'), ('status', '=', 'failed')])
            outgoing_domain = sms_domain + [('direction', '=', 'outgoing')]
            outgoing_sms = SmsLog.search_count(outgoing_domain)
            outgoing_sms_failed = SmsLog.search_count(outgoing_domain + [('status', '=', 'failed')])
            outgoing_sms_delivered = SmsLog.search_count(outgoing_domain + [('status', 'in', ['sent', 'delivered'])])
        if 'dotbd.voip.outbound.call' in self.env:
            outbound_domain = [('company_id', '=', company.id), ('create_date', '>=', since)]
            Outbound = self.env['dotbd.voip.outbound.call']
            automated_calls = Outbound.search_count(outbound_domain)
            automated_calls_failed = Outbound.search_count(outbound_domain + [('state', '=', 'failed')])
            vapi_calls = Outbound.search_count(outbound_domain + [('external_call_id', '!=', False)])
            verification_domain = outbound_domain + [('event_type', '=', 'order_verification')]
            order_verifications = Outbound.search_count(verification_domain)
            verification_confirmed = Outbound.search_count(
                verification_domain + [('verification_status', '=', 'confirmed')])
            verification_review = Outbound.search_count(
                verification_domain + [('verification_status', 'in', ['review', 'no_response'])])
            recent_verifications = Outbound.search(
                verification_domain, order='create_date desc, id desc', limit=8)
            lifecycle_types = [
                'sale_lifecycle', 'order_confirmation', 'delivery_update', 'invoice_reminder',
            ]
            lifecycle_domain = [('company_id', '=', company.id), ('event_type', 'in', lifecycle_types)]
            pending_ai_calls = Outbound.search_count(
                lifecycle_domain + [('state', 'in', ['queued', 'ready'])])
            failed_ai_calls = Outbound.search_count(lifecycle_domain + [('state', '=', 'failed')])
            stuck_ai_calls = Outbound.search_count(Outbound._stuck_domain(company))
            recent_ai_calls = Outbound.search(
                [('company_id', '=', company.id), ('event_type', 'in', lifecycle_types),
                 ('state', 'in', ['queued', 'ready', 'failed'])],
                order='scheduled_at asc, create_date desc, id desc', limit=12)

        usage_by_model = {}
        Usage = self.env['dotbd.voip.ai.usage']
        usage_groups = Usage._read_group(
            [('company_id', '=', company.id), ('create_date', '>=', since)],
            groupby=['provider', 'model'],
            aggregates=['prompt_tokens:sum', 'response_tokens:sum', 'total_tokens:sum',
                        'characters:sum', '__count'],
        )
        for provider, model, prompt_tokens, response_tokens, total_tokens, characters, request_count in usage_groups:
            usage_by_model[(provider, model)] = {
                'prompt_tokens': prompt_tokens or 0,
                'response_tokens': response_tokens or 0,
                'total_tokens': total_tokens or 0,
                'characters': characters or 0,
                'requests': request_count or 0,
            }
        purpose_labels = dict(Usage._fields['purpose']._description_selection(self.env))
        ai_job_usage = [{
            'job': purpose_labels.get(purpose, purpose), 'total_tokens': total or 0,
            'characters': characters or 0, 'requests': count or 0,
        } for purpose, total, characters, count in Usage._read_group(
            [('company_id', '=', company.id), ('create_date', '>=', since)],
            groupby=['purpose'], aggregates=['total_tokens:sum', 'characters:sum', '__count'])]

        Profile = self.env['dotbd.voip.speech.profile']
        profiles = Profile.search([('company_id', '=', company.id)], order='sequence, id')
        provider_labels = dict(Profile._fields['provider'].selection)
        task_labels = {'text': _('Text'), 'transcribe': _('Transcription'),
                       'speech': _('Speech'), 'live': _('Live call')}
        provider_usage = {}
        model_configs = {}
        ai_warnings = []
        for provider, label in provider_labels.items():
            provider_usage[provider] = {
                'provider': provider, 'label': label, 'profiles': 0, 'active_profiles': 0,
                'models_count': 0, 'enabled_models_count': 0, 'usage_value': 0,
                'usage_limit': 0, 'usage_unit': '', 'usage_detail': '',
                'status': 'not_configured', 'reset_at': '',
            }

        for profile in profiles:
            summary = provider_usage[profile.provider]
            summary['profiles'] += 1
            if profile.active:
                summary['active_profiles'] += 1
            if profile.active and profile.state == 'error':
                summary['status'] = 'error'
            elif profile.active and profile.state == 'resting' and summary['status'] != 'error':
                summary['status'] = 'resting'
            elif profile.active and summary['status'] == 'not_configured':
                summary['status'] = 'ready'
            if profile.active and profile.state in ('resting', 'error'):
                ai_warnings.append({
                    'severity': 'danger' if profile.state == 'error' else 'warning',
                    'title': _('%(provider)s provider needs attention', provider=profile.name or provider_labels[profile.provider]),
                    'detail': _('Open AI Providers to review its connection or reset time.'),
                })
            if (profile.last_model_failure_at and profile.last_model_failure_at >= since):
                failure_labels = {
                    'quota': _('quota exceeded'), 'rate_limit': _('rate limited'),
                    'provider_error': _('provider request failed'),
                }
                ai_warnings.append({
                    'severity': 'warning',
                    'title': _('%(provider)s model %(model)s recently failed',
                               provider=profile.name or provider_labels[profile.provider],
                               model=profile.last_failed_model or _('Unknown')),
                    'detail': _('%(reason)s at %(time)s. Odoo may have used a fallback model.',
                                reason=failure_labels.get(profile.last_failure_kind, _('provider request failed')),
                                time=fields.Datetime.to_string(profile.last_model_failure_at)),
                })
            if (profile.active and profile.provider == 'elevenlabs' and profile.usage_percent >= 90 and
                    (profile.external_character_limit or profile.monthly_character_limit)):
                ai_warnings.append({
                    'severity': 'danger' if profile.usage_percent >= 100 else 'warning',
                    'title': (_('%s character allowance reached', profile.name or provider_labels[profile.provider])
                              if profile.usage_percent >= 100 else
                              _('%s character allowance is nearly reached', profile.name or provider_labels[profile.provider])),
                    'detail': _('Speech generation may fall back or wait until its reset.'),
                })

            for task in ('text', 'transcribe', 'speech', 'live'):
                configured = profile.model_ids.filtered(lambda row: row.task == task)
                names = [(row.name, row.enabled) for row in configured]
                if not names:
                    names = [(name.strip(), True) for name in
                             (profile[f'{task}_models'] or '').split(',') if name.strip()]
                for model_name, enabled in names:
                    key = (profile.provider, task, model_name)
                    row = model_configs.setdefault(key, {
                        'provider': profile.provider, 'provider_label': provider_labels[profile.provider],
                        'task': task_labels[task], 'model': model_name, 'enabled': False,
                    })
                    row['enabled'] = row['enabled'] or bool(enabled and profile.active)
                    summary['models_count'] += 1
                    if enabled and profile.active:
                        summary['enabled_models_count'] += 1

            if profile.provider == 'elevenlabs':
                summary['usage_unit'] = _('characters')
                if profile.external_character_limit:
                    summary['usage_value'] += profile.external_characters_used
                    summary['usage_limit'] += profile.external_character_limit
                    if profile.external_reset_at and not summary['reset_at']:
                        summary['reset_at'] = fields.Datetime.to_string(profile.external_reset_at)
                else:
                    summary['usage_value'] += profile.local_characters_used
                    summary['usage_limit'] += profile.monthly_character_limit
                summary['usage_detail'] = _('Account-level character usage; model split is not provided by ElevenLabs.')

        ai_model_usage = []
        for key, row in model_configs.items():
            totals = usage_by_model.get((row['provider'], row['model']), {})
            ai_model_usage.append({
                **row,
                'prompt_tokens': totals.get('prompt_tokens', 0),
                'response_tokens': totals.get('response_tokens', 0),
                'total_tokens': totals.get('total_tokens', 0),
                'characters': totals.get('characters', 0),
                'requests': totals.get('requests', 0),
                'usage_detail': (_('Provider-reported tokens') if row['provider'] in ('gemini', 'groq') else
                                 _('Account-level quota only') if row['provider'] == 'elevenlabs' else
                                 _('Vapi manages the assistant model outside Odoo')),
            })
        # Keep usage visible for models that were removed from configuration after
        # they handled calls during the selected period.
        configured_usage = {(row['provider'], row['model']) for row in ai_model_usage}
        for (provider, model), totals in usage_by_model.items():
            if (provider, model) not in configured_usage:
                ai_model_usage.append({
                    'provider': provider, 'provider_label': provider_labels.get(provider, provider),
                    'task': _('Previously configured'), 'model': model, 'enabled': False,
                    'prompt_tokens': totals['prompt_tokens'],
                    'response_tokens': totals['response_tokens'],
                    'total_tokens': totals['total_tokens'], 'requests': totals['requests'],
                    'characters': totals['characters'],
                    'usage_detail': _('Provider-reported tokens; this model is no longer configured.'),
                })
        for provider in ('gemini', 'groq'):
            summary = provider_usage.get(provider)
            if summary:
                summary['usage_unit'] = _('tokens')
                summary['usage_value'] = sum(
                    totals['total_tokens'] for (usage_provider, _model), totals in usage_by_model.items()
                    if usage_provider == provider)
                summary['usage_detail'] = _('Provider-reported input and output tokens in this dashboard period.')
        if provider_usage.get('vapi'):
            provider_usage['vapi']['usage_value'] = vapi_calls
            provider_usage['vapi']['usage_unit'] = _('calls')
            provider_usage['vapi']['usage_detail'] = _('Vapi calls placed in this dashboard period; model/token billing is not exposed by this call log.')
        ai_model_usage.sort(key=lambda row: (-row['total_tokens'], row['provider_label'], row['task'], row['model']))

        token_budget = company.dotbd_voip_ai_monthly_token_budget
        tokens_remaining = company.dotbd_voip_ai_tokens_remaining
        if token_budget and tokens_remaining <= 0 and company.dotbd_voip_ai_tokens_used >= token_budget:
            ai_warnings.append({
                'severity': 'danger', 'title': _('Monthly Odoo AI token budget reached'),
                'detail': _('AI features are paused until the budget resets or an administrator changes the limit.'),
            })
        ai_warnings.sort(key=lambda item: item['severity'] != 'danger')
        return {
            'period_label': _('Last %s days', days),
            'call_volume': call_volume,
            'total_calls': self.search_count(domain),
            'incoming_calls': self.search_count(domain + [('direction', '=', 'incoming')]),
            'outgoing_calls': self.search_count(domain + [('direction', '=', 'outgoing')]),
            'missed_calls': self.search_count(domain + [('state', '=', 'missed')]),
            'recordings': recording_count,
            'average_minutes': round(average_minutes, 1),
            'customer_requests': request_count,
            'opportunities': opportunity_count,
            'quotations': quotation_count,
            'inbound_sms': inbound_sms,
            'sms_forwarded': sms_forwarded,
            'sms_failed': sms_failed,
            'outgoing_sms': outgoing_sms,
            'outgoing_sms_failed': outgoing_sms_failed,
            'outgoing_sms_delivered': outgoing_sms_delivered,
            'automated_outbound_calls': automated_calls,
            'automated_outbound_failed': automated_calls_failed,
            'vapi_calls': vapi_calls,
            'order_verifications': order_verifications,
            'verification_confirmed': verification_confirmed,
            'verification_review': verification_review,
            'pending_ai_calls': pending_ai_calls,
            'failed_ai_calls': failed_ai_calls,
            'stuck_ai_calls': stuck_ai_calls,
            'recent_ai_calls': [{
                'id': row.id,
                'name': row.name,
                'phone': row.phone_number,
                'event_type': dict(row._fields['event_type'].selection).get(
                    row.event_type, row.event_type),
                'state': selection_label(row, 'state'),
                'state_key': row.state,
                'scheduled_at': when(row.scheduled_at or row.create_date),
                'stage': row._dashboard_stage_summary(),
            } for row in recent_ai_calls],
            'voice_campaigns': campaign_data,
            'call_costing': costing_data,
            'recent_verifications': [{
                'id': row.id, 'name': row.name, 'phone': row.phone_number,
                'date': when(row.create_date),
                'state': selection_label(row, 'state'),
                'verification_status': dict(row._fields['verification_status'].selection).get(
                    row.verification_status, row.verification_status),
            } for row in recent_verifications],
            'ai_tokens_this_month': company.dotbd_voip_ai_tokens_used,
            'ai_token_budget': company.dotbd_voip_ai_monthly_token_budget,
            'ai_tokens_remaining': company.dotbd_voip_ai_tokens_remaining,
            'ai_token_reset_at': fields.Date.to_string(company.dotbd_voip_ai_token_reset_at),
            'ai_provider_usage': list(provider_usage.values()),
            'ai_model_usage': ai_model_usage,
            'ai_job_usage': ai_job_usage,
            'ai_warnings': ai_warnings,
            'recent_sms': [{
                'id': row.id, 'phone': row.sender, 'name': row.sender_name or row.sender,
                'date': when(row.received_at), 'status': selection_label(row, 'status'),
                'direction': selection_label(row, 'direction'),
                'body': (row.body or '')[:160],
            } for row in self.env['dotbd.voip.sms.log'].search(
                [('company_id', '=', company.id), ('received_at', '>=', since)], order='received_at desc', limit=8)]
                if 'dotbd.voip.sms.log' in self.env else [],
            'recent_recordings': [{
                'id': row.id, 'phone': row.phone_number, 'name': row.partner_id.display_name or row.phone_number,
                'date': when(row.recorded_at), 'source': selection_label(row, 'source'),
                'favorite': row.favorite,
            } for row in recordings],
            'agents': [{
                'name': self.env['res.users'].browse(row[0]).display_name if row[0] else _('Unassigned'),
                'count': row[1],
            } for row in by_agent],
            'recent_calls': [{
                'id': call.id, 'name': call.display_name, 'phone': call.phone_number,
                'direction': selection_label(call, 'direction'), 'state': selection_label(call, 'state'),
                'state_key': call.state,
                'date': when(call.create_date),
                'duration': round(call.duration or 0.0, 1),
            } for call in calls],
        }

    tag_ids = fields.Many2many('dotbd.voip.call.tag', string='Outcome')
    recording_attachment_id = fields.Many2one('ir.attachment', string='Recording', readonly=True,
                                              copy=False, ondelete='set null')
    logged = fields.Boolean(readonly=True, copy=False,
                            help='The call summary was posted in the related chatter.')
    related_html = fields.Html(string='Linked Records', compute='_compute_related_html',
                               sanitize=False)

    # ------------------------------------------------------------------
    # Sources: the apps a call can be linked to
    # ------------------------------------------------------------------

    @api.model
    def _dotbd_voip_sources(self):
        """Models the phone links calls to, in display order. App links
        (CRM, Helpdesk, ...) extend this list. Keys:
          model, label, icon, phone_fields, partner_field (m2o to res.partner,
          or 'id' for res.partner itself), create (label + default context
          keys, or False), order.
        """
        # Apps that are not installed are skipped by _dotbd_voip_available_sources.
        return [{
            'model': 'res.partner', 'label': _('Contacts'), 'icon': 'person',
            'phone_fields': ['phone'], 'partner_field': 'id', 'create': False, 'order': 'id desc',
        }, {
            'model': 'crm.lead', 'label': _('Leads & Opportunities'), 'icon': 'star',
            'phone_fields': ['phone'], 'partner_field': 'partner_id', 'order': 'id desc',
            'create': {'label': _('Opportunity'), 'context': {
                'default_partner_id': 'partner', 'default_phone': 'phone', 'default_type': 'opportunity'}},
        }, {
            'model': 'helpdesk.ticket', 'label': _('Tickets'), 'icon': 'support',
            'phone_fields': ['partner_phone'], 'partner_field': 'partner_id', 'order': 'id desc',
            'create': {'label': _('Ticket'), 'context': {
                'default_partner_id': 'partner', 'default_partner_phone': 'phone'}},
        }, {
            'model': 'sale.order', 'label': _('Sales'), 'icon': 'shopping_cart',
            'phone_fields': [], 'partner_field': 'partner_id', 'order': 'date_order desc, id desc',
            'create': {'label': _('Quotation'), 'context': {'default_partner_id': 'partner'}},
        }, {
            'model': 'project.task', 'label': _('Tasks'), 'icon': 'checklist',
            'phone_fields': ['partner_phone'], 'partner_field': 'partner_id', 'order': 'id desc',
            'create': {'label': _('Task'), 'context': {'default_partner_id': 'partner'}},
        }, {
            'model': 'hr.applicant', 'label': _('Applicants'), 'icon': 'badge',
            'phone_fields': ['partner_phone'], 'partner_field': 'partner_id', 'order': 'id desc',
            'create': {'label': _('Applicant'), 'context': {
                'default_partner_id': 'partner', 'default_partner_phone': 'phone'}},
        }, {
            'model': 'hr.employee', 'label': _('Employees'), 'icon': 'badge',
            'phone_fields': ['work_phone', 'mobile_phone'], 'partner_field': 'work_contact_id',
            'create': False, 'order': 'name',
        }]

    @api.model
    def _dotbd_voip_available_sources(self):
        return [source for source in self._dotbd_voip_sources()
                if source['model'] in self.env and self.env[source['model']].has_access('read')]

    @api.model
    def _dotbd_voip_source_domain(self, source, number, partner):
        Model = self.env[source['model']]
        domain = Domain.FALSE
        if partner:
            commercial = partner.commercial_partner_id
            if source['partner_field'] == 'id':
                domain |= Domain('id', 'child_of', commercial.id)
            elif source['partner_field'] in Model._fields:
                domain |= Domain(source['partner_field'], 'child_of', commercial.id)
        tail = number_tail(number)
        if len(tail) >= 6:
            if 'phone_sanitized' in Model._fields:
                domain |= Domain('phone_sanitized', '=like', f'%{tail}')
            for field in source['phone_fields']:
                if field in Model._fields:
                    # Stored numbers may carry spaces or dashes; the last 4
                    # digits narrow the search, the tail check confirms it.
                    domain |= Domain(field, 'ilike', tail[-4:])
        return domain

    @api.model
    def _dotbd_voip_find_related(self, number, partner, limit=20):
        """Records of every source that belong to this number or contact:
        [(source, records)]."""
        tail = number_tail(number)
        result = []
        for source in self._dotbd_voip_available_sources():
            Model = self.env[source['model']]
            domain = self._dotbd_voip_source_domain(source, number, partner)
            if list(domain) == list(Domain.FALSE):
                continue
            records = Model.search(domain, limit=limit * 3, order=source.get('order', 'id desc'))
            partner_ids = set(partner.commercial_partner_id.child_ids.ids) | set(
                partner.commercial_partner_id.ids) if partner else set()

            def belongs(record):
                if source['partner_field'] == 'id' and record.id in partner_ids:
                    return True
                if source['partner_field'] != 'id' and source['partner_field'] in record._fields \
                        and record[source['partner_field']].id in partner_ids:
                    return True
                return bool(tail) and any(
                    field in record._fields and number_tail(record[field] or '') == tail
                    for field in source['phone_fields'] + ['phone_sanitized'])

            records = records.filtered(belongs)[:limit]
            if records:
                result.append((source, records))
        return result

    @api.depends('phone_number', 'partner_id')
    def _compute_related_html(self):
        for call in self:
            groups = self._dotbd_voip_find_related(call.phone_number, call.partner_id, limit=8)
            if not groups:
                call.related_html = Markup('<p class="text-muted">%s</p>') % _(
                    'Nothing else in Odoo uses this number yet.')
                continue
            parts = []
            for source, records in groups:
                links = Markup(', ').join(
                    Markup('<a href="/odoo/%s/%s">%s</a>') % (source['model'], record.id, record.display_name)
                    for record in records)
                parts.append(Markup('<p><i class="oi me-1" data-icon="%s"></i><strong>%s</strong>: %s</p>') % (
                    source['icon'], source['label'], links))
            call.related_html = Markup('').join(parts)

    # ------------------------------------------------------------------
    # Contact card menus (Create / Go to / History)
    # ------------------------------------------------------------------

    @api.model
    def get_card_actions(self, phone_number='', partner_id=False):
        partner = self.env['res.partner'].browse(partner_id).exists() if partner_id else \
            self._find_partner(phone_number)
        goto = []
        for source, records in self._dotbd_voip_find_related(phone_number, partner):
            if source['model'] == 'res.partner':
                continue
            goto.append({'model': source['model'], 'label': source['label'], 'icon': source['icon'],
                         'count': len(records), 'ids': records.ids})
        create = []
        for source in self._dotbd_voip_available_sources():
            spec = source.get('create')
            if not spec or not self.env[source['model']].has_access('create'):
                continue
            context = {}
            for key, value in spec['context'].items():
                if value == 'partner':
                    context[key] = partner.id or False
                elif value == 'phone':
                    context[key] = phone_number or False
                elif value == 'name':
                    context[key] = partner.name or phone_number or False
                else:
                    context[key] = value
            create.append({'model': source['model'], 'label': spec['label'], 'icon': source['icon'],
                           'context': context})
        history_domain = self._dotbd_voip_history_domain(phone_number, partner)
        return {
            'partner_id': partner.id or False,
            'goto': goto,
            'create': create,
            'tools': self._dotbd_voip_card_tools(phone_number, partner),
            'history_count': self.search_count(history_domain),
        }

    @api.model
    def _dotbd_voip_card_tools(self, phone_number, partner):
        """Extra buttons on the contact card: [{key, label, icon}]. App links
        add theirs (Send SMS) and handle them in _dotbd_voip_run_card_tool."""
        return []

    @api.model
    def run_card_tool(self, key, phone_number='', partner_id=False):
        partner = self.env['res.partner'].browse(partner_id).exists() if partner_id else \
            self._find_partner(phone_number)
        return self._dotbd_voip_run_card_tool(key, phone_number, partner)

    @api.model
    def _dotbd_voip_run_card_tool(self, key, phone_number, partner):
        return False

    @api.model
    def _dotbd_voip_history_domain(self, phone_number, partner):
        domain = Domain.FALSE
        if partner:
            domain |= Domain('partner_id', 'child_of', partner.commercial_partner_id.id)
        tail = number_tail(phone_number)
        if tail:
            domain |= Domain('phone_number', 'like', tail[-4:])
        return domain

    @api.model
    def action_open_history(self, phone_number='', partner_id=False):
        partner = self.env['res.partner'].browse(partner_id).exists() if partner_id else \
            self._find_partner(phone_number)
        tail = number_tail(phone_number)
        calls = self.search(self._dotbd_voip_history_domain(phone_number, partner)).filtered(
            lambda c: (partner and c.partner_id.commercial_partner_id == partner.commercial_partner_id)
            or (tail and number_tail(c.phone_number) == tail))
        action = self.env['ir.actions.act_window']._for_xml_id('dotbd_voip.action_dotbd_voip_call')
        action['domain'] = [('id', 'in', calls.ids)]
        action['context'] = {'create': False}
        action['name'] = _('Call history: %s', partner.name or phone_number)
        return action

    # ------------------------------------------------------------------
    # Posting the call in the related chatter
    # ------------------------------------------------------------------

    def _dotbd_voip_log_target(self):
        self.ensure_one()
        if self.res_model and self.res_id and self.res_model in self.env:
            record = self.env[self.res_model].browse(self.res_id).exists()
            if record and hasattr(record, 'message_post'):
                return record
        return self.partner_id

    def _dotbd_voip_summary_body(self):
        self.ensure_one()
        states = dict(self._fields['state']._description_selection(self.env))
        direction = _('Incoming call') if self.direction == 'incoming' else _('Outgoing call')
        minutes, seconds = divmod(int(round(self.duration * 60)), 60)
        lines = [Markup('<strong>%s</strong> %s · %s') % (direction, self.phone_number, states.get(self.state))]
        if self.state == 'terminated':
            lines.append(escape(_('Duration: %(min)s min %(sec)s s', min=minutes, sec=seconds)))
        if self.user_id:
            lines.append(escape(_('By %s', self.user_id.name)))
        if self.tag_ids:
            lines.append(escape(_('Outcome: %s', ', '.join(self.tag_ids.mapped('name')))))
        if self.note:
            lines.append(escape(self.note))
        return Markup('<br/>').join(lines)

    def _dotbd_voip_post_summary(self, target=None):
        for call in self:
            if not target and not call.company_id.dotbd_voip_log_calls:
                continue
            record = target or call._dotbd_voip_log_target()
            if not record:
                continue
            record.sudo().message_post(
                body=call._dotbd_voip_summary_body(),
                message_type='comment',
                subtype_xmlid='mail.mt_note',
                author_id=call.user_id.partner_id.id or self.env.user.partner_id.id,
            )
            call.sudo().logged = True

    def write(self, vals):
        before = {call.id: call.state for call in self} if 'state' in vals else {}
        result = super().write(vals)
        if vals.get('state') == 'ongoing':
            self.user_id._dotbd_voip_set_on_call(True)
        elif vals.get('state') in FINAL_STATES:
            for user in self.user_id:
                if not self.search_count([('user_id', '=', user.id), ('state', '=', 'ongoing')]):
                    user._dotbd_voip_set_on_call(False)
        if 'state' in vals and vals['state'] in FINAL_STATES:
            self.filtered(lambda c: not c.logged and before.get(c.id) not in FINAL_STATES)._dotbd_voip_post_summary()
        elif self.filtered('logged') and ('note' in vals or 'tag_ids' in vals):
            # The note or outcome is usually written just after the call ended.
            for call in self.filtered('logged'):
                target = call._dotbd_voip_log_target()
                if target and (vals.get('note') or call.tag_ids):
                    parts = []
                    if call.tag_ids:
                        parts.append(escape(_('Outcome: %s', ', '.join(call.tag_ids.mapped('name')))))
                    if vals.get('note'):
                        parts.append(escape(vals['note']))
                    target.sudo().message_post(
                        body=Markup('<strong>%s</strong><br/>') % _('Call note')
                        + Markup('<br/>').join(parts),
                        message_type='comment', subtype_xmlid='mail.mt_note',
                        author_id=call.user_id.partner_id.id or self.env.user.partner_id.id)
        return result

    @api.model
    def get_log_targets(self, call_id):
        """Records the user can log this call on (the "Log on" menu)."""
        call = self.browse(call_id).exists()
        if not call:
            return []
        call._check_own()
        targets = []
        for source, records in self._dotbd_voip_find_related(call.phone_number, call.partner_id, limit=5):
            for record in records:
                if hasattr(record, 'message_post') and record.has_access('write'):
                    targets.append({'model': source['model'], 'id': record.id, 'icon': source['icon'],
                                    'name': f"{source['label']}: {record.display_name}"})
        return targets

    def action_log_on(self, res_model, res_id):
        self.ensure_one()
        self._check_own()
        if res_model not in self.env:
            return False
        record = self.env[res_model].browse(res_id).exists()
        record.check_access('write')
        self.sudo().write({'res_model': res_model, 'res_id': res_id})
        self._dotbd_voip_post_summary(target=record)
        return True

    @api.model
    def get_tags(self):
        return [{'id': tag.id, 'name': tag.name, 'color': tag.color} for tag in self.env['dotbd.voip.call.tag'].search([])]

    def _format(self):
        result = super()._format()
        result['tag_ids'] = self.tag_ids.ids
        result['has_recording'] = bool(self.recording_attachment_id)
        return result

    @api.model
    def _cron_cleanup_recordings(self):
        """Remove only recordings whose company enabled a retention period."""
        now = fields.Datetime.now()
        for company in self.env['res.company'].sudo().search([
                ('dotbd_voip_auto_delete_recordings', '=', True),
                ('dotbd_voip_recording_retention_days', '>', 0)]):
            cutoff = now - timedelta(days=company.dotbd_voip_recording_retention_days)
            old_calls = self.sudo().search([
                ('company_id', '=', company.id),
                ('recording_attachment_id', '!=', False),
                '|', ('end_date', '<', cutoff), '&', ('end_date', '=', False), ('create_date', '<', cutoff),
            ])
            old_calls.mapped('recording_attachment_id').unlink()
