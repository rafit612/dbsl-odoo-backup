# -*- coding: utf-8 -*-
from odoo import models


class HelpdeskTicket(models.Model):
    _name = 'helpdesk.ticket'
    _inherit = ['helpdesk.ticket', 'dotbd.voip.queue.mixin']
