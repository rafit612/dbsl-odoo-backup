from odoo import models


class ResGroups(models.Model):
    _inherit = 'res.groups'

    def _get_light_group_xmlids(self):
        # Without this, giving someone MCP User would turn a light user into a regular one, with regular rights.
        # It adds no rights, so it is safe at the light level. MCP Administrator stays a regular group.
        return (*super()._get_light_group_xmlids(), 'dotbd_mcp_server.group_mcp_user')
