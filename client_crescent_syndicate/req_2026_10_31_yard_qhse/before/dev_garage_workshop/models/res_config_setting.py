# -*- coding: utf-8 -*-
##############################################################################
#
#    OpenERP, Open Source Management Solution
#    Copyright (C) 2015 DevIntelle Consulting Service Pvt.Ltd (<http://www.devintellecs.com>).
#
#    For Module Support : devintelle@gmail.com  or Skype : devintelle
#
##############################################################################

from odoo import models, fields, api
from odoo.exceptions import ValidationError


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    expiry_before_days = fields.Integer(string="Before Days",default=1)

    # required_qhsc_rights = fields.Boolean(string="Required QHSC Rights", 
    # related='company_id.required_qhsc_rights', readonly=False)

    @api.onchange('expiry_before_days')
    def _check_days(self):
        if self.expiry_before_days is not None and self.expiry_before_days <= 0:
            raise ValidationError("Before Days must be greater than 0")

    @api.constrains('expiry_before_days')
    def _constrain_days(self):
        for record in self:
            if record.expiry_before_days is not None and record.expiry_before_days <= 0:
                raise ValidationError("Before Days must be greater than 0")

    def set_values(self):
        super().set_values()
        self.env['ir.config_parameter'].sudo().set_param(
            "dev_garage_workshop.expiry_before_days",
            self.expiry_before_days or 1
        )

    @api.model
    def get_values(self):
        res = super().get_values()
        params = self.env['ir.config_parameter'].sudo()
        expiry_days = int(params.get_param("dev_garage_workshop.expiry_before_days", 1))
        res.update({'expiry_before_days': expiry_days})
        return res


# class Company(models.Model):
#     _inherit = 'res.company'

#     required_qhsc_rights = fields.Boolean(string="Required QHSC Rights")

# vim:expandtab:smartindent:tabstop=4:softtabstop=4:shiftwidth=4:
