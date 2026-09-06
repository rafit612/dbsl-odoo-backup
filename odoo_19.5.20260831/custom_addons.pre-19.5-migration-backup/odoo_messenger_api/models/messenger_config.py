# -*- coding: utf-8 -*-
# Copyright 2026 Dot BD Solutions Limited
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl-3.0).
import math
from odoo import api, fields, models


class MessengerConfig(models.Model):
    """Global configuration for the Odoo Messenger mobile app (singleton)."""

    _name = 'messenger.config'
    _description = 'Odoo Messenger App Configuration'

    # ── Mobile Attendance ─────────────────────────────────────────────────────
    timezone = fields.Selection(
        selection='_tz_get',
        string='Timezone',
        default=lambda self: self.env.user.tz or 'UTC',
        help='The timezone to be used for timestamps in the Messenger App.',
    )
    mobile_checkin_enabled = fields.Boolean(
        string='Enable Mobile App Check-in / Check-out',
        default=True,
        help='Allow employees to check in and out via the Odoo Messenger mobile app. '
             'GPS coordinates are captured on each attendance record.',
    )

    @api.model
    def _tz_get(self):
        # We use pytz directly to get standard timezones.
        import pytz
        return [(tz, tz) for tz in pytz.all_timezones]


    # ── Geo-fence (blocks check-in/out outside area) ────────────────────────
    geofence_enabled = fields.Boolean(
        string='Enable Geo-fence',
        default=False,
        help='Restrict mobile check-in / check-out to a specific geographic area. '
             'Employees outside the defined radius will be denied.',
    )
    geofence_latitude = fields.Float(
        string='Geo-fence Center Latitude',
        digits=(10, 7),
        help='GPS latitude of the allowed check-in area centre.',
    )
    geofence_longitude = fields.Float(
        string='Geo-fence Center Longitude',
        digits=(10, 7),
        help='GPS longitude of the allowed check-in area centre.',
    )
    geofence_radius = fields.Integer(
        string='Geo-fence Radius (meters)',
        default=200,
        help='Radius in metres around the centre point within which check-in is allowed.',
    )

    # ── Office Location (map display / informational only) ────────────────
    office_fence_enabled = fields.Boolean(
        string='Enable Office Location on Map',
        default=False,
        help='Show office location on the attendance map. '
             'Marks attendance records as inside/outside office area. '
             'This does NOT block check-in/out (use Geo-fence for that).',
    )
    office_latitude = fields.Float(
        string='Office Latitude',
        digits=(10, 7),
        help='GPS latitude of office building.',
    )
    office_longitude = fields.Float(
        string='Office Longitude',
        digits=(10, 7),
        help='GPS longitude of office building.',
    )
    office_radius = fields.Integer(
        string='Office Radius (meters)',
        default=100,
        help='Radius in metres around the office. '
             'Used on the Map to show which employees are inside/outside the office area.',
    )

    # ── Fleet ─────────────────────────────────────────────────────────────────
    fleet_speed_limit_kmh = fields.Float(
        string='Fleet Speed Alert Threshold (km/h)',
        default=100.0,
        help='If a driver exceeds this speed during a GPS segment, the trip is '
             'flagged with a speed alert and managers are notified.',
    )

    # ── Mobile App Security ──────────────────────────────────────────────────
    play_integrity_enabled = fields.Boolean(
        string='Enforce Google Play Integrity',
        default=False,
        help='When enabled, the mobile app must present a valid Play Integrity '
             'token at login. Requires a Google Cloud project with the Play '
             'Integrity API enabled.',
    )
    block_rooted_devices = fields.Boolean(
        string='Block Rooted / Jailbroken Devices',
        default=False,
        help='Refuse to start GPS tracking on rooted or jailbroken devices.',
    )

    # ── AI assistance (voice transcription, translation, etc.) ───────────────
    ai_enabled = fields.Boolean(
        string='Enable AI Features',
        default=False,
        help='Master switch for AI features (voice-note transcription, '
             'translation, smart replies). Disable to immediately stop all '
             'cloud AI calls.',
    )
    # Selection lists shared by primary + fallback dropdowns.
    # Grouped by provider; pick a model that matches the chosen provider.
    AI_TEXT_MODELS = [
        # ── Google Gemini ─────────────────────────────────────────────
        # Gemini 3 family is shipped as "-preview" model IDs in v1beta
        # until GA — verified from real 200-OK responses in usage log.
        ('gemini-3.1-pro-preview', 'Gemini 3.1 Pro (preview)'),
        ('gemini-3.1-flash-lite-preview', 'Gemini 3.1 Flash-Lite (preview, recommended)'),
        ('gemini-3-flash-preview', 'Gemini 3 Flash (preview)'),
        ('deep-research-max-preview-04-2026', 'Deep Research Max (preview)'),
        ('gemini-2.5-flash', 'Gemini 2.5 Flash (20 RPD)'),
        ('gemini-2.5-pro', 'Gemini 2.5 Pro'),
        ('gemini-2.5-flash-lite', 'Gemini 2.5 Flash-Lite (20 RPD)'),
        ('gemini-2.0-flash', 'Gemini 2.0 Flash'),
        ('gemini-2.0-flash-lite', 'Gemini 2.0 Flash-Lite'),
        ('gemini-1.5-flash', 'Gemini 1.5 Flash'),
        ('gemini-1.5-pro', 'Gemini 1.5 Pro'),
        # ── Z.AI / GLM ────────────────────────────────────────────────
        # Source: https://docs.z.ai/llms.txt (current chat-completion list)
        ('glm-5.1', 'GLM-5.1 (Z.AI, flagship)'),
        ('glm-5-turbo', 'GLM-5 Turbo (Z.AI, fast)'),
        ('glm-5', 'GLM-5 (Z.AI)'),
        ('glm-4.7', 'GLM-4.7 (Z.AI)'),
        ('glm-4.6', 'GLM-4.6 (Z.AI)'),
        ('glm-4.5', 'GLM-4.5 (Z.AI)'),
        ('glm-4.5-air', 'GLM-4.5 Air (Z.AI)'),
        ('glm-4-32b-0414-128k', 'GLM-4 32B (Z.AI, 128K context)'),
        ('glm-4-plus', 'GLM-4 Plus (Z.AI)'),
        ('glm-4-air', 'GLM-4 Air (Z.AI)'),
        ('glm-4-flash', 'GLM-4 Flash (Z.AI, free tier)'),
        # ── OpenAI ────────────────────────────────────────────────────
        ('gpt-4o', 'GPT-4o (OpenAI)'),
        ('gpt-4o-mini', 'GPT-4o Mini (OpenAI)'),
        ('gpt-4-turbo', 'GPT-4 Turbo (OpenAI)'),
        ('gpt-3.5-turbo', 'GPT-3.5 Turbo (OpenAI)'),
    ]
    AI_VOICE_MODELS = [
        # ── Google Gemini (native audio understanding) ────────────────
        ('gemini-3.1-flash-live-preview', 'Gemini 3.1 Flash Live (preview)'),
        ('gemini-3.1-flash-tts-preview', 'Gemini 3.1 Flash TTS (preview)'),
        ('gemini-2.5-flash-native-audio-preview-12-2025', 'Gemini 2.5 Flash Native Audio (12-2025)'),
        ('gemini-2.5-flash-preview-tts', 'Gemini 2.5 Flash TTS (preview)'),
        ('gemini-2.5-pro-preview-tts', 'Gemini 2.5 Pro TTS (preview)'),
        ('gemini-2.5-flash', 'Gemini 2.5 Flash (recommended)'),
        ('gemini-2.5-pro', 'Gemini 2.5 Pro'),
        ('gemini-1.5-flash', 'Gemini 1.5 Flash'),
        ('gemini-1.5-pro', 'Gemini 1.5 Pro'),
        # ── OpenAI Whisper ────────────────────────────────────────────
        ('whisper-1', 'Whisper-1 (OpenAI)'),
        # ── Z.AI ──────────────────────────────────────────────────────
        ('glm-4-voice', 'GLM-4 Voice (Z.AI, limited)'),
    ]

    # ── Primary provider ──────────────────────────────────────────────
    ai_provider = fields.Selection([
        ('gemini', 'Google Gemini'),
        ('openai', 'OpenAI'),
        ('glm', 'Z.AI / GLM'),
    ], string='Primary AI Provider', default='gemini',
       help='Primary cloud provider used for AI calls. If a call fails or '
            'the quota is exhausted, the fallback provider (if configured) '
            'is tried automatically.')
    ai_api_key = fields.Char(
        string='Primary API Key', groups='base.group_system',
        help='API key for the primary provider. Visible to admins only.',
    )
    ai_voice_model = fields.Selection(
        AI_VOICE_MODELS,
        string='Primary Voice Model (tier 1)',
        default='gemini-2.5-flash',
        help='First voice/audio model tried for transcription on the '
             'primary provider. Auto-detects Bengali / English / Hindi / '
             'Arabic / mixed code-switching.',
    )
    ai_voice_model_2 = fields.Selection(
        AI_VOICE_MODELS,
        string='Primary Voice Model (tier 2)',
        help='Tried if tier-1 fails. Set to empty to skip.',
    )
    ai_voice_model_3 = fields.Selection(
        AI_VOICE_MODELS,
        string='Primary Voice Model (tier 3)',
        help='Last attempt on the primary provider before falling over '
             'to the fallback provider.',
    )
    ai_voice_model_4 = fields.Selection(
        AI_VOICE_MODELS,
        string='Primary Voice Model (tier 4)',
        help='Tried if tier-3 fails. Set to empty to skip.',
    )
    ai_voice_model_5 = fields.Selection(
        AI_VOICE_MODELS,
        string='Primary Voice Model (tier 5)',
        help='Tried if tier-4 fails. Set to empty to skip.',
    )
    ai_voice_model_6 = fields.Selection(
        AI_VOICE_MODELS,
        string='Primary Voice Model (tier 6)',
        help='Tried if tier-5 fails. Set to empty to skip.',
    )
    ai_text_model = fields.Selection(
        AI_TEXT_MODELS,
        string='Primary Text Model (tier 1)',
        default='gemini-3.1-flash-lite-preview',
        help='First model the AI tries on the primary provider. Pick a '
             'model that matches the primary provider.',
    )
    ai_text_model_2 = fields.Selection(
        AI_TEXT_MODELS,
        string='Primary Text Model (tier 2)',
        default='gemini-3-flash-preview',
        help='Tried if tier-1 hits its quota / rate limit / errors. Set '
             'to empty to skip this tier. Must match the primary provider.',
    )
    ai_text_model_3 = fields.Selection(
        AI_TEXT_MODELS,
        string='Primary Text Model (tier 3)',
        default='gemini-2.5-flash',
        help='Last resort on the primary provider before falling over to '
             'the fallback provider. Set to empty to skip.',
    )
    ai_text_model_4 = fields.Selection(
        AI_TEXT_MODELS,
        string='Primary Text Model (tier 4)',
        help='Tried if tier-3 fails. Set to empty to skip.',
    )
    ai_text_model_5 = fields.Selection(
        AI_TEXT_MODELS,
        string='Primary Text Model (tier 5)',
        help='Tried if tier-4 fails. Set to empty to skip.',
    )
    ai_text_model_6 = fields.Selection(
        AI_TEXT_MODELS,
        string='Primary Text Model (tier 6)',
        help='Tried if tier-5 fails. Set to empty to skip.',
    )

    # ── Fallback provider (optional, used on quota / network failure) ──
    ai_fallback_enabled = fields.Boolean(
        string='Enable Fallback Provider',
        default=False,
        help='When ON, if the primary provider call fails (rate limit, '
             'quota exhausted, network error, empty response), the same '
             'request is retried automatically against the fallback '
             'provider. This keeps AI working when one vendor is rate-'
             'limited (e.g. Gemini free tier hits 5 RPM / 20 RPD).',
    )
    ai_fallback_provider = fields.Selection([
        ('gemini', 'Google Gemini'),
        ('openai', 'OpenAI'),
        ('glm', 'Z.AI / GLM'),
    ], string='Fallback AI Provider', default='glm',
       help='Provider to use when the primary fails. Pick a different '
            'vendor than the primary so the failure modes are independent.')
    ai_fallback_api_key = fields.Char(
        string='Fallback API Key', groups='base.group_system',
        help='API key for the fallback provider.',
    )
    ai_fallback_voice_model = fields.Selection(
        AI_VOICE_MODELS,
        string='Fallback Voice Model (tier 1)',
        default='whisper-1',
        help='First voice model tried on the fallback provider after the '
             'primary chain is exhausted.',
    )
    ai_fallback_voice_model_2 = fields.Selection(
        AI_VOICE_MODELS,
        string='Fallback Voice Model (tier 2)',
        help='Tried if fallback tier-1 fails. Empty = skip.',
    )
    ai_fallback_voice_model_3 = fields.Selection(
        AI_VOICE_MODELS,
        string='Fallback Voice Model (tier 3)',
        help='Last attempt before giving up on transcription.',
    )
    ai_fallback_voice_model_4 = fields.Selection(
        AI_VOICE_MODELS,
        string='Fallback Voice Model (tier 4)',
        help='Tried if fallback tier-3 fails. Empty = skip.',
    )
    ai_fallback_voice_model_5 = fields.Selection(
        AI_VOICE_MODELS,
        string='Fallback Voice Model (tier 5)',
        help='Tried if fallback tier-4 fails. Empty = skip.',
    )
    ai_fallback_voice_model_6 = fields.Selection(
        AI_VOICE_MODELS,
        string='Fallback Voice Model (tier 6)',
        help='Tried if fallback tier-5 fails. Empty = skip.',
    )
    ai_fallback_text_model = fields.Selection(
        AI_TEXT_MODELS,
        string='Fallback Text Model (tier 1)',
        default='glm-5-turbo',
        help='First model tried on the fallback provider after the entire '
             'primary chain fails.',
    )
    ai_fallback_text_model_2 = fields.Selection(
        AI_TEXT_MODELS,
        string='Fallback Text Model (tier 2)',
        help='Tried if fallback tier-1 fails. Empty = skip.',
    )
    ai_fallback_text_model_3 = fields.Selection(
        AI_TEXT_MODELS,
        string='Fallback Text Model (tier 3)',
        help='Last attempt before giving up. Empty = skip.',
    )
    ai_fallback_text_model_4 = fields.Selection(
        AI_TEXT_MODELS,
        string='Fallback Text Model (tier 4)',
        help='Tried if fallback tier-3 fails. Empty = skip.',
    )
    ai_fallback_text_model_5 = fields.Selection(
        AI_TEXT_MODELS,
        string='Fallback Text Model (tier 5)',
        help='Tried if fallback tier-4 fails. Empty = skip.',
    )
    ai_fallback_text_model_6 = fields.Selection(
        AI_TEXT_MODELS,
        string='Fallback Text Model (tier 6)',
        help='Tried if fallback tier-5 fails. Empty = skip.',
    )

    # ── OCR routing ────────────────────────────────────────────────────
    ai_ocr_provider = fields.Selection([
        ('gemini', 'Gemini Vision (uses primary AI key)'),
        ('odoo_extract', 'Odoo Extract API (IAP credits)'),
    ], string='Receipt / Bill OCR Provider',
       default='gemini',
       help='Where to send receipt and bill scans. Gemini Vision uses '
            'the primary AI key (no extra cost beyond Gemini quota). '
            'Odoo Extract API is more accurate for invoices and creates '
            'expense / bill records directly, but consumes 1 IAP credit '
            'per document.')

    ai_auto_transcribe_voice_notes = fields.Boolean(
        string='Auto-transcribe Voice Notes',
        default=True,
        help='When ON, voice notes posted in chat are automatically '
             'transcribed and the transcript is shown beneath the player.',
    )
    ai_translate_default_lang = fields.Char(
        string='Default Translate Target',
        default='en',
        help='Default target language code for the Translate action '
             '(en, bn, hi, ar, …).',
    )
    ai_daily_limit_per_user = fields.Integer(
        string='Daily AI Calls Per User',
        default=200,
        help='Per-user daily quota across all AI features (0 = unlimited). '
             'Prevents accidental cost runaway.',
    )
    ai_rate_limit_per_minute = fields.Integer(
        string='AI Calls Per Minute (Per User)',
        default=30,
        help='Hard cap on AI calls in any 60-second window per user '
             '(0 = unlimited). Protects against runaway loops or abuse. '
             'This is checked separately from the daily quota and does '
             'not count against it. Users in "Unlimited AI Users" '
             'bypass this cap.',
    )
    ai_unlimited_user_ids = fields.Many2many(
        'res.users',
        relation='messenger_config_ai_unlimited_user_rel',
        column1='config_id', column2='user_id',
        string='Unlimited AI Users',
        help='Users in this list bypass BOTH the daily quota and the '
             'per-minute rate limit. Use sparingly — typically only '
             'system administrators or trusted automation accounts.',
    )
    ai_download_base_url = fields.Char(
        string='AI Download Base URL (override)',
        help='Optional. The host the AI prepends to every PDF / report '
             'download URL (e.g. https://admin.dotbdsolutions.com). '
             'Leave EMPTY to use the system parameter "web.base.url". '
             'Set this when web.base.url points to a local / internal '
             'host that mobile devices can\'t reach.',
    )

    # ── Spotify Music Integration ────────────────────────────────────────────
    spotify_client_id = fields.Char(
        string='Spotify Client ID',
        groups='base.group_system',
        help='Client ID from the Spotify Developer Dashboard '
             '(https://developer.spotify.com/dashboard). Enables music '
             'search & playback in the AI assistant.',
    )
    spotify_client_secret = fields.Char(
        string='Spotify Client Secret',
        groups='base.group_system',
        help='Client Secret from the Spotify Developer Dashboard.',
    )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def action_swap_ai_providers(self):
        """Swap primary and fallback AI configuration in one click.
        Useful when the active vendor's quota burns out and the admin
        wants to flip without re-entering keys.
        Swaps: provider, api_key, voice_model, all 3 text-model tiers.
        """
        for rec in self:
            (rec.ai_provider, rec.ai_fallback_provider) = (
                rec.ai_fallback_provider, rec.ai_provider)
            (rec.ai_api_key, rec.ai_fallback_api_key) = (
                rec.ai_fallback_api_key, rec.ai_api_key)
            (rec.ai_voice_model, rec.ai_fallback_voice_model) = (
                rec.ai_fallback_voice_model, rec.ai_voice_model)
            (rec.ai_voice_model_2, rec.ai_fallback_voice_model_2) = (
                rec.ai_fallback_voice_model_2, rec.ai_voice_model_2)
            (rec.ai_voice_model_3, rec.ai_fallback_voice_model_3) = (
                rec.ai_fallback_voice_model_3, rec.ai_voice_model_3)
            (rec.ai_voice_model_4, rec.ai_fallback_voice_model_4) = (
                rec.ai_fallback_voice_model_4, rec.ai_voice_model_4)
            (rec.ai_voice_model_5, rec.ai_fallback_voice_model_5) = (
                rec.ai_fallback_voice_model_5, rec.ai_voice_model_5)
            (rec.ai_voice_model_6, rec.ai_fallback_voice_model_6) = (
                rec.ai_fallback_voice_model_6, rec.ai_voice_model_6)
            (rec.ai_text_model, rec.ai_fallback_text_model) = (
                rec.ai_fallback_text_model, rec.ai_text_model)
            (rec.ai_text_model_2, rec.ai_fallback_text_model_2) = (
                rec.ai_fallback_text_model_2, rec.ai_text_model_2)
            (rec.ai_text_model_3, rec.ai_fallback_text_model_3) = (
                rec.ai_fallback_text_model_3, rec.ai_text_model_3)
            (rec.ai_text_model_4, rec.ai_fallback_text_model_4) = (
                rec.ai_fallback_text_model_4, rec.ai_text_model_4)
            (rec.ai_text_model_5, rec.ai_fallback_text_model_5) = (
                rec.ai_fallback_text_model_5, rec.ai_text_model_5)
            (rec.ai_text_model_6, rec.ai_fallback_text_model_6) = (
                rec.ai_fallback_text_model_6, rec.ai_text_model_6)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': 'AI Providers Swapped',
                'message': 'Primary and fallback have been swapped. Save to apply.',
                'type': 'success',
                'sticky': False,
            },
        }

    @api.model
    def get_singleton(self):
        """Return the single config record, creating it when absent."""
        config = self.sudo().search([], limit=1)
        if not config:
            config = self.sudo().create({'mobile_checkin_enabled': True})
        return config

    @api.model
    def get_mobile_checkin_enabled(self):
        """Return whether mobile app check-in / check-out is enabled globally."""
        return self.get_singleton().mobile_checkin_enabled

    @staticmethod
    def haversine_distance(lat1, lon1, lat2, lon2):
        """Return great-circle distance between two GPS coordinates in metres."""
        R = 6_371_000  # Earth mean radius in metres
        phi1, phi2 = math.radians(lat1), math.radians(lat2)
        dphi = math.radians(lat2 - lat1)
        dlambda = math.radians(lon2 - lon1)
        a = (math.sin(dphi / 2) ** 2
             + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2)
        return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


