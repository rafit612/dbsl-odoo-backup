# -*- coding: utf-8 -*-
"""Meeting recordings, made in Odoo web by people allowed to record.

The browser mixes everyone's audio and draws the call's video into one WebM
and uploads it in chunks while recording (a long meeting would not fit one
request); stopping joins the chunks into the final file. A recording belongs
to whoever made it: only they see it until they share it with chosen people.
Everyone in the call is told it is being recorded (bus event + a message in
the conversation).
"""
import logging

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.dotbd_kormi_hr.models._access_setup import ensure_access_rules

from ..compat import attachment_bytes

_logger = logging.getLogger(__name__)

RECORDER_GROUP = 'dotbd_kormi_chat.group_kormi_recorder'
MANAGER_GROUP = 'dotbd_kormi_chat.group_kormi_recording_manager'
VISIBLE = "['|', ('recorder_id', '=', user.id), ('shared_user_ids', 'in', [user.id])]"

RECORDING_ACCESS_RULES = [
    # Internal users read recordings made by them or shared with them;
    # recorders manage their own. Portal users reach shared ones through the
    # app's API (sudo, same filter).
    ('kormi.call.recording', 'kormi.call.recording: own or shared',
     'base.group_user', 'r', VISIBLE),
    ('kormi.call.recording', 'kormi.call.recording: recorder',
     RECORDER_GROUP, 'crud', "[('recorder_id', '=', user.id)]"),
    # Managers (and kormiDotHRM admins): every recording — share, download,
    # delete to free space.
    ('kormi.call.recording', 'kormi.call.recording: manager',
     MANAGER_GROUP, 'crud', None),
]


def _with_duration(data, mimetype):
    """Browsers write WebM without a duration or seek index, so players
    cannot seek it. When the server has ffmpeg, a stream copy (no
    re-encoding, seconds even for an hour) adds both; otherwise the file is
    kept as it came."""
    import shutil
    import subprocess
    import tempfile
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg or 'webm' not in mimetype or not data:
        return data
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = '%s/in.webm' % tmp, '%s/out.webm' % tmp
        with open(src, 'wb') as f:
            f.write(data)
        try:
            subprocess.run([ffmpeg, '-v', 'error', '-y', '-i', src, '-c', 'copy', dst],
                           check=True, timeout=600, capture_output=True)
            with open(dst, 'rb') as f:
                fixed = f.read()
            return fixed or data
        except Exception:
            _logger.warning('kormi recording: ffmpeg could not add a duration; kept as recorded')
            return data


