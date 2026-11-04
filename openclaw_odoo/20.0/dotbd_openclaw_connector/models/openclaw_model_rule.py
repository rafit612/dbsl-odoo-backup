from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.safe_eval import safe_eval


class OpenclawModelRule(models.Model):
    _name = 'openclaw.model.rule'
    _description = 'OpenClaw Model Rule'
    _order = 'connection_id, model'

    connection_id = fields.Many2one('openclaw.connection', required=True, ondelete='cascade', index=True)
    model_id = fields.Many2one('ir.model', string='Model', required=True, ondelete='cascade')
    model = fields.Char(related='model_id.model', string='Model Name', store=True, index=True)
    perm_read = fields.Boolean(string='Read', default=True)
    perm_create = fields.Boolean(string='Create')
    perm_write = fields.Boolean(string='Write')
    perm_unlink = fields.Boolean(string='Delete')
    domain = fields.Char(
        string='Only Records Matching', default='[]',
        help="Added to every search on this model, e.g. [('state', '!=', 'cancel')]")
    hidden_field_ids = fields.Many2many(
        'ir.model.fields', 'openclaw_rule_hidden_field_rel', 'rule_id', 'field_id',
        string='Hidden Fields', domain="[('model_id', '=', model_id)]",
        help="Never shown to OpenClaw and cannot be searched on or written.")
    readonly_field_ids = fields.Many2many(
        'ir.model.fields', 'openclaw_rule_readonly_field_rel', 'rule_id', 'field_id',
        string='Read-only Fields', domain="[('model_id', '=', model_id)]",
        help="Shown, but OpenClaw cannot change them.")
    allowed_methods = fields.Char(
        string='Allowed Buttons',
        help="Comma separated method names OpenClaw may call, e.g. action_confirm, action_cancel. "
             "Empty: any public action_* / button_* method.")
    max_records = fields.Integer(help="Overrides the connection limit for this model. 0: use the connection's.")
    approve_create = fields.Boolean(string='Approve Creates')
    approve_write = fields.Boolean(string='Approve Writes')
    approve_unlink = fields.Boolean(string='Approve Deletes')
    approve_action = fields.Boolean(string='Approve Buttons')

    _model_uniq = models.Constraint('unique(connection_id, model_id)',
                                    'Each model can have only one rule per connection.')

    @api.constrains('domain')
    def _check_domain(self):
        for rule in self:
            try:
                value = safe_eval(rule.domain or '[]')
            except Exception as e:
                raise ValidationError(_("Invalid domain on %(model)s: %(err)s", model=rule.model, err=e))
            if not isinstance(value, (list, tuple)):
                raise ValidationError(_("The domain on %s must be a list.", rule.model))

    def _domain(self):
        self.ensure_one()
        return list(safe_eval(self.domain or '[]'))

    def _method_list(self):
        self.ensure_one()
        return [m.strip() for m in (self.allowed_methods or '').split(',') if m.strip()]
