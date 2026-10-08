# -*- coding: utf-8 -*-
"""Unified, searchable index for call audio stored as Odoo attachments."""
from odoo import api, fields, models, _
from odoo.exceptions import AccessError


class DotbdVoipRecording(models.Model):
    _name = 'dotbd.voip.recording'
    _description = 'Call Recording'
    _order = 'recorded_at desc, id desc'
    _rec_name = 'name'

    name = fields.Char(required=True, readonly=True)
    company_id = fields.Many2one('res.company', required=True, index=True, readonly=True)
    phone_number = fields.Char(index=True, readonly=True)
    partner_id = fields.Many2one('res.partner', index=True, readonly=True)
    recorded_at = fields.Datetime(required=True, index=True, readonly=True)
    source = fields.Selection([('call', 'Call'), ('asterisk', 'Asterisk'),
                               ('vapi', 'Vapi')], required=True, readonly=True)
    attachment_id = fields.Many2one('ir.attachment', required=True, ondelete='cascade', index=True)
    call_id = fields.Many2one('dotbd.voip.call', ondelete='set null', index=True, readonly=True)
    outbound_call_id = fields.Many2one('dotbd.voip.outbound.call', ondelete='set null', index=True, readonly=True)
    favorite = fields.Boolean(default=False, index=True)

    _sql_constraints = [
        ('attachment_unique', 'UNIQUE(attachment_id)', 'A recording can only be indexed once.'),
    ]

    @api.model
    def _upsert_call_recording(self, call):
        attachment = call.recording_attachment_id
        if not attachment:
            return
        source = 'asterisk' if call.source == 'asterisk' else 'call'
        values = {
            'name': attachment.name or _('Call recording'),
            'company_id': call.company_id.id or self.env.company.id,
            'phone_number': call.phone_number,
            'partner_id': call.partner_id.id,
            'recorded_at': call.start_date or call.create_date or attachment.create_date or fields.Datetime.now(),
            'source': source, 'attachment_id': attachment.id, 'call_id': call.id,
            'outbound_call_id': False,
        }
        self._upsert(values)

    @api.model
    def _upsert_outbound_recording(self, job, attachment, source):
        if not attachment:
            return
        values = {
            'name': attachment.name or _('Call recording'), 'company_id': job.company_id.id,
            'phone_number': job.phone_number, 'partner_id': job.partner_id.id,
            'recorded_at': job.call_started or job.write_date or job.create_date or fields.Datetime.now(),
            'source': source, 'attachment_id': attachment.id, 'call_id': False,
            'outbound_call_id': job.id,
        }
        self._upsert(values)

    def _upsert(self, values):
        record = self.sudo().search([('attachment_id', '=', values['attachment_id'])], limit=1)
        if record:
            record.write(values)
        else:
            self.sudo().create(values)

    def action_delete_recording(self):
        if not self.env.user.has_group('dotbd_voip.group_voip_manager'):
            raise AccessError(_('Only VoIP administrators can delete recordings.'))
        for recording in self:
            attachment = recording.attachment_id
            if recording.call_id and recording.call_id.recording_attachment_id == attachment:
                recording.call_id.sudo().recording_attachment_id = False
            if recording.outbound_call_id:
                job = recording.outbound_call_id.sudo()
                if job.recording_attachment_id == attachment:
                    job.recording_attachment_id = False
                if job.external_recording_attachment_id == attachment:
                    job.external_recording_attachment_id = False
            attachment.sudo().unlink()
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    @api.model
    def action_sync_and_open(self):
        if not self.env.user.has_group('dotbd_voip.group_voip_manager'):
            raise AccessError(_('Only VoIP administrators can view recordings.'))
        self._sync_company_recordings(self.env.company)
        return self.env['ir.actions.act_window']._for_xml_id('dotbd_voip.action_dotbd_voip_recording')

    @api.model
    def _sync_company_recordings(self, company):
        """Bring call and outbound audio for one company into the recording index."""
        company.ensure_one()
        calls = self.env['dotbd.voip.call'].sudo().search([
            ('company_id', '=', company.id), ('recording_attachment_id', '!=', False)])
        for call in calls:
            self._upsert_call_recording(call)
        if 'dotbd.voip.outbound.call' in self.env:
            jobs = self.env['dotbd.voip.outbound.call'].sudo().search([
                ('company_id', '=', company.id), '|',
                ('recording_attachment_id', '!=', False), ('external_recording_attachment_id', '!=', False)])
            for job in jobs:
                if job.recording_attachment_id:
                    self._upsert_outbound_recording(job, job.recording_attachment_id, 'asterisk')
                if job.external_recording_attachment_id:
                    self._upsert_outbound_recording(job, job.external_recording_attachment_id, 'vapi')


class DotbdVoipCall(models.Model):
    _inherit = 'dotbd.voip.call'

    def write(self, values):
        result = super().write(values)
        if 'recording_attachment_id' in values:
            for call in self.filtered('recording_attachment_id'):
                self.env['dotbd.voip.recording']._upsert_call_recording(call)
                requests = self.env['dotbd.voip.request'].sudo().search([
                    ('call_id', '=', call.id), ('company_id', '=', call.company_id.id),
                ])
                requests._share_call_recording()
                call._notify_recording_to_odoobot()
        return result


class DotbdVoipOutboundCall(models.Model):
    _inherit = 'dotbd.voip.outbound.call'

    def write(self, values):
        result = super().write(values)
        if 'recording_attachment_id' in values or 'external_recording_attachment_id' in values:
            for job in self:
                Index = self.env['dotbd.voip.recording']
                if job.recording_attachment_id:
                    Index._upsert_outbound_recording(job, job.recording_attachment_id, 'asterisk')
                if job.external_recording_attachment_id:
                    Index._upsert_outbound_recording(job, job.external_recording_attachment_id, 'vapi')
        return result
