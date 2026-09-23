# -*- coding: utf-8 -*-
# models/vital_images.py - Simple Image Models without Chatter

from odoo import models, fields, api


class SkinVitalImage(models.Model):
    _name = 'hospital.skin.vital.image'
    _description = 'Skin Vital Assessment Images'
    _order = 'sequence, id'
    # Simple image model - no chatter

    skin_vital_id = fields.Many2one('hospital.skin.vital', string="Skin Vital", required=True, ondelete='cascade')
    name = fields.Char(string="Image Name", required=True)
    image = fields.Binary(string="Image", required=True, attachment=True)
    sequence = fields.Integer(string="Sequence", default=10)
    description = fields.Text(string="Description")
    image_type = fields.Selection([
        ('before', 'Before Treatment'),
        ('during', 'During Treatment'),
        ('after', 'After Treatment'),
        ('assessment', 'Assessment'),
        ('progress', 'Progress'),
        ('other', 'Other')
    ], string="Image Type", default='assessment')
    date_taken = fields.Datetime(string="Date Taken", default=fields.Datetime.now)
    taken_by = fields.Many2one('res.users', string="Taken By", default=lambda self: self.env.user)

    def name_get(self):
        result = []
        for record in self:
            name = f"{record.name} ({record.image_type})"
            result.append((record.id, name))
        return result

    def action_view_image(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'View Image',
            'res_model': 'hospital.skin.vital.image',
            'res_id': self.id,
            'view_mode': 'form',
            'view_id': self.env.ref('hospital_management.view_skin_vital_image_fullscreen').id,
            'target': 'new',
        }

    def action_download_image(self):
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{self.id}/image/{self.name}.jpg?download=true',
            'target': 'self',
        }


class HairTransplantVitalImage(models.Model):
    _name = 'hospital.hair.transplant.vital.image'
    _description = 'Hair Transplant Vital Assessment Images'
    _order = 'sequence, id'
    # Simple image model - no chatter

    hair_transplant_vital_id = fields.Many2one('hospital.hair.transplant.vital', string="Hair Transplant Vital", required=True, ondelete='cascade')
    name = fields.Char(string="Image Name", required=True)
    image = fields.Binary(string="Image", required=True, attachment=True)
    sequence = fields.Integer(string="Sequence", default=10)
    description = fields.Text(string="Description")
    image_type = fields.Selection([
        ('before', 'Before Treatment'),
        ('donor_area', 'Donor Area'),
        ('recipient_area', 'Recipient Area'),
        ('scalp_analysis', 'Scalp Analysis'),
        ('hairline_design', 'Hairline Design'),
        ('during', 'During Treatment'),
        ('after', 'After Treatment'), 
        ('progress', 'Progress'),
        ('other', 'Other')
    ], string="Image Type", default='scalp_analysis')
    date_taken = fields.Datetime(string="Date Taken", default=fields.Datetime.now)
    taken_by = fields.Many2one('res.users', string="Taken By", default=lambda self: self.env.user)

    def name_get(self):
        result = []
        for record in self:
            name = f"{record.name} ({record.image_type})"
            result.append((record.id, name))
        return result

    def action_view_image(self):
        return {
            'type': 'ir.actions.act_window',
            'name': 'View Image',
            'res_model': 'hospital.hair.transplant.vital.image',
            'res_id': self.id,
            'view_mode': 'form',
            'view_id': self.env.ref('hospital_management.view_hair_transplant_vital_image_fullscreen').id,
            'target': 'new',
        }

    def action_download_image(self):
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{self.id}/image/{self.name}.jpg?download=true',
            'target': 'self',
        }