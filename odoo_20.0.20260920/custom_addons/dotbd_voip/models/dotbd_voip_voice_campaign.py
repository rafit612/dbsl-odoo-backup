# -*- coding: utf-8 -*-
"""Bulk voice campaigns and recipient-level PBX playback results."""
import io
import base64
import csv
import re
import zipfile
import xml.etree.ElementTree as ET
import wave
from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import AccessError, UserError
from odoo.tools.binary import BinaryBytes

from .utils import clean_number, number_tail


class DotbdVoipVoiceCampaign(models.Model):
    _name = 'dotbd.voip.voice.campaign'
    _description = 'VoIP Voice Marketing Campaign'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'create_date desc, id desc'
    _check_company_auto = True

    name = fields.Char(required=True, tracking=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 index=True, tracking=True)
    language = fields.Selection([('bn', 'Bengali'), ('en', 'English')], required=True, default='bn')
    audio_mode = fields.Selection([('upload', 'Recorded WAV'), ('tts', 'Generate one reusable AI voice clip')],
                                  required=True, default='upload')
    response_mode = fields.Selection([('none', 'No keypad response'), ('keypad', 'Collect one keypad response')],
                                     required=True, default='none')
    script_text = fields.Text(help='Used once to generate the shared campaign WAV when AI voice is selected.')
    audience_file = fields.Binary(string='Audience CSV/XLSX', attachment=False, copy=False)
    audience_filename = fields.Char(copy=False)
    scheduled_at = fields.Datetime(string='Schedule calls at', default=fields.Datetime.now,
                                   required=True, tracking=True)
    audio_binary = fields.Binary(string='Campaign WAV', attachment=True, copy=False)
    audio_filename = fields.Char(copy=False)
    audio_duration_seconds = fields.Integer(readonly=True, copy=False)
    partner_ids = fields.Many2many('res.partner', string='Audience', check_company=True)
    recipient_ids = fields.One2many('dotbd.voip.voice.campaign.recipient', 'campaign_id', string='Recipients')
    state = fields.Selection([('draft', 'Draft'), ('queued', 'Queued'), ('running', 'Running'),
                              ('done', 'Completed'), ('cancelled', 'Cancelled')],
                             default='draft', required=True, tracking=True, index=True, copy=False)
    total_count = fields.Integer(compute='_compute_counts')
    queued_count = fields.Integer(compute='_compute_counts')
    excluded_count = fields.Integer(compute='_compute_counts')
    answered_count = fields.Integer(compute='_compute_counts')
    heard_5_count = fields.Integer(compute='_compute_counts')
    heard_10_count = fields.Integer(compute='_compute_counts')
    completed_audio_count = fields.Integer(compute='_compute_counts')
    failed_count = fields.Integer(compute='_compute_counts')
    response_count = fields.Integer(compute='_compute_counts')

    @api.depends('recipient_ids.state', 'recipient_ids.connected_seconds',
                 'recipient_ids.playback_completed', 'recipient_ids.response_digit',
                 'recipient_ids.outbound_call_id.state')
    def _compute_counts(self):
        for campaign in self:
            recipients = campaign.recipient_ids
            campaign.total_count = len(recipients)
            campaign.queued_count = len(recipients.filtered(lambda row: row.state in ('queued', 'calling')))
            campaign.excluded_count = len(recipients.filtered(lambda row: row.state == 'excluded'))
            campaign.answered_count = len(recipients.filtered(lambda row: row.answered))
            campaign.heard_5_count = len(recipients.filtered(lambda row: row.connected_seconds >= 5))
            campaign.heard_10_count = len(recipients.filtered(lambda row: row.connected_seconds >= 10))
            campaign.completed_audio_count = len(recipients.filtered('playback_completed'))
            campaign.failed_count = len(recipients.filtered(lambda row: row.state in ('failed', 'busy', 'no_answer', 'rejected')))
            campaign.response_count = len(recipients.filtered('response_digit'))

    def _check_voip_manager(self):
        if not self.env.user.has_group('dotbd_voip.group_voip_manager'):
            raise AccessError(_('Only VoIP administrators can manage voice campaigns.'))

    def write(self, vals):
        frozen_fields = {'company_id', 'language', 'audio_mode', 'response_mode', 'script_text',
                         'audio_binary', 'audio_filename', 'partner_ids', 'scheduled_at'}
        if frozen_fields.intersection(vals) and any(campaign.state != 'draft' for campaign in self):
            raise UserError(_('Campaign content and audience cannot change after queueing. Duplicate the campaign to edit it.'))
        return super().write(vals)

    @staticmethod
    def _duration(audio):
        try:
            with wave.open(io.BytesIO(audio), 'rb') as wav:
                return int(wav.getnframes() / max(1, wav.getframerate()))
        except (wave.Error, EOFError, OSError, ZeroDivisionError) as error:
            raise UserError(_('Campaign audio must be a valid WAV file.')) from error

    def action_prepare_audio(self):
        self._check_voip_manager()
        for campaign in self:
            if campaign.audio_mode == 'tts':
                if not campaign.script_text or not campaign.script_text.strip():
                    raise UserError(_('Enter the campaign script before generating its voice audio.'))
                generated = campaign.company_id._dotbd_voip_generate_tts_wav(campaign.script_text.strip())
                raw = bytes(generated)
                campaign.write({'audio_binary': BinaryBytes(raw, filename=f'voice-campaign-{campaign.id}.wav'),
                                'audio_filename': f'voice-campaign-{campaign.id}.wav'})
            else:
                if not campaign.audio_binary:
                    raise UserError(_('Upload a WAV recording first.'))
                raw = campaign.audio_binary.content
            if not raw.startswith(b'RIFF') or len(raw) > 32 * 1024 * 1024:
                raise UserError(_('Campaign audio must be a WAV file no larger than 32 MB.'))
            campaign.audio_duration_seconds = campaign._duration(raw)
        return True

    @staticmethod
    def _read_audience_rows(raw, filename):
        """Read a small CSV or first-sheet XLSX phone list without loading external packages."""
        if len(raw) > 5 * 1024 * 1024:
            raise UserError(_('Audience files must be 5 MB or smaller.'))
        if (filename or '').lower().endswith('.csv'):
            try:
                text = raw.decode('utf-8-sig')
                rows = list(csv.reader(io.StringIO(text)))
                if len(rows) > 10001:
                    raise UserError(_('Audience files are limited to 10,000 rows plus a header.'))
                return rows
            except (UnicodeDecodeError, csv.Error) as error:
                raise UserError(_('Could not read this CSV as UTF-8.')) from error
        if not (filename or '').lower().endswith('.xlsx'):
            raise UserError(_('Upload a CSV or XLSX file.'))
        try:
            with zipfile.ZipFile(io.BytesIO(raw)) as archive:
                names = set(archive.namelist())
                if sum(info.file_size for info in archive.infolist()) > 30 * 1024 * 1024:
                    raise UserError(_('Uncompressed XLSX content must be 30 MB or smaller.'))
                sheet_name = 'xl/worksheets/sheet1.xml'
                if sheet_name not in names:
                    raise UserError(_('The XLSX file has no first worksheet.'))
                shared = []
                if 'xl/sharedStrings.xml' in names:
                    root = ET.fromstring(archive.read('xl/sharedStrings.xml'))
                    shared = [''.join(node.itertext()) for node in root]
                root = ET.fromstring(archive.read(sheet_name))
                rows = []
                ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
                for row in root.findall('.//m:sheetData/m:row', ns):
                    values = []
                    for cell in row.findall('m:c', ns):
                        match = re.match(r'([A-Z]+)', cell.get('r', ''))
                        if not match:
                            raise UserError(_('This XLSX sheet contains an invalid cell reference.'))
                        letters = match.group(1)
                        column = 0
                        for char in letters:
                            column = column * 26 + ord(char) - 64
                        if column > 16384:
                            raise UserError(_('This XLSX sheet contains an invalid column.'))
                        while len(values) < column:
                            values.append('')
                        value = cell.find('m:v', ns)
                        item = value.text or '' if value is not None else ''
                        if cell.get('t') == 's' and item:
                            item = shared[int(item)]
                        elif cell.get('t') == 'inlineStr':
                            inline = cell.find('m:is', ns)
                            item = ''.join(inline.itertext()) if inline is not None else ''
                        values[column - 1] = item
                    rows.append(values)
                    if len(rows) > 10001:
                        raise UserError(_('Audience files are limited to 10,000 rows.'))
                return rows
        except (zipfile.BadZipFile, ET.ParseError, KeyError, ValueError, IndexError) as error:
            raise UserError(_('Could not read the first worksheet in this XLSX file.')) from error

    def action_import_audience(self):
        self._check_voip_manager()
        self.ensure_one()
        if self.state != 'draft':
            raise UserError(_('Audience can only be imported while the campaign is a draft.'))
        if not self.audience_file:
            raise UserError(_('Choose a CSV or XLSX audience file first.'))
        raw = base64.b64decode(self.audience_file)
        rows = self._read_audience_rows(raw, self.audience_filename)
        if not rows:
            raise UserError(_('The audience file is empty.'))
        header = [str(value).strip().lower() for value in rows[0]]
        phone_col = next((idx for idx, value in enumerate(header)
                          if value in ('phone', 'mobile', 'phone number', 'mobile number', 'telephone')), None)
        if phone_col is None:
            raise UserError(_('Add a Phone, Mobile, Phone Number, or Mobile Number column header.'))
        numbers = {number_tail(clean_number(str(row[phone_col]))) for row in rows[1:]
                   if len(row) > phone_col and row[phone_col]}
        numbers.discard('')
        if len(numbers) > 10000:
            raise UserError(_('Audience files are limited to 10,000 phone numbers.'))
        # res.partner has no "mobile" field from Odoo 19 on.
        Partner = self.env['res.partner']
        number_domain = (['|', ('mobile', '!=', False), ('phone', '!=', False)]
                         if 'mobile' in Partner._fields else [('phone', '!=', False)])
        candidates = Partner.search(
            number_domain + [('company_id', 'in', [False, self.company_id.id])], limit=50000)
        matches = candidates.filtered(lambda partner: number_tail(clean_number(
            (partner['mobile'] if 'mobile' in partner._fields else False) or partner.phone or '')) in numbers)
        self.partner_ids = [(6, 0, list(set(self.partner_ids.ids + matches.ids)))]
        self.message_post(body=_('Audience import matched %(matched)s existing contact(s). Call consent and opt-out are checked again when queued; unknown numbers were not added as contacts.', matched=len(matches)))
        self.audience_file = False
        self.audience_filename = False
        return True

    def action_open_report(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': _('Campaign report'),
            'res_model': 'dotbd.voip.voice.campaign.recipient',
            'view_mode': 'list,graph,pivot',
            'domain': [('campaign_id', '=', self.id)],
            'context': {'search_default_group_campaign': 1},
            'target': 'current',
        }

    def action_queue(self):
        self._check_voip_manager()
        Outbound = self.env['dotbd.voip.outbound.call']
        Recipient = self.env['dotbd.voip.voice.campaign.recipient'].sudo()
        for campaign in self:
            if campaign.state != 'draft':
                raise UserError(_('Only draft campaigns can be queued.'))
            if not campaign.audio_binary or not campaign.audio_duration_seconds:
                raise UserError(_('Prepare and validate the WAV before queueing this campaign.'))
            seen = set()
            recipients = Recipient
            for partner in campaign.partner_ids.sorted('id'):
                mobile = partner['mobile'] if 'mobile' in partner._fields else False
                phone = clean_number(mobile or partner.phone or '')
                tail = number_tail(phone)
                reason = False
                if not tail or len(tail) < 8:
                    reason = _('No valid phone number.')
                elif partner.dotbd_voip_marketing_call_opt_out:
                    reason = _('Contact opted out of marketing calls.')
                elif not partner.dotbd_voip_marketing_call_consent:
                    reason = _('Marketing call consent is not recorded.')
                elif tail in seen:
                    reason = _('This phone number is already included in the campaign.')
                elif partner.company_id and partner.company_id != campaign.company_id:
                    reason = _('Contact belongs to another company.')
                if tail:
                    seen.add(tail)
                recipient = Recipient.create({
                    'campaign_id': campaign.id, 'company_id': campaign.company_id.id,
                    'partner_id': partner.id, 'phone_number': phone,
                    'state': 'excluded' if reason else 'queued', 'result_note': reason,
                })
                recipients |= recipient
                if reason:
                    continue
                event_key = f'voice-campaign:{campaign.id}:{tail}'
                job = Outbound.create({
                    'name': _('%(campaign)s: %(customer)s', campaign=campaign.name,
                              customer=partner.display_name),
                    'company_id': campaign.company_id.id, 'partner_id': partner.id,
                    'phone_number': phone, 'event_type': 'marketing_campaign',
                    'event_key': event_key,
                    'scheduled_at': max(campaign.scheduled_at or fields.Datetime.now(), fields.Datetime.now()),
                    'campaign_id': campaign.id, 'campaign_recipient_id': recipient.id,
                    'call_language': campaign.language,
                    'state': 'ready',
                })
                job.script_text = job._call_script_with_notice()
                recipient.outbound_call_id = job
            campaign.state = 'queued'
            campaign.message_post(body=_(
                'Campaign queued: %(eligible)s eligible recipient(s), %(excluded)s excluded. Calls follow the company PBX concurrency and calling-hours settings.',
                eligible=len(recipients.filtered(lambda row: row.state == 'queued')),
                excluded=len(recipients.filtered(lambda row: row.state == 'excluded'))))
            if not recipients.filtered(lambda row: row.state == 'queued'):
                campaign.state = 'done'
        cron = self.env.ref('dotbd_voip.ir_cron_dotbd_voip_outbound_calls', raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger()
        return True

    def action_cancel(self):
        self._check_voip_manager()
        for campaign in self:
            pending = campaign.recipient_ids.filtered(
                lambda row: row.outbound_call_id and row.outbound_call_id.state in ('queued', 'ready'))
            pending.mapped('outbound_call_id').action_cancel()
            pending.sudo().write({'state': 'cancelled',
                                  'result_note': _('Campaign stopped by an administrator.')})
            campaign.state = 'cancelled'
        return True

    @api.model
    def _cron_reconcile_voice_campaigns(self):
        """Mark calls without a PBX completion callback unresolved, never as listened/no-answer."""
        now = fields.Datetime.now()
        jobs_sudo = self.env['dotbd.voip.outbound.call'].sudo().search([
            ('event_type', '=', 'marketing_campaign'), ('state', '=', 'sent'),
            ('call_started', '!=', False),
        ], limit=500)
        for job in jobs_sudo:
            wait_seconds = max(180, (job.campaign_id.audio_duration_seconds or 0) + 120)
            if job.call_started > now - timedelta(seconds=wait_seconds):
                continue
            reason = _('PBX did not return a final call result; the outcome is unknown.')
            job.write({'state': 'failed', 'campaign_call_outcome': 'failed',
                       'call_finished_at': now, 'last_error': reason})
            if job.campaign_recipient_id:
                job.campaign_recipient_id.write({'state': 'failed', 'result_note': reason})
        campaigns_sudo = self.sudo().search([
            ('state', 'in', ('queued', 'running')),
        ], limit=500)
        for campaign in campaigns_sudo:
            active_count = campaign.recipient_ids.filtered(lambda row: row.state in ('queued', 'calling'))
            if not active_count:
                campaign.state = 'done'


class DotbdVoipVoiceCampaignRecipient(models.Model):
    _name = 'dotbd.voip.voice.campaign.recipient'
    _description = 'Voice Campaign Recipient'
    _order = 'id'
    _check_company_auto = True

    campaign_id = fields.Many2one('dotbd.voip.voice.campaign', required=True, ondelete='cascade',
                                  index=True, check_company=True)
    company_id = fields.Many2one(related='campaign_id.company_id', store=True, index=True)
    partner_id = fields.Many2one('res.partner', required=True, index=True, check_company=True)
    phone_number = fields.Char(required=True, index=True)
    outbound_call_id = fields.Many2one('dotbd.voip.outbound.call', readonly=True, ondelete='set null',
                                       index=True, check_company=True)
    state = fields.Selection([('queued', 'Queued'), ('calling', 'Call started'), ('answered', 'Answered'),
                              ('played_full', 'Audio completed'), ('no_answer', 'No answer'),
                              ('busy', 'Busy'), ('rejected', 'Rejected'), ('failed', 'Failed'),
                              ('excluded', 'Excluded'), ('cancelled', 'Cancelled')],
                             required=True, default='queued', index=True)
    answered = fields.Boolean(readonly=True, index=True)
    connected_seconds = fields.Integer(readonly=True, default=0)
    playback_completed = fields.Boolean(readonly=True, default=False)
    response_digit = fields.Selection([('1', 'Interested'), ('2', 'Request a callback'), ('9', 'Opt out')], readonly=True)
    result_note = fields.Char(readonly=True)
    _campaign_partner_unique = models.Constraint('UNIQUE(campaign_id, partner_id)',
                                                  'A contact can appear only once in a campaign.')


class DotbdVoipOutboundCall(models.Model):
    _inherit = 'dotbd.voip.outbound.call'

    event_type = fields.Selection(selection_add=[('marketing_campaign', 'Voice Marketing Campaign')],
                                  ondelete={'marketing_campaign': 'cascade'})
    campaign_id = fields.Many2one('dotbd.voip.voice.campaign', index=True, readonly=True,
                                  ondelete='set null', check_company=True)
    campaign_recipient_id = fields.Many2one('dotbd.voip.voice.campaign.recipient', index=True,
                                            readonly=True, ondelete='set null', check_company=True)
    campaign_connected_seconds = fields.Integer(readonly=True, copy=False, default=0)
    campaign_playback_completed = fields.Boolean(readonly=True, copy=False, default=False)
    campaign_response_digit = fields.Selection([('1', 'Interested'), ('2', 'Request a callback'),
                                                ('9', 'Opt out')], readonly=True, copy=False)
    campaign_call_outcome = fields.Selection([
        ('answered', 'Answered'), ('no_answer', 'No answer'), ('busy', 'Busy'),
        ('rejected', 'Rejected'), ('failed', 'Failed'),
    ], readonly=True, copy=False)

    def _automation_enabled(self, company, event_type):
        if event_type == 'marketing_campaign':
            return bool(self.campaign_id and self.campaign_id.state in ('queued', 'running'))
        return super()._automation_enabled(company, event_type)

    def _call_script_parts(self):
        self.ensure_one()
        if self.event_type != 'marketing_campaign':
            return super()._call_script_parts()
        campaign = self.campaign_id
        script = (campaign.script_text or campaign.name) if campaign else self.name
        language = campaign.language if campaign else self.call_language or 'bn'
        return {'language': language, 'body': script, 'opening': '', 'closing': '',
                'closing_language': language, 'full': script}

    def _generate_audio(self):
        campaign_jobs = self.filtered(lambda job: job.event_type == 'marketing_campaign')
        for job in campaign_jobs:
            campaign = job.campaign_id
            if not campaign or not campaign.audio_binary:
                raise UserError(_('The voice campaign WAV is missing.'))
            job.write({'script_text': job._call_script_with_notice(), 'call_language': campaign.language,
                       'state': 'ready', 'last_error': False})
        other_jobs = self - campaign_jobs
        if other_jobs:
            return super(DotbdVoipOutboundCall, other_jobs)._generate_audio()
        return True

    def _originate_asterisk(self):
        self.ensure_one()
        if self.event_type == 'marketing_campaign' and not self.campaign_id.audio_binary:
            raise UserError(_('The campaign audio is not available on the PBX.'))
        result = super()._originate_asterisk()
        if self.event_type == 'marketing_campaign' and self.campaign_recipient_id:
            self.campaign_recipient_id.sudo().write({'state': 'calling'})
            if self.campaign_id.state == 'queued':
                self.campaign_id.sudo().write({'state': 'running'})
        return result

    def _originate(self):
        self.ensure_one()
        if self.event_type == 'marketing_campaign':
            return self._originate_asterisk()
        return super()._originate()
