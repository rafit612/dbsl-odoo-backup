# -*- coding: utf-8 -*-
################################################################################
#
#    Sys mates trading and solutions
#    Author: Rafiur Rahman Rafit
#
################################################################################
from odoo import api, models


class PosSession(models.Model):
    _inherit = "pos.session"

    @api.model
    def _load_pos_data_models(self, config_id):
        models_list = super()._load_pos_data_models(config_id)
        if "pos.modifier.line" not in models_list:
            models_list.append("pos.modifier.line")
        return models_list
