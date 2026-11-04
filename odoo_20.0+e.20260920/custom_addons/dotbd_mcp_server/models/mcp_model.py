from odoo import _, api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.service.model import get_public_method

from ..core import policy


class McpModel(models.Model):
    """One model an administrator exposes to AI clients. No row means no access."""
    _name = 'dotbd.mcp.model'
    _description = 'MCP Exposed Model'
    _order = 'model_name'
    _rec_name = 'model_id'

    model_id = fields.Many2one('ir.model', string='Model', required=True, ondelete='cascade', index=True)
    model_name = fields.Char(related='model_id.model', string='Technical Name', store=True, index=True)
    active = fields.Boolean(default=True)
    allow_read = fields.Boolean(string='Read', default=True)
    allow_create = fields.Boolean(string='Create', default=False)
    allow_write = fields.Boolean(string='Update', default=False)
    allow_unlink = fields.Boolean(
        string='Delete', default=False,
        help="Deletes run immediately and cannot be undone. Enable only when you accept that risk.")
    allow_method = fields.Boolean(string='Call Methods', default=False)
    allowed_methods = fields.Char(
        help="Comma-separated business methods the AI may call, such as action_confirm. "
             "Private methods and generic ORM methods are always refused.")
    field_mode = fields.Selection([
        ('all', 'All fields except sensitive ones'),
        ('deny', 'All fields except the listed ones'),
        ('allow', 'Only the listed fields'),
    ], default='all', required=True)
    field_ids = fields.Many2many(
        'ir.model.fields', 'dotbd_mcp_model_field_rel', 'mcp_model_id', 'field_id', string='Listed Fields',
        domain="[('model_id', '=', model_id)]")
    description = fields.Text(help="Shown to the AI so it knows what this model is for.")
    max_limit = fields.Integer(string='Max Records per Call', default=80, required=True)

    _model_uniq = models.Constraint('unique(model_id)', 'This model is already exposed.')
    _max_limit_positive = models.Constraint('check(max_limit > 0)', 'Max records per call must be at least 1.')

    @api.constrains('model_id', 'allow_create', 'allow_write', 'allow_unlink', 'allow_method')
    def _check_model(self):
        for rec in self:
            if policy.is_model_read_only(rec.model_name) and (rec.allow_create or rec.allow_write or rec.allow_unlink or rec.allow_method):
                raise ValidationError(_("'%s' can only be read through MCP.", rec.model_name))
            if self.env['dotbd.mcp.server']._model_blocked(rec.model_name):
                raise ValidationError(_("'%s' can never be exposed through MCP.", rec.model_name))
            model = self.env.get(rec.model_name)
            if model is None or model._abstract or model._transient:
                raise ValidationError(_("'%s' cannot be exposed because it holds no real records.", rec.model_name))

    @api.constrains('allowed_methods', 'model_id')
    def _check_methods(self):
        for rec in self:
            for name in rec._method_list():
                if not self._is_business_method(rec.model_name, name):
                    raise ValidationError(_(
                        "'%(method)s' is not a public business method of %(model)s.",
                        method=name, model=rec.model_name))

    @api.model
    def _is_business_method(self, model_name, method):
        """False for private names, web_* calls, anything every model inherits and whatever Odoo closes to its API."""
        if not method or method.startswith('_') or method.startswith('web_'):
            return False
        Model = self.env.get(model_name)
        if Model is None or hasattr(models.BaseModel, method) or hasattr(self.env['base'], method) or method in Model._fields:
            return False
        try:
            # Odoo's own test for what its external API may call, including @api.private methods.
            get_public_method(Model, method)
        except (AccessError, AttributeError):
            return False
        return True

    def _method_list(self):
        self.ensure_one()
        return [name.strip() for name in (self.allowed_methods or '').split(',') if name.strip()]

    def _listed_field_names(self):
        self.ensure_one()
        return set(self.field_ids.mapped('name'))

    def field_visible(self, name):
        """Whether the MCP rules let the AI see this field."""
        self.ensure_one()
        if self.field_mode == 'allow':
            return name in ('id', 'display_name') or name in self._listed_field_names()
        if policy.is_sensitive_field(name):
            return False
        return self.field_mode == 'all' or name not in self._listed_field_names()
