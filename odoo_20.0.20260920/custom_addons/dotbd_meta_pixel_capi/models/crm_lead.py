# -*- coding: utf-8 -*-
"""
Facebook Lead Ads → Odoo CRM integration.

Flow
────
1. User fills a Facebook Lead Ad form.
2. Facebook fires a `leadgen` webhook event to /facebook/leads/webhook.
3. The controller calls _process_facebook_webhook() (this file).
4. We call the Graph API to fetch the actual lead form data.
5. We create a crm.lead with all mapped fields.
6. We fire a CAPI `Lead` event so Facebook can attribute/optimise the ad.

Deduplication
─────────────
facebook_lead_id is unique-constrained so replaying the same webhook never
creates a duplicate lead.

Graph API reference
───────────────────
GET /v25.0/{leadgen_id}?fields=id,ad_id,ad_name,form_id,campaign_id,
    campaign_name,page_id,created_time,field_data
    &access_token={page_access_token}

Standard Facebook Lead Ad form field names (mapped below):
  email, full_name, first_name, last_name, phone_number, company_name,
  job_title, city, state, zip_code, country, street_address, date_of_birth,
  gender, marital_status, relationship_status, military_status,
  work_email, work_phone_number
"""
import json
import logging

from odoo import api, fields, models
from ..utils import (
    hash_email, hash_phone, hash_fn, hash_ln,
    build_capi_event, send_fb_capi,
    FB_GRAPH_API_VERSION,
)

_logger = logging.getLogger(__name__)

# Fields we request from the Graph API
_GRAPH_LEAD_FIELDS = (
    'id,ad_id,ad_name,form_id,campaign_id,campaign_name,'
    'page_id,created_time,field_data'
)