class ResPartner(models.Model):
    """OdooHub access control fields on contacts/portal users."""

    _inherit = 'res.partner'

    messenger_blocked = fields.Boolean(
        string='Block from OdooHub',
        default=False,
        help='When enabled, this portal/external user cannot be messaged via '
             'the OdooHub mobile app and will not appear in the contact picker.',
    )
    messenger_linked_user_id = fields.Many2one(
        'res.users',
        string='Linked Internal User',
        domain=[('share', '=', False)],
        ondelete='set null',
        help='Reserved for future use: link this portal contact to an internal '
             'Odoo user for relationship tracking.',
    )


class HrEmployee(models.Model):
    """Add per-employee mobile check-in control."""

    _inherit = 'hr.employee'

    mobile_checkin_blocked = fields.Boolean(
        string='Block Mobile App Check-in / Check-out',
        default=False,
        help='When enabled, this employee cannot check in or out via the '
             'OdooHub mobile app regardless of the global setting.',
    )


class HrAttendance(models.Model):
    """Add computed Google Maps deep-links to hr.attendance records."""

    _inherit = 'hr.attendance'

    in_maps_url = fields.Char(
        string='Check-in Map Link',
        compute='_compute_maps_urls',
    )
    out_maps_url = fields.Char(
        string='Check-out Map Link',
        compute='_compute_maps_urls',
    )

    @api.depends('in_latitude', 'in_longitude', 'out_latitude', 'out_longitude')
    def _compute_maps_urls(self):
        for rec in self:
            if rec.in_latitude and rec.in_longitude:
                rec.in_maps_url = (
                    f'https://www.google.com/maps?q='
                    f'{rec.in_latitude},{rec.in_longitude}'
                )
            else:
                rec.in_maps_url = False

            if rec.out_latitude and rec.out_longitude:
                rec.out_maps_url = (
                    f'https://www.google.com/maps?q='
                    f'{rec.out_latitude},{rec.out_longitude}'
                )
            else:
                rec.out_maps_url = False
