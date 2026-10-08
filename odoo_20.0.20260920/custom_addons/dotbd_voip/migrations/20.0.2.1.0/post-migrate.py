# -*- coding: utf-8 -*-
"""Move the company-level AI keys (Gemini/Groq, ElevenLabs, Vapi) into AI Provider lines."""
from odoo import SUPERUSER_ID, api


def _columns(cr, table):
    cr.execute("SELECT column_name FROM information_schema.columns WHERE table_name = %s", (table,))
    return {row[0] for row in cr.fetchall()}


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {'dotbd_voip_no_detect': True})
    Line = env['dotbd.voip.speech.profile'].with_context(active_test=False)
    company_cols = _columns(cr, 'res_company')
    line_cols = _columns(cr, 'dotbd_voip_speech_profile')

    # Old lines kept one speech model + one fallback.
    if {'model_id', 'fallback_model_id'} <= line_cols:
        cr.execute("""
            UPDATE dotbd_voip_speech_profile
               SET speech_models = concat_ws(',', NULLIF(model_id, ''), NULLIF(fallback_model_id, ''))
             WHERE speech_models IS NULL AND model_id IS NOT NULL
        """)

    wanted = [c for c in ('dotbd_voip_ai_provider', 'dotbd_voip_ai_api_key', 'dotbd_voip_ai_text_model',
                          'dotbd_voip_ai_fallback_text_model', 'dotbd_voip_ai_live_model',
                          'dotbd_voip_elevenlabs_api_key', 'dotbd_voip_elevenlabs_voice_id',
                          'dotbd_voip_vapi_api_key', 'dotbd_voip_vapi_assistant_id',
                          'dotbd_voip_vapi_phone_number_id') if c in company_cols]
    if wanted:
        cr.execute(f"SELECT id, {', '.join(wanted)} FROM res_company")
        for row in cr.dictfetchall():
            existing = set(Line.search([('company_id', '=', row['id'])]).mapped('api_key'))
            seq = 10 * (len(existing) + 1)
            new = []
            key = row.get('dotbd_voip_ai_api_key')
            if key and key not in existing:
                provider = row.get('dotbd_voip_ai_provider') if row.get('dotbd_voip_ai_provider') in ('gemini', 'groq') else 'gemini'
                text = ','.join(filter(None, [row.get('dotbd_voip_ai_text_model'),
                                              row.get('dotbd_voip_ai_fallback_text_model')]))
                new.append({'provider': provider, 'api_key': key, 'text_models': text or False,
                            'live_models': row.get('dotbd_voip_ai_live_model') or False})
            key = row.get('dotbd_voip_elevenlabs_api_key')
            if key and key not in existing:
                new.append({'provider': 'elevenlabs', 'api_key': key,
                            'voice_id': row.get('dotbd_voip_elevenlabs_voice_id') or 'JBFqnCBsd6RMkjVDRZzb'})
            key = row.get('dotbd_voip_vapi_api_key')
            if key and key not in existing:
                new.append({'provider': 'vapi', 'api_key': key,
                            'vapi_assistant_id': row.get('dotbd_voip_vapi_assistant_id') or False,
                            'vapi_phone_number_id': row.get('dotbd_voip_vapi_phone_number_id') or False})
            for values in new:
                Line.create({**values, 'company_id': row['id'], 'sequence': seq})
                seq += 10

    # Old lines were named "Primary Gemini speech credential" and the like.
    labels = dict(Line._fields['provider'].selection)
    for line in Line.search([]):
        if line.name and 'credential' in line.name.lower():
            line.name = labels.get(line.provider)
        line._fill_default_models()
    # Pick the best models the keys offer now (network errors are kept on the line).
    Line.with_context(dotbd_voip_no_detect=False).search([('active', '=', True)])._detect_quietly()
