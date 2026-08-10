# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit

################################################################################
from odoo import _, api, fields, models
from odoo.exceptions import UserError

# Browsers can only play these natively. Anything else (mkv, avi, mov, flv...)
# would need server-side transcoding, which Odoo cannot do on its own - so we
# reject it up front with a clear message instead of storing a file that will
# silently fail to play for students.
BROWSER_PLAYABLE_MIMETYPES = {
    'video/mp4', 'video/webm', 'video/ogg', 'video/quicktime',
}
BROWSER_PLAYABLE_EXTENSIONS = ('.mp4', '.m4v', '.webm', '.ogv', '.ogg')


class LocalVideo(models.Model):
    """A video file hosted by Odoo itself (stored in the filestore via
    ir.attachment) and streamed back through our own controller, so it gets
    the same watermark / no-download / progress tracking as any other
    external video - without needing a third-party CDN."""
    _name = 'website.slides.external.video.local'
    _description = 'Odoo-Hosted Video'
    _order = 'create_date desc'

    name = fields.Char(required=True)
    channel_id = fields.Many2one('slide.channel', string='Course', ondelete='cascade', index=True)
    attachment_id = fields.Many2one('ir.attachment', string='File', ondelete='cascade', readonly=True)
    filename = fields.Char(readonly=True)
    mimetype = fields.Char(readonly=True)
    file_size = fields.Integer('Size (bytes)', readonly=True)
    file_size_display = fields.Char('Size', compute='_compute_file_size_display')
    duration_seconds = fields.Float('Duration (seconds)', readonly=True)
    duration_hours = fields.Float('Duration', compute='_compute_duration_hours', help="HH:MM")
    slide_ids = fields.One2many('slide.slide', 'local_video_id', string='Used In')
    slide_count = fields.Integer(compute='_compute_slide_count')

    @api.depends('file_size')
    def _compute_file_size_display(self):
        for rec in self:
            size = rec.file_size or 0
            for unit in ('B', 'KB', 'MB', 'GB'):
                if size < 1024 or unit == 'GB':
                    rec.file_size_display = '%.1f %s' % (size, unit) if unit != 'B' else '%d B' % size
                    break
                size /= 1024.0

    @api.depends('duration_seconds')
    def _compute_duration_hours(self):
        for rec in self:
            rec.duration_hours = (rec.duration_seconds or 0) / 3600.0

    @api.depends('slide_ids')
    def _compute_slide_count(self):
        for rec in self:
            rec.slide_count = len(rec.slide_ids)

    @api.model
    def check_playable(self, filename, mimetype):
        """Raise unless the browser will actually be able to play this file."""
        name = (filename or '').lower()
        if mimetype in BROWSER_PLAYABLE_MIMETYPES or name.endswith(BROWSER_PLAYABLE_EXTENSIONS):
            return True
        raise UserError(_(
            "Browsers can only play MP4, WebM or OGG video. '%s' is not one of "
            "those, so students would see a blank player. Convert it to MP4 "
            "(H.264) first and upload again.", filename or mimetype or 'this file'
        ))

    def video_url(self):
        """Public streaming URL for this video."""
        self.ensure_one()
        return '/elearning/local_video/%s/%s' % (self.id, self.filename or 'video.mp4')

    def action_view_slides(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Lessons using "%s"', self.name),
            'res_model': 'slide.slide',
            'view_mode': 'list,form',
            'domain': [('local_video_id', '=', self.id)],
        }

    def action_use_in_slide(self):
        """Attach this video to the slide that opened the picker."""
        self.ensure_one()
        slide_id = self.env.context.get('target_slide_id')
        if not slide_id:
            raise UserError(_(
                "Open this from a lesson's 'Pick from Odoo Videos' button so "
                "this action knows which lesson to attach the video to."
            ))
        vals = {
            'local_video_id': self.id,
            'external_video_kind': 'local',
            'external_video_url': self.video_url(),
        }
        if self.duration_seconds:
            # completion_time is in hours; Odoo renders it as HH:MM.
            vals['completion_time'] = self.duration_seconds / 3600.0
        self.env['slide.slide'].browse(slide_id).write(vals)
        return {'type': 'ir.actions.act_window_close'}

    def unlink(self):
        # Clear the file off any lesson still pointing at it, so we never
        # leave a lesson silently referencing a deleted video.
        slides = self.env['slide.slide'].sudo().search([('local_video_id', 'in', self.ids)])
        slides.write({'local_video_id': False, 'external_video_url': False})
        attachments = self.attachment_id
        result = super().unlink()
        # Odoo already drops attachments pointing at a deleted record via
        # res_model/res_id, so re-check before unlinking - otherwise this
        # raises MissingError on an already-deleted attachment.
        attachments.exists().sudo().unlink()
        return result
