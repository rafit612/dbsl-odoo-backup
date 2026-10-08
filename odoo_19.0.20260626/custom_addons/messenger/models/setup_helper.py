# -*- coding: utf-8 -*-

from odoo import models, fields, api
import logging

_logger = logging.getLogger(__name__)


class MessengerSetupHelper(models.Model):
    """Helper model for managing Messenger and Instagram setup configurations"""
    _name = 'messenger.setup.helper'
    _description = 'Messenger Setup Helper'

    name = fields.Char(string="Name", default="Setup Helper", readonly=True)

    @api.model
    def get_active_messenger_setup(self):
        """Get active messenger setup configuration"""
        return self.env['messenger.setup'].search([], limit=1)

    @api.model
    def get_active_instagram_setup(self):
        """Get active Instagram setup configuration"""
        return self.env['instagram.setup'].search([('active', '=', True)], limit=1)

    @api.model
    def has_messenger_setup(self):
        """Check if messenger setup exists"""
        return bool(self.env['messenger.setup'].search_count([]))

    @api.model
    def has_instagram_setup(self):
        """Check if Instagram setup exists and is active"""
        return bool(self.env['instagram.setup'].search_count([('active', '=', True)]))
