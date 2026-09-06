# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.http import request

class MenuVisibility(models.Model):
    _name = 'menu.visibility'
    _description = 'Menu Visibility Control'
    _rec_name = 'menu_id'

    menu_id = fields.Many2one('ir.ui.menu', string='Menu', required=True)
    user_id = fields.Many2one('res.users', string='User', required=True)
    is_hidden = fields.Boolean(string='Hidden', default=False)

    _unique_menu_user = models.Constraint(
        'unique(menu_id, user_id)',
        "Menu visibility setting already exists for this user!",
    )

    @api.model
    def get_hidden_menus(self, user_id=None):
        if not user_id:
            user_id = self.env.user.id

        hidden_menus = self.search([
            ('user_id', '=', user_id),
            ('is_hidden', '=', True)
        ])
        return hidden_menus.mapped('menu_id.id')

    @api.model
    def toggle_menu_visibility(self, menu_id, user_id=None):
        if not user_id:
            user_id = self.env.user.id

        visibility_record = self.search([
            ('menu_id', '=', menu_id),
            ('user_id', '=', user_id)
        ], limit=1)

        if visibility_record:
            visibility_record.is_hidden = not visibility_record.is_hidden
        else:
            self.create({
                'menu_id': menu_id,
                'user_id': user_id,
                'is_hidden': True
            })

        return True

    def _clear_menu_cache(self):
        """Clear menu cache to force reload"""
        # Clear the menu cache for all users affected
        self.env['ir.ui.menu'].clear_caches()

        # Also clear all related caches
        self.env.transaction.invalidate_ormcache()

        # Clear session cache if available
        try:
            if hasattr(request, 'session') and request.session:
                if 'menu_cache' in request.session:
                    del request.session['menu_cache']
        except:
            pass  # Ignore session errors

    @api.model_create_multi
    def create(self, vals_list):
        """Override create to clear cache"""
        if not isinstance(vals_list, list):
            vals_list = [vals_list]
        result = super(MenuVisibility, self).create(vals_list)
        result._clear_menu_cache()
        return result

    def write(self, vals):
        """Override write to clear cache"""
        result = super(MenuVisibility, self).write(vals)
        self._clear_menu_cache()
        return result

    def unlink(self):
        """Override unlink to clear cache"""
        # Clear cache BEFORE deleting the record
        self._clear_menu_cache()
        result = super(MenuVisibility, self).unlink()
        # Clear cache again AFTER deleting to ensure it's cleared
        self.env['ir.ui.menu'].clear_caches()
        return result

    @api.model
    def get_user_hidden_menus(self):
        """Get all hidden menu IDs for current user"""
        hidden_menus = self.search([
            ('user_id', '=', self.env.user.id),
            ('is_hidden', '=', True)
        ])
        hidden_menu_ids = hidden_menus.mapped('menu_id.id')

        # Debug logging
        import logging
        _logger = logging.getLogger(__name__)
        _logger.info(f"User {self.env.user.name} has {len(hidden_menu_ids)} hidden menus: {hidden_menu_ids}")

        return hidden_menu_ids


    @api.model
    def debug_menu_visibility(self):
        """Debug method to check menu visibility settings"""
        all_records = self.search([])
        result = {
            'current_user_id': self.env.user.id,
            'current_user_name': self.env.user.name,
            'total_records': len(all_records),
            'records': []
        }
        for record in all_records:
            result['records'].append({
                'id': record.id,
                'menu_name': record.menu_id.name,
                'menu_id': record.menu_id.id,
                'user_name': record.user_id.name,
                'user_id': record.user_id.id,
                'is_hidden': record.is_hidden
            })
        return result

    def action_refresh_menus(self):
        """Action to manually refresh menu cache"""
        self._clear_menu_cache()
        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    @api.model
    def test_get_hidden_menus(self):
        """Simple test method to verify RPC calls work"""
        return {
            'user_id': self.env.user.id,
            'user_name': self.env.user.name,
            'hidden_menus': self.get_user_hidden_menus(),
            'debug_info': self.debug_menu_visibility()
        }