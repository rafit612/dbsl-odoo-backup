# -*- coding: utf-8 -*-
"""Provider-reported AI model token usage, without storing prompts or replies."""

from odoo import api, fields, models


class DotbdVoipAIUsage(models.Model):
    _name = 'dotbd.voip.ai.usage'
    _description = 'VoIP AI Token Usage'
    _order = 'create_date desc, id desc'

    company_id = fields.Many2one('res.company', required=True, index=True, ondelete='cascade')
    call_id = fields.Many2one('dotbd.voip.call', index=True, ondelete='set null')
    provider = fields.Selection([('gemini', 'Gemini'), ('groq', 'Groq'), ('elevenlabs', 'ElevenLabs'),
                                 ('vapi', 'Vapi')], required=True, index=True)
    model = fields.Char(required=True, index=True)
    purpose = fields.Selection([
        ('text', 'AI Text Response'), ('transcription', 'Transcription'),
        ('speech', 'Voice Generation'), ('live', 'Live Phone Call'),
    ], required=True, default='text', index=True)
    prompt_tokens = fields.Integer(readonly=True)
    response_tokens = fields.Integer(readonly=True)
    total_tokens = fields.Integer(readonly=True, index=True)
    characters = fields.Integer(readonly=True, help='Characters sent for voice generation (ElevenLabs and Groq bill by characters).')
    usage_source = fields.Selection([('provider', 'Provider reported'), ('estimated', 'Estimated')],
                                    required=True, default='provider')
    @api.model
    def _record_units(self, company, provider, model, purpose, characters=0, prompt=0, response=0,
                      total=0, call=False, source='provider'):
        """One usage row for any provider/job, so the dashboard counts every AI call."""
        def as_int(value):
            try:
                return max(0, int(float(value or 0)))
            except (TypeError, ValueError):
                return 0
        values = [as_int(v) for v in (characters, prompt, response, total)]
        characters, prompt, response, total = values
        total = total or prompt + response
        record = self.sudo().create({
            'company_id': company.id,
            'call_id': call.id if call and call._name == 'dotbd.voip.call' else False,
            'provider': provider, 'model': (model or 'unknown')[:256], 'purpose': purpose,
            'prompt_tokens': prompt, 'response_tokens': response, 'total_tokens': total,
            'characters': characters, 'usage_source': source,
        })
        if total:
            company.invalidate_recordset([
                'dotbd_voip_ai_tokens_used', 'dotbd_voip_ai_tokens_remaining', 'dotbd_voip_ai_token_reset_at'])
            self._check_monthly_budget(company)
        return record

    @api.model
    def _record_provider_usage(self, company, provider, model, payload, call=False, purpose='text'):
        """Save exact usage metadata returned by Gemini or Groq; never infer billing units."""
        if provider == 'groq':
            usage = payload.get('usage') or payload.get('x_groq', {}).get('usage') or {}
            prompt = usage.get('prompt_tokens', 0)
            response = usage.get('completion_tokens', 0)
            total = usage.get('total_tokens', prompt + response)
        else:
            usage = payload.get('usageMetadata') or {}
            prompt = usage.get('promptTokenCount', 0)
            response = usage.get('candidatesTokenCount', 0)
            total = usage.get('totalTokenCount', prompt + response)
        try:
            prompt, response, total = max(0, int(prompt or 0)), max(0, int(response or 0)), max(0, int(total or 0))
        except (TypeError, ValueError):
            return False
        if not total:
            return False
        record = self.sudo().create({
            'company_id': company.id,
            'call_id': call.id if call and call._name == 'dotbd.voip.call' else False,
            'provider': provider, 'model': model[:256], 'purpose': purpose,
            'prompt_tokens': prompt, 'response_tokens': response, 'total_tokens': total,
            'usage_source': 'provider',
        })
        company.invalidate_recordset([
            'dotbd_voip_ai_tokens_used', 'dotbd_voip_ai_tokens_remaining', 'dotbd_voip_ai_token_reset_at'])
        if (company.dotbd_voip_ai_monthly_token_budget
                and self._monthly_total(company) >= company.dotbd_voip_ai_monthly_token_budget):
            company._dotbd_voip_pause_ai_for_quota(reason='local_budget')
        return record

    @api.model
    def _check_monthly_budget(self, company):
        budget = company.dotbd_voip_ai_monthly_token_budget
        if budget and self._monthly_total(company) >= budget:
            company._dotbd_voip_pause_ai_for_quota(reason='local_budget')
            return False
        return True

    @api.model
    def _monthly_total(self, company):
        month_start = fields.Datetime.to_datetime(fields.Date.today().replace(day=1))
        result = self.sudo()._read_group(
            [('company_id', '=', company.id), ('create_date', '>=', month_start)],
            aggregates=['total_tokens:sum'])
        return result[0][0] or 0 if result else 0
