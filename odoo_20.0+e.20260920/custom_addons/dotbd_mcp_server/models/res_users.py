from odoo import _, fields, models
from odoo.addons.base.models.res_users import check_identity


class ResUsersApikeysDescription(models.TransientModel):
    _inherit = 'res.users.apikeys.description'

    mcp_key = fields.Boolean(string='MCP Key')

    @check_identity
    def make_key(self):
        if not self.mcp_key:
            return super().make_key()
        # Same steps as core, with the mcp scope: this key is refused on Odoo's external API.
        key = self._make_mcp_key()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'res.users.apikeys.show',
            'name': _('MCP Key Ready'),
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'default_key': key},
        }

    def _make_mcp_key(self):
        self.check_access_make_key()
        description = self.sudo()
        key = self.env['res.users.apikeys']._generate('mcp', description.name, self.expiration_date)
        description.unlink()
        return key


class ResUsers(models.Model):
    _inherit = 'res.users'

    mcp_token_ids = fields.One2many(
        'dotbd.mcp.oauth.token', 'user_id', string='Connected AI Clients', domain=[('revoked', '=', False)])

    def write(self, vals):
        result = super().write(vals)
        if vals.get('password'):
            # sudo: a user changing their own password cannot write the token table.
            # A stolen connection must not outlive the password change meant to end it.
            self.env['dotbd.mcp.oauth.token'].sudo().search([('user_id', 'in', self.ids), ('revoked', '=', False)]).write({'revoked': True})
        return result

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + ['mcp_token_ids']

    def action_mcp_generate_key(self):
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'res.users.apikeys.description',
            'name': _('New MCP Key'),
            'target': 'new',
            'views': [(False, 'form')],
            'context': {'default_mcp_key': True, 'default_name': _('AI client (MCP)')},
        }
