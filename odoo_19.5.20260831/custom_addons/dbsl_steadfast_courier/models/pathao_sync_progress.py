# -*- coding: utf-8 -*-

from odoo import models, fields, api
import uuid


class PathaoSyncProgress(models.TransientModel):
    _name = 'pathao.sync.progress'
    _description = 'Pathao Sync Progress Tracker'

    name = fields.Char(string='Sync Session', default='Pathao Location Sync')
    session_id = fields.Char(string='Session ID', default=lambda self: str(uuid.uuid4()))

    # Progress tracking
    total_cities = fields.Integer(string='Total Cities', default=0)
    processed_cities = fields.Integer(string='Processed Cities', default=0)
    current_city_name = fields.Char(string='Current City')

    total_zones = fields.Integer(string='Total Zones', default=0)
    processed_zones = fields.Integer(string='Processed Zones', default=0)
    current_zone_name = fields.Char(string='Current Zone')

    total_areas = fields.Integer(string='Total Areas', default=0)
    processed_areas = fields.Integer(string='Processed Areas', default=0)

    # Status and messages
    status = fields.Selection([
        ('starting', 'Starting...'),
        ('cities', 'Syncing Cities'),
        ('zones', 'Syncing Zones'),
        ('areas', 'Syncing Areas'),
        ('completed', 'Completed'),
        ('error', 'Error')
    ], string='Status', default='starting')

    current_message = fields.Text(string='Current Message')
    error_message = fields.Text(string='Error Message')

    # Statistics
    failed_zones = fields.Integer(string='Failed Zones', default=0)
    failed_areas = fields.Integer(string='Failed Areas', default=0)

    # Completion tracking
    is_completed = fields.Boolean(string='Completed', default=False)
    completion_message = fields.Text(string='Completion Message')

    def update_progress(self, **kwargs):
        """Update progress with given parameters"""
        self.write(kwargs)

    def get_progress_percentage(self):
        """Calculate overall progress percentage"""
        if self.status == 'starting':
            return 0
        elif self.status == 'cities':
            return min(10, (self.processed_cities / max(self.total_cities, 1)) * 10)
        elif self.status == 'zones':
            return 10 + min(40, (self.processed_zones / max(self.total_zones, 1)) * 40)
        elif self.status == 'areas':
            return 50 + min(40, (self.processed_areas / max(self.total_areas, 1)) * 40)
        elif self.status == 'completed':
            return 100
        else:
            return 0

    @api.model
    def get_progress_data(self, session_id):
        """Get progress data for a specific session"""
        progress = self.search([('session_id', '=', session_id)], limit=1)
        if progress:
            return {
                'status': progress.status,
                'current_message': progress.current_message,
                'total_cities': progress.total_cities,
                'processed_cities': progress.processed_cities,
                'current_city_name': progress.current_city_name,
                'total_zones': progress.total_zones,
                'processed_zones': progress.processed_zones,
                'current_zone_name': progress.current_zone_name,
                'total_areas': progress.total_areas,
                'processed_areas': progress.processed_areas,
                'failed_zones': progress.failed_zones,
                'failed_areas': progress.failed_areas,
                'percentage': progress.get_progress_percentage(),
                'is_completed': progress.is_completed,
                'completion_message': progress.completion_message,
                'error_message': progress.error_message,
            }
        return {}