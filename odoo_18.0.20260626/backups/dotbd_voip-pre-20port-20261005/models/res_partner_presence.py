# -*- coding: utf-8 -*-
from odoo import models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def _compute_im_status(self):
        super()._compute_im_status()
        # A connected user on a call shows "On a call" (Odoo 18 presence).
        for partner in self:
            if partner.im_status in ('online', 'away') and any(partner.user_ids.mapped('dotbd_voip_on_call')):
                partner.im_status = 'on_call'