class KormiCallRecording(models.Model):
    _name = 'kormi.call.recording'
    _description = 'kormiDotHRM Meeting Recording'
    _order = 'start_dt desc, id desc'

    name = fields.Char(required=True)
    channel_id = fields.Many2one(
        'discuss.channel', string='Conversation', ondelete='set null', index=True)
    recorder_id = fields.Many2one(
        'res.users', string='Recorded By', required=True, index=True,
        default=lambda self: self.env.user, ondelete='cascade')
    start_dt = fields.Datetime('Started', default=fields.Datetime.now, required=True)
    end_dt = fields.Datetime('Ended')
    duration = fields.Integer('Duration (s)')
    state = fields.Selection([
        ('recording', 'Recording'),
        ('done', 'Saved'),
        ('failed', 'Failed'),
    ], default='recording', required=True, index=True)
    attachment_id = fields.Many2one('ir.attachment', string='File', ondelete='set null')
    mimetype = fields.Char(default='video/webm')
    file_size = fields.Integer('Size (bytes)')
    chunk_count = fields.Integer(default=0)
    shared_user_ids = fields.Many2many(
        'res.users', 'kormi_call_recording_share_rel', 'recording_id', 'user_id',
        string='Shared With',
        help='Internal or portal users who may watch it after signing in.')
    link_access = fields.Selection([
        ('people', 'Only the people it is shared with'),
        ('public', 'Anyone with the link'),
    ], string='Link Access', default='people', required=True,
        help='"Anyone with the link" opens without signing in — use with care.')
    access_token = fields.Char(copy=False, groups='base.group_user')
    share_url = fields.Char('Share Link', compute='_compute_share_url')
    can_manage = fields.Boolean(compute='_compute_is_mine')

    player_html = fields.Html('Player', compute='_compute_player_html', sanitize=False)
    is_mine = fields.Boolean(compute='_compute_is_mine')

    def _compute_player_html(self):
        for rec in self:
            rec.player_html = Markup(
                '<video controls preload="metadata" style="width:100%%;max-height:70vh;background:#000" '
                'src="/kormi/api/v1/chat/recording/file/%d"></video>') % rec.id \
                if rec.state == 'done' and rec.attachment_id else False

    def _compute_is_mine(self):
        manager = self.env.user.has_group(MANAGER_GROUP)
        for rec in self:
            rec.is_mine = rec.recorder_id == self.env.user
            rec.can_manage = rec.is_mine or manager

    def _ensure_token(self):
        import secrets
        for rec in self.sudo():
            if not rec.access_token:
                rec.access_token = secrets.token_urlsafe(24)
        return True

    @api.depends('link_access')
    def _compute_share_url(self):
        for rec in self:
            if not rec.id:
                rec.share_url = False
                continue
            url = '%s/kormi/recording/%d' % (rec.get_base_url(), rec.id)
            if rec.link_access == 'public':
                rec._ensure_token()
                url += '?token=%s' % rec.sudo().access_token
            rec.share_url = url

    def _can_view(self, user=None, token=None):
        """Watching: the public link's token, or a signed-in person who
        recorded it, was given it, or manages recordings."""
        self.ensure_one()
        rec = self.sudo()
        if rec.state != 'done':
            return False
        if token and rec.link_access == 'public' and rec.access_token:
            import hmac
            if hmac.compare_digest(token, rec.access_token):
                return True
        if user and not user._is_public():
            return (rec.recorder_id == user or user in rec.shared_user_ids
                    or user.has_group(MANAGER_GROUP))
        return False

    def _can_manage(self, user=None):
        user = user or self.env.user
        return all(r.sudo().recorder_id == user for r in self) or user.has_group(MANAGER_GROUP)

    def action_download(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'target': 'self',
                'url': '/kormi/recording/%d/file?download=1' % self.id}

    def action_open_link(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_url', 'target': 'new', 'url': self.share_url}

    def action_new_link(self):
        """A new public link; the old one stops working."""
        import secrets
        for rec in self.sudo():
            rec.access_token = secrets.token_urlsafe(24)
        return True

    def unlink(self):
        # The file and any leftover chunks go too — that is the point of
        # deleting (disk space).
        files = self.sudo().attachment_id
        chunks = self.env['ir.attachment'].sudo().search([
            ('res_model', '=', self._name), ('res_id', 'in', self.ids)])
        result = super().unlink()
        (files | chunks).exists().unlink()
        return result

    def write(self, vals):
        # Sharing from the form: the recorder may change who it is shared with
        # (and the name); the push goes to people newly added.
        if set(vals) <= {'shared_user_ids', 'name', 'link_access'} and 'shared_user_ids' in vals:
            before = {r.id: r.shared_user_ids for r in self}
            result = super().write(vals)
            for rec in self:
                added = rec.shared_user_ids - before[rec.id]
                if added:
                    self.env['kormi.chat.push']._queue(added, {
                        'kind': 'recording_shared', 'title': 'Meeting recording',
                        'body': '%s shared "%s" with you' % (rec.recorder_id.name, rec.name),
                        'recording_id': rec.id,
                    })
            return result
        return super().write(vals)

    def _register_hook(self):
        super()._register_hook()
        ensure_access_rules(self.env, RECORDING_ACCESS_RULES)

    # ── Who may do what ─────────────────────────────────────────────────────

    @api.model
    def _can_record(self, user=None):
        user = user or self.env.user
        config = self.env['kormi.config'].sudo().get_singleton()
        return bool(config.chat_recording_enabled and not user.share
                    and user.has_group(RECORDER_GROUP))

    @api.model
    def _visible(self, user=None):
        user = user or self.env.user
        domain = [('state', '=', 'done')]
        if not user.has_group(MANAGER_GROUP):
            domain = ['|', ('recorder_id', '=', user.id), ('shared_user_ids', 'in', user.ids)] + domain
        return self.sudo().search(domain)

    def _check_owner(self):
        """Recording (chunks, stop) is the recorder's alone."""
        for rec in self:
            if rec.recorder_id != self.env.user:
                raise AccessError('Only the person who recorded this can do that.')

    def _check_manage(self):
        """Sharing, the link, deleting: the recorder or a manager."""
        if not self._can_manage():
            raise AccessError('Only the recorder or a recordings manager can do that.')

    @api.model
    def _active_for(self, channel):
        return self.sudo().search([
            ('channel_id', '=', channel.id), ('state', '=', 'recording'),
        ], limit=1)

    # ── Life cycle ──────────────────────────────────────────────────────────

    @api.model
    def _start(self, channel):
        if not self._can_record():
            raise AccessError('Ask your administrator for the "Record meetings" right.')
        if not channel.sudo().rtc_session_ids.filtered(
                lambda s: s.channel_member_id.partner_id == self.env.user.partner_id):
            raise UserError('Join the call before recording it.')
        current = self._active_for(channel)
        if current:
            return current
        now = fields.Datetime.now()
        rec = self.sudo().create({
            'name': '%s — %s' % (channel.name or 'Meeting',
                                 fields.Datetime.context_timestamp(self, now).strftime('%d %b %Y %H:%M')),
            'channel_id': channel.id,
            'recorder_id': self.env.user.id,
            'start_dt': now,
        })
        rec._announce(True)
        return rec

    def _add_chunk(self, seq, data):
        self.ensure_one()
        self._check_owner()
        if self.state != 'recording':
            raise UserError('This recording has ended.')
        self.env['ir.attachment'].sudo().create({
            'name': 'chunk-%06d' % int(seq),
            'res_model': self._name,
            'res_id': self.id,
            'raw': data,
            'mimetype': 'application/octet-stream',
        })
        self.sudo().chunk_count = self.chunk_count + 1

    def _chunks(self):
        return self.env['ir.attachment'].sudo().search([
            ('res_model', '=', self._name), ('res_id', '=', self.id),
            ('name', '=like', 'chunk-%'),
        ], order='name')

    def _finish(self, mimetype=None):
        """Join the chunks into the final file (WebM chunks from one
        MediaRecorder concatenate into a valid file)."""
        self.ensure_one()
        self._check_owner()
        rec = self.sudo()
        if rec.state != 'recording':
            return rec
        chunks = rec._chunks()
        now = fields.Datetime.now()
        vals = {'end_dt': now, 'duration': int((now - rec.start_dt).total_seconds())}
        if not chunks:
            vals['state'] = 'failed'
        else:
            data = b''.join(attachment_bytes(c) for c in chunks)
            mimetype = (mimetype or rec.mimetype or 'video/webm').split(';')[0]
            data = _with_duration(data, mimetype)
            ext = 'webm' if 'webm' in mimetype else 'mp4'
            attachment = self.env['ir.attachment'].sudo().create({
                'name': '%s.%s' % (rec.name, ext),
                'res_model': self._name,
                'res_id': rec.id,
                'raw': data,
                'mimetype': mimetype,
            })
            chunks.unlink()
            vals.update(state='done', attachment_id=attachment.id,
                        file_size=len(data), mimetype=mimetype)
        rec.write(vals)
        rec._announce(False)
        return rec

    def _announce(self, on):
        """Tell the call: a red REC badge in the app and in Odoo web, and a
        line in the conversation, so nobody is recorded without knowing."""
        for rec in self.sudo():
            channel = rec.channel_id
            if not channel:
                continue
            channel._kormi_notify('kormi.call/recording', {
                'on': on,
                'recording_id': rec.id,
                'by': rec.recorder_id.name or '',
            })
            if on:
                body = Markup('🔴 <b>%s</b> started recording this call.') % rec.recorder_id.name
            else:
                body = Markup('⏹️ <b>%s</b> stopped recording (%s).') % (
                    rec.recorder_id.name, rec._duration_label())
            channel.message_post(body=body, message_type='notification',
                                 subtype_xmlid='mail.mt_note',
                                 author_id=rec.recorder_id.partner_id.id)

    def _duration_label(self):
        seconds = self.duration or 0
        h, rest = divmod(seconds, 3600)
        m, s = divmod(rest, 60)
        return '%d:%02d:%02d' % (h, m, s) if h else '%d:%02d' % (m, s)

    def _share(self, users):
        self.ensure_one()
        self._check_manage()
        added = users - self.shared_user_ids - self.recorder_id
        self.sudo().shared_user_ids = [(6, 0, (self.shared_user_ids | added).ids)]
        if added:
            self.env['kormi.chat.push']._queue(added, {
                'kind': 'recording_shared',
                'title': 'Meeting recording',
                'body': '%s shared "%s" with you' % (self.recorder_id.name, self.name),
                'recording_id': self.id,
            })
        return added

    def _unshare(self, users):
        self.ensure_one()
        self._check_manage()
        self.sudo().shared_user_ids = [(3, u.id) for u in users]

    def _api(self, user=None):
        user = user or self.env.user
        self.ensure_one()
        return {
            'id': self.id,
            'name': self.name,
            'channel_id': self.channel_id.id,
            'channel_name': self.channel_id.name or '',
            'recorded_by': self.recorder_id.name or '',
            'mine': self.recorder_id == user,
            'start': fields.Datetime.to_string(self.start_dt),
            'duration': self.duration,
            'size': self.file_size,
            'mimetype': self.mimetype or 'video/webm',
            'url': '/kormi/api/v1/chat/recording/file/%d' % self.id,
            'can_manage': self._can_manage(user),
            'link_access': self.link_access,
            'share_url': self.share_url if self._can_manage(user) else None,
            'download_url': '/kormi/recording/%d/file?download=1' % self.id,
            'shared_with': [{'id': u.id, 'name': u.name} for u in self.shared_user_ids]
            if self._can_manage(user) else [],
        }
