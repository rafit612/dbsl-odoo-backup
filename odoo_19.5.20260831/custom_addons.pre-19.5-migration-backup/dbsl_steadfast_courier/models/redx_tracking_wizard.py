# -*- coding: utf-8 -*-

from odoo import models, fields, api, _
from odoo.exceptions import UserError
import logging

_logger = logging.getLogger(__name__)


class RedXTrackingWizard(models.TransientModel):
    _name = 'redx.tracking.wizard'
    _description = 'RedX Parcel Tracking Wizard'

    tracking_id = fields.Char(string='Tracking ID', required=True,
                             help='Enter the RedX tracking ID to fetch parcel details')
    config_id = fields.Many2one('redx.configuration', string='RedX Configuration',
                               default=lambda self: self.env['redx.configuration'].search([('active', '=', True)], limit=1))

    def action_fetch_details(self):
        """Fetch parcel details and show the tracking log"""
        self.ensure_one()

        if not self.config_id:
            raise UserError(_("Please select a RedX configuration"))

        try:
            # Fetch parcel details using the tracking log model
            tracking_log = self.env['redx.tracking.log'].fetch_parcel_details(
                self.tracking_id,
                self.config_id.id
            )

            # Open the tracking log record
            return {
                'name': f'RedX Parcel Details - {self.tracking_id}',
                'type': 'ir.actions.act_window',
                'res_model': 'redx.tracking.log',
                'res_id': tracking_log.id,
                'view_mode': 'form',
                'target': 'current',
                'context': {'create': False}
            }

        except Exception as e:
            raise UserError(_("Failed to fetch parcel details: %s") % str(e))


class RedXAreaSyncWizard(models.TransientModel):
    _name = 'redx.area.sync.wizard'
    _description = 'RedX Area Sync Wizard'

    config_id = fields.Many2one('redx.configuration', string='RedX Configuration', required=True)
    sync_type = fields.Selection([
        ('all', 'All Areas'),
        ('postal_code', 'By Postal Code'),
        ('district', 'By District Name')
    ], string='Sync Type', required=True, default='all')

    postal_code = fields.Integer(string='Postal Code',
                                help='Enter postal code to sync areas')
    district_name = fields.Char(string='District Name',
                               help='Enter district name to sync areas')

    @api.onchange('sync_type')
    def _onchange_sync_type(self):
        """Clear fields when sync type changes"""
        if self.sync_type != 'postal_code':
            self.postal_code = 0
        if self.sync_type != 'district':
            self.district_name = ''

    def action_sync_areas(self):
        """Sync areas based on selected type"""
        self.ensure_one()

        try:
            if self.sync_type == 'all':
                # Use the existing sync method
                self.config_id.action_sync_areas()
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _("✅ Sync Started"),
                        'message': "All areas sync has been initiated. Check notifications for results.",
                        'type': 'success',
                    }
                }

            elif self.sync_type == 'postal_code':
                if not self.postal_code:
                    raise UserError(_("Please enter a postal code"))

                result = self.config_id.sync_areas_by_postal_code(self.postal_code)
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _("✅ Sync Complete"),
                        'message': result['message'],
                        'type': 'success',
                    }
                }

            elif self.sync_type == 'district':
                if not self.district_name:
                    raise UserError(_("Please enter a district name"))

                result = self.config_id.sync_areas_by_district(self.district_name)
                return {
                    'type': 'ir.actions.client',
                    'tag': 'display_notification',
                    'params': {
                        'title': _("✅ Sync Complete"),
                        'message': result['message'],
                        'type': 'success',
                    }
                }

        except Exception as e:
            return {
                'type': 'ir.actions.client',
                'tag': 'display_notification',
                'params': {
                    'title': _("❌ Sync Failed"),
                    'message': f"Failed to sync areas: {str(e)}",
                    'type': 'danger',
                }
            }