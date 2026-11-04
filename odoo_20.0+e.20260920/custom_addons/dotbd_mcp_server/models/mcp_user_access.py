from odoo import _, api, fields, models
from odoo.exceptions import UserError

LEVELS = [
    ('none', 'No Access'),
    ('read', 'Read'),
    ('write', 'Read, Create, Update'),
    ('full', 'Read, Create, Update, Delete'),
]


class McpUserModule(models.Model):
    """One person's AI access level for one module. It can only narrow what Odoo and the MCP rules allow."""
    _name = 'dotbd.mcp.user.module'
    _description = 'MCP Access per User and Module'
    _order = 'module_label, id'

    user_id = fields.Many2one('res.users', required=True, ondelete='cascade', index=True)
    module_id = fields.Many2one('ir.module.module', required=True, ondelete='cascade', readonly=True)
    module_name = fields.Char(related='module_id.name', store=True, index=True)
    module_label = fields.Char(string='Module', related='module_id.shortdesc', store=True)
    level = fields.Selection(LEVELS, string='AI Access', required=True, default='none')
    model_names = fields.Char(string='Models', compute='_compute_model_names')

    _user_module_uniq = models.Constraint('unique(user_id, module_id)', 'One access level per user and module.')

    def _compute_model_names(self):
        owners = self.env['res.users']._mcp_models_by_module()
        for line in self:
            names = owners.get(line.module_name, [])
            line.model_names = ', '.join(names[:6]) + (' (+%d)' % (len(names) - 6) if len(names) > 6 else '')


class ResUsers(models.Model):
    _inherit = 'res.users'

    mcp_access_mode = fields.Selection(
        [('allowed', 'Allowed'), ('restricted', 'Restricted by module'), ('blocked', 'Blocked')],
        string='AI Access', default='allowed', required=True, groups='dotbd_mcp_server.group_mcp_admin',
        help="Allowed: Odoo rights and MCP rules decide. Restricted: also limited by the table below. Blocked: no AI access at all.")
    mcp_default_level = fields.Selection(
        LEVELS, string='Other and Future Modules', default='none', required=True, groups='dotbd_mcp_server.group_mcp_admin',
        help='Applies to any module not listed below, including modules installed later.')
    mcp_module_line_ids = fields.One2many(
        'dotbd.mcp.user.module', 'user_id', string='Modules', groups='dotbd_mcp_server.group_mcp_admin')
    mcp_blocked_model_ids = fields.Many2many(
        'ir.model', 'dotbd_mcp_user_blocked_model_rel', 'user_id', 'model_id', string='Blocked Odoo Models',
        groups='dotbd_mcp_server.group_mcp_admin', domain=[('transient', '=', False)],
        help='This person can never reach these through AI, whatever the level above says.')
    mcp_blocked_client_ids = fields.Many2many(
        'dotbd.mcp.oauth.client', 'dotbd_mcp_user_blocked_client_rel', 'user_id', 'client_id', string='Blocked AI Apps',
        groups='dotbd_mcp_server.group_mcp_admin',
        help='This person cannot connect through these apps. Apps appear here after someone has connected with them once.')
    mcp_allowed_client_ids = fields.Many2many(
        'dotbd.mcp.oauth.client', 'dotbd_mcp_user_allowed_client_rel', 'user_id', 'client_id', string='Only These AI Apps',
        groups='dotbd_mcp_server.group_mcp_admin',
        help='If filled, this person can connect through these apps only. Stronger than blocking, '
             'because anyone can register a new app under another name while registration is on.')
    mcp_allow_api_keys = fields.Boolean(
        string='Allow API Keys', default=True, groups='dotbd_mcp_server.group_mcp_admin',
        help='A key does not say which app uses it. Turn this off, or blocking an app can be avoided with a key.')

    # ------------------------------------------------------------------ the checks
    def _mcp_level(self, model_name):
        """This user's AI level for a model. Administrators' settings only ever lower it."""
        self.ensure_one()
        user = self.sudo()  # sudo: users cannot read their own restrictions, and these only narrow access
        if user.mcp_access_mode == 'blocked' or model_name in user.mcp_blocked_model_ids.mapped('model'):
            return 'none'
        if user.mcp_access_mode == 'allowed':
            return 'full'
        module = getattr(type(self.env[model_name]), '_original_module', None)
        line = user.mcp_module_line_ids.filtered(lambda rec: rec.module_name == module)
        return line[0].level if line else user.mcp_default_level

    def _mcp_client_allowed(self, client):
        """``client`` is the OAuth client, or empty for an API key."""
        self.ensure_one()
        user = self.sudo()  # sudo: same as above
        if not client:
            return user.mcp_allow_api_keys
        return client not in user.mcp_blocked_client_ids and (not user.mcp_allowed_client_ids or client in user.mcp_allowed_client_ids)

    # ------------------------------------------------------------------ the module table
    @api.model
    def _mcp_models_by_module(self):
        """{module: [models it created]}, read from the running registry, so new modules appear by themselves."""
        owners = {}
        for name in sorted(self.env.registry):
            model = self.env[name]
            module = getattr(type(model), '_original_module', None)
            if module and not model._abstract and not model._transient and not self.env['dotbd.mcp.server']._model_blocked(name):
                owners.setdefault(module, []).append(name)
        return owners

    def _mcp_sync_modules(self):
        """Give each restricted user one row per installed module. Existing choices stay as they are."""
        owners = self._mcp_models_by_module()
        modules = self.env['ir.module.module'].sudo().search([('name', 'in', list(owners)), ('state', '=', 'installed')])
        Line = self.env['dotbd.mcp.user.module'].sudo()  # sudo: also runs from the cron and from an admin's save
        for user in self.sudo().filtered(lambda rec: rec.mcp_access_mode == 'restricted'):
            lines = user.mcp_module_line_ids
            (lines - lines.filtered(lambda rec: rec.module_id in modules)).unlink()
            missing = modules - lines.module_id
            Line.create([{'user_id': user.id, 'module_id': module.id, 'level': user.mcp_default_level} for module in missing])

    @api.model
    def _cron_mcp_sync_modules(self):
        self.sudo().with_context(active_test=False).search([('mcp_access_mode', '=', 'restricted')])._mcp_sync_modules()

    def action_mcp_refresh_modules(self):
        self._mcp_check_admin()
        self._mcp_sync_modules()
        return True

    def action_mcp_set_all_levels(self):
        """Buttons pass the level in their context, for setting every row at once."""
        self._mcp_check_admin()
        level = self.env.context.get('mcp_level')
        if level not in dict(LEVELS):
            raise UserError(_('Unknown access level.'))
        self._mcp_sync_modules()
        self.mcp_module_line_ids.write({'level': level})
        return True

    def _mcp_check_admin(self):
        if not self.env.user.has_group('dotbd_mcp_server.group_mcp_admin'):
            raise UserError(_('Only an MCP Administrator can change AI access.'))

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        restricted = users.sudo().filtered(lambda rec: rec.mcp_access_mode == 'restricted')
        if restricted:
            restricted._mcp_sync_modules()
        return users

    def write(self, vals):
        result = super().write(vals)
        if vals.get('mcp_access_mode') == 'restricted':
            self._mcp_sync_modules()
        return result
