# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit

################################################################################
from odoo import _, fields, models
from odoo.exceptions import UserError


class LocalVideoUploadWizard(models.TransientModel):
    _name = 'website.slides.external.video.local.upload.wizard'
    _description = 'Upload Video to Odoo'

    slide_id = fields.Many2one('slide.slide', ondelete='cascade')
    channel_id = fields.Many2one('slide.channel', string='Course', ondelete='cascade')
    name = fields.Char('Title', required=True)
    uploaded_video_id = fields.Many2one(
        'website.slides.external.video.local', string='Video File',
        help="The uploaded file. Choosing a file uploads it immediately so the "
             "progress bar can show real transfer percentage."
    )

    def action_attach(self):
        self.ensure_one()
        if not self.uploaded_video_id:
            raise UserError(_("Choose a video file first - it uploads as soon as you pick it."))
        vals = {}
        if self.name:
            vals['name'] = self.name
        if self.channel_id:
            vals['channel_id'] = self.channel_id.id
        if vals:
            self.uploaded_video_id.write(vals)
        if self.slide_id:
            slide_vals = {
                'local_video_id': self.uploaded_video_id.id,
                'external_video_kind': 'local',
                'external_video_url': self.uploaded_video_id.video_url(),
            }
            # completion_time is in hours; Odoo renders it as HH:MM.
            if self.uploaded_video_id.duration_seconds:
                slide_vals['completion_time'] = self.uploaded_video_id.duration_seconds / 3600.0
            self.slide_id.write(slide_vals)
        return {'type': 'ir.actions.act_window_close'}
