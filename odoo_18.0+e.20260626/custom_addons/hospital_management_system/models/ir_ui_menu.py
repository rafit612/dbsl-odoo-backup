# -*- coding: utf-8 -*-

from odoo import models, api

class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    @api.model
    def load_menus(self, debug=False):
        """Override to filter hidden menus for current user"""
        result = super(IrUiMenu, self).load_menus(debug)

        # Get hidden menu IDs for current user
        menu_visibility = self.env['menu.visibility']
        hidden_menu_ids = menu_visibility.get_user_hidden_menus()

        if hidden_menu_ids:
            # Simply remove hidden menus from the result
            for menu_key in list(result.keys()):
                # Handle both string and integer keys
                menu_id = None
                if isinstance(menu_key, str) and menu_key.isdigit():
                    menu_id = int(menu_key)
                elif isinstance(menu_key, int):
                    menu_id = menu_key

                # Remove if this menu should be hidden
                if menu_id and menu_id in hidden_menu_ids:
                    del result[menu_key]
                    continue

                # Also remove from children lists
                if isinstance(result[menu_key], dict) and 'children' in result[menu_key]:
                    result[menu_key]['children'] = [
                        child_id for child_id in result[menu_key]['children']
                        if child_id not in hidden_menu_ids
                    ]

        return result

    def _filter_hidden_menus(self, menu_data, hidden_menu_ids):
        """Recursively filter hidden menus from menu data structure"""
        if not menu_data or not hidden_menu_ids:
            return

        # Filter root menus
        if isinstance(menu_data, dict):
            # Handle menu tree structure
            for menu_id in list(menu_data.keys()):
                # Skip non-numeric keys like 'root'
                if not str(menu_id).isdigit():
                    continue

                try:
                    numeric_menu_id = int(menu_id)
                    if numeric_menu_id in hidden_menu_ids:
                        del menu_data[menu_id]
                    else:
                        # Check children recursively
                        menu_item = menu_data[menu_id]
                        if isinstance(menu_item, dict) and 'children' in menu_item:
                            menu_item['children'] = [
                                child_id for child_id in menu_item['children']
                                if child_id not in hidden_menu_ids
                            ]
                            # Recursively filter children
                            for child_id in menu_item['children']:
                                if str(child_id) in menu_data:
                                    self._filter_hidden_menus({str(child_id): menu_data[str(child_id)]}, hidden_menu_ids)
                except (ValueError, TypeError):
                    # Skip any keys that can't be converted to int
                    continue

    @api.model
    def search_read(self, domain=None, fields=None, offset=0, limit=None, order=None):
        """Override search_read to filter hidden menus"""
        result = super(IrUiMenu, self).search_read(domain, fields, offset, limit, order)

        # TODO: Server-side filtering disabled due to structure issues
        # Relying on client-side hiding instead
        # Get hidden menu IDs for current user
        # menu_visibility = self.env['menu.visibility']
        # hidden_menu_ids = menu_visibility.get_user_hidden_menus()

        # if hidden_menu_ids:
        #     # Filter out hidden menus
        #     result = [menu for menu in result if menu['id'] not in hidden_menu_ids]

        return result