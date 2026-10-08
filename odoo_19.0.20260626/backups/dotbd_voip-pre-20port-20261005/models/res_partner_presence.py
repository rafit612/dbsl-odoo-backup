# -*- coding: utf-8 -*-
from odoo import api, models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    @api.depends("user_ids.manual_im_status", "user_ids.presence_ids.status")
    def _compute_im_status(self):
        super()._compute_im_status()
        # Odoo's own computation does not know "on_call" and would show the
        # user offline; a connected user on a call shows "On a call".
        for partner in self:
            on_call = partner.user_ids.filtered(
                lambda u: u.manual_im_status == 'on_call'
                and any(status not in (False, 'offline') for status in u.presence_ids.mapped('status')))
            if on_call:
                partner.im_status = 'on_call'