# Facebook standard form field → Odoo crm.lead field mapping
_FIELD_MAP = {
    'email':            'email_from',
    'phone_number':     'phone',
    'phone':            'phone',
    'work_phone_number': 'phone',
    'full_name':        '__full_name__',   # handled specially
    'first_name':       '__first_name__',
    'last_name':        '__last_name__',
    'company_name':     'partner_name',
    'company':          'partner_name',
}


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    # ── Facebook tracking fields ───────────────────────────────────────────────
    facebook_lead_id = fields.Char(
        'Facebook Lead ID',
        index=True,
        readonly=True,
        help='leadgen_id received via the Facebook Lead Ads webhook.',
    )
    facebook_form_id = fields.Char('Facebook Form ID', readonly=True)
    facebook_ad_id = fields.Char('Facebook Ad ID', readonly=True)
    facebook_ad_name = fields.Char('Facebook Ad Name', readonly=True)
    facebook_page_id = fields.Char('Facebook Page ID', readonly=True)

    _unique_facebook_lead_id = models.Constraint(
        'UNIQUE(facebook_lead_id)',
        "A CRM lead already exists for this Facebook Lead ID.",
    )

    # ── Webhook entry point ────────────────────────────────────────────────────

    @api.model
    def _process_facebook_webhook(self, payload: dict):
        """
        Parse a Facebook leadgen webhook payload and create leads.

        Expected payload shape:
          {
            "object": "page",
            "entry": [{
              "id": "<page_id>",
              "changes": [{
                "field": "leadgen",
                "value": {
                  "leadgen_id": "...",
                  "page_id": "...",
                  "ad_id": "...",
                  "form_id": "..."
                }
              }]
            }]
          }
        """
        if payload.get('object') != 'page':
            _logger.debug('Facebook webhook: non-page object "%s", skipping',
                          payload.get('object'))
            return

        ICP = self.env['ir.config_parameter'].sudo()
        access_token = ICP.get_str('dotbd_meta_pixel_capi.fb_page_access_token', False)
        if not access_token:
            _logger.warning('Facebook Lead Ads: fb_page_access_token not configured')
            return

        for entry in payload.get('entry', []):
            for change in entry.get('changes', []):
                if change.get('field') != 'leadgen':
                    continue
                value = change.get('value', {})
                leadgen_id = value.get('leadgen_id')
                if not leadgen_id:
                    continue

                # Idempotency check
                if self.search_count([('facebook_lead_id', '=', str(leadgen_id))]):
                    _logger.info('Facebook lead %s already exists — skipping', leadgen_id)
                    continue

                self._create_lead_from_facebook(str(leadgen_id), access_token, ICP)

    # ── Lead creation ──────────────────────────────────────────────────────────

    @api.model
    def _create_lead_from_facebook(self, leadgen_id: str, access_token: str, ICP):
        """Fetch lead data from Graph API, create crm.lead, fire CAPI Lead event."""
        lead_data = self._fetch_facebook_lead(leadgen_id, access_token)
        if not lead_data or lead_data.get('error'):
            _logger.error('Facebook Lead Ads: could not fetch lead %s — %s',
                          leadgen_id, lead_data)
            return None

        vals = self._map_facebook_lead_to_crm(lead_data, ICP)
        try:
            lead = self.create(vals)
            _logger.info('Facebook Lead Ads: created lead %s (FB id=%s)', lead.id, leadgen_id)
        except Exception as exc:
            _logger.error('Facebook Lead Ads: failed to create lead for %s: %s',
                          leadgen_id, exc)
            return None

        # Fire CAPI Lead event for ad conversion optimisation
        if ICP.get_str('dotbd_meta_pixel_capi.meta_tracking', False) == 'True':
            try:
                self._send_capi_lead_event(lead, ICP)
            except Exception as exc:
                _logger.error('Meta Pixel: CAPI Lead event failed for lead %s: %s',
                              lead.id, exc)
        return lead

    # ── Graph API call ─────────────────────────────────────────────────────────

    @staticmethod
    def _fetch_facebook_lead(leadgen_id: str, access_token: str):
        """
        GET /v25.0/{leadgen_id}?fields=...&access_token=...

        Returns the parsed JSON dict or None on failure.
        """
        try:
            import requests as req_lib
            resp = req_lib.get(
                'https://graph.facebook.com/{}/{}'.format(
                    FB_GRAPH_API_VERSION, leadgen_id),
                params={
                    'access_token': access_token,
                    'fields': _GRAPH_LEAD_FIELDS,
                },
                timeout=10,
            )
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            _logger.error('Failed to fetch Facebook lead %s from Graph API: %s',
                          leadgen_id, exc)
            return None

    # ── Field mapping ──────────────────────────────────────────────────────────

    @api.model
    def _map_facebook_lead_to_crm(self, lead_data: dict, ICP) -> dict:
        """
        Transform a Graph API lead response into crm.lead create vals.

        Facebook field_data format:
          [{"name": "email", "values": ["user@example.com"]}, ...]
        """
        # Build flat dict: field_name → first_value
        fb_fields = {}
        for fld in lead_data.get('field_data', []):
            values = fld.get('values') or []
            fb_fields[fld['name']] = values[0] if values else ''

        # ── name ──────────────────────────────────────────────────────────────
        full_name = (
            fb_fields.get('full_name')
            or ' '.join(filter(None, [
                fb_fields.get('first_name', ''),
                fb_fields.get('last_name', ''),
            ]))
        ).strip()

        # ── phone: prefer explicit phone, fall back to work_phone ─────────────
        phone = (
            fb_fields.get('phone_number')
            or fb_fields.get('phone')
            or fb_fields.get('work_phone_number')
            or ''
        )

        # ── UTM attribution ───────────────────────────────────────────────────
        fb_source = self.env.ref('utm.utm_source_facebook', raise_if_not_found=False)
        fb_medium = self.env.ref('utm.utm_medium_facebook', raise_if_not_found=False)

        campaign = self._get_or_create_utm_campaign(lead_data.get('campaign_name', ''))

        # ── lead name ─────────────────────────────────────────────────────────
        ad_name = lead_data.get('ad_name', '')
        lead_name = '[Facebook Lead] {}{}'.format(
            full_name or fb_fields.get('email', '') or 'Unknown',
            ' — ' + ad_name if ad_name else '',
        )

        # ── description: all raw form fields + metadata ───────────────────────
        desc_lines = [
            '**Source:** Facebook Lead Ad',
            '**Ad:** {} (ID: {})'.format(ad_name, lead_data.get('ad_id', '')),
            '**Campaign:** {} (ID: {})'.format(
                lead_data.get('campaign_name', ''), lead_data.get('campaign_id', '')),
            '**Form ID:** {}'.format(lead_data.get('form_id', '')),
            '**Facebook Lead ID:** {}'.format(lead_data.get('id', '')),
            '',
            '**Form fields:**',
        ]
        for name, value in fb_fields.items():
            desc_lines.append('- {}: {}'.format(
                name.replace('_', ' ').title(), value))

        vals = {
            'name': lead_name,
            'contact_name': full_name or False,
            'partner_name': fb_fields.get('company_name') or fb_fields.get('company') or False,
            'email_from': fb_fields.get('email') or fb_fields.get('work_email') or False,
            'phone': phone or False,
            'description': '\n'.join(desc_lines),
            'type': 'lead',
            # Facebook tracking
            'facebook_lead_id': str(lead_data.get('id', '')),
            'facebook_form_id': str(lead_data.get('form_id', '')),
            'facebook_ad_id': str(lead_data.get('ad_id', '')),
            'facebook_ad_name': ad_name,
            'facebook_page_id': str(lead_data.get('page_id', '')),
        }

        if fb_source:
            vals['source_id'] = fb_source.id
        if fb_medium:
            vals['medium_id'] = fb_medium.id
        if campaign:
            vals['campaign_id'] = campaign.id

        # Default team / salesperson (stored as int in ir.config_parameter)
        team_id = ICP.get_str('dotbd_meta_pixel_capi.fb_lead_default_team_id', False)
        user_id = ICP.get_str('dotbd_meta_pixel_capi.fb_lead_default_user_id', False)
        if team_id:
            try:
                vals['team_id'] = int(team_id)
            except (ValueError, TypeError):
                pass
        if user_id:
            try:
                vals['user_id'] = int(user_id)
            except (ValueError, TypeError):
                pass

        return vals

    @api.model
    def _get_or_create_utm_campaign(self, campaign_name: str):
        """Find or create a utm.campaign matching the Facebook campaign name."""
        if not campaign_name:
            return None
        campaign = self.env['utm.campaign'].sudo().search(
            [('name', '=', campaign_name)], limit=1)
        if not campaign:
            campaign = self.env['utm.campaign'].sudo().create({'name': campaign_name})
        return campaign

    # ── CAPI Lead event ────────────────────────────────────────────────────────

    @staticmethod
    def _send_capi_lead_event(lead, ICP):
        """
        Fire a CAPI 'Lead' event after a Facebook Lead Ad form is submitted.

        This tells Facebook the lead was received so it can attribute the
        conversion and optimise future ad delivery.

        Spec: action_source = 'website' because the lead came from a web-based
        Lead Ad form (even though the form is on Facebook, the conversion
        signal is tied to the ad campaign targeting a website audience).
        """
        pixel_id = ICP.get_str('dotbd_meta_pixel_capi.pixel_id', False)
        access_token = ICP.get_str('dotbd_meta_pixel_capi.access_token', False)
        if not pixel_id or not access_token:
            return

        user_data = {}
        em = hash_email(lead.email_from)
        if em:
            user_data['em'] = [em]
        if lead.phone:
            ph = hash_phone(lead.phone)
            if ph:
                user_data['ph'] = [ph]
        if lead.contact_name:
            parts = lead.contact_name.strip().split(' ', 1)
            fn = hash_fn(parts[0])
            if fn:
                user_data['fn'] = [fn]
            if len(parts) > 1:
                ln = hash_ln(parts[1])
                if ln:
                    user_data['ln'] = [ln]

        base_url = ICP.get_str('web.base.url', '')
        test_code = ICP.get_str('dotbd_meta_pixel_capi.test_event_code', False) or None

        event = build_capi_event(
            event_name='Lead',
            event_id='fb_lead_{}'.format(lead.id),
            event_source_url='{}/contactus'.format(base_url),
            user_data=user_data,
            custom_data={
                'content_name': lead.facebook_ad_name or 'Facebook Lead Ad',
                'content_category': 'Lead Generation',
                'status': 'submitted',
                'lead_event_source': 'Facebook Lead Ad',
            },
        )
        send_fb_capi(pixel_id, access_token, test_code, [event])
