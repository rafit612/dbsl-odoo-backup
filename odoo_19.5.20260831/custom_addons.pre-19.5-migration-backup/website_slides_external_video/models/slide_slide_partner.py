# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit

################################################################################
from odoo import fields, models


class SlideSlidePartner(models.Model):
    """Stores how far each attendee has watched a video, so playback can
    resume where they left off instead of restarting from zero."""
    _inherit = 'slide.slide.partner'

    resume_position = fields.Float(
        'Resume Position (seconds)', default=0.0,
        help="Playback position of the last time this attendee watched this "
             "video. Used to offer 'resume where you left off'."
    )
    watched_duration = fields.Float(
        'Video Duration (seconds)', default=0.0,
        help="Duration reported by the player, kept alongside the resume "
             "position so progress can be shown as a percentage."
    )
