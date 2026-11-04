import logging

from odoo import models

from ..core import policy
from ..core.errors import McpDenied, McpToolError
from ..core.tool import mcp_tool
from .mcp_tools_read import COMPANY, IDS, MODEL

_logger = logging.getLogger(__name__)

VALUES = {'type': 'object',
          'description': 'Field values. many2one: an id. many2many and one2many: a list of ids replaces the set.'}
MAX_BATCH = 100


class McpToolsWrite(models.AbstractModel):
    _inherit = 'dotbd.mcp.server'

    def _checked_values(self, model, rule, values):
        if not isinstance(values, dict) or not values:
            raise McpToolError('values must be a non-empty object.')
        out = {}
        for name, value in values.items():
            self._check_field_path(model._name, name, rule)
            if '.' in name:
                raise McpToolError("Invalid field name '%s'." % name)
            field = model._fields[name]
            if not model._has_field_access(field, 'write'):
                raise McpDenied("Field '%s' on %s cannot be changed by this user." % (name, model._name))
            if field.type == 'one2many':
                self._check_one2many_write(field, name)
            if field.type in ('many2many', 'one2many') and isinstance(value, list):
                # Only plain id lists. Raw commands could create or delete records on hidden models.
                if not all(isinstance(item, int) and not isinstance(item, bool) for item in value):
                    raise McpToolError("Field '%s' expects a list of ids." % name)
                value = [(6, 0, value)]
            out[name] = value
        return out

    def _check_one2many_write(self, field, name):
        """Replacing a one2many moves children to another parent, and deletes those whose link is
        ondelete=cascade. So the child model's own rule must allow that, or delete-off means nothing."""
        child = field.comodel_name
        rule = self._rule(child)
        if policy.is_model_read_only(child) or not rule or not rule.allow_write or not self._user_allows(child, 'write'):
            raise McpDenied("Field '%s' changes %s records, which are not writable through MCP." % (name, child))
        inverse = self.env[child]._fields.get(field.inverse_name)
        if getattr(inverse, 'ondelete', None) == 'cascade' and not (rule.allow_unlink and self._user_allows(child, 'unlink')):
            raise McpDenied("Field '%s' can delete %s records, and delete is off for that model." % (name, child))

    def _log_values_on(self):
        return self._param_bool('log_values')

    def _batch(self):
        return min(self._param_int('max_batch', MAX_BATCH), MAX_BATCH)

    @mcp_tool('create_records', 'Create one or more records in one all-or-nothing call. Returns ids and urls.',
              {'type': 'object', 'properties': {
                  'model': MODEL,
                  'records': {'type': 'array', 'items': VALUES, 'description': 'One object of field values per record.'},
                  'company_id': COMPANY,
              }, 'required': ['model', 'records'], 'additionalProperties': False})
    def tool_create_records(self, model, records, company_id=None):
        target, rule = self._gate(model, 'create', company_id)
        if not records or len(records) > self._batch():
            raise McpToolError('records must hold between 1 and %d items.' % self._batch())
        vals_list = [self._checked_values(target, rule, values) for values in records]
        created = target.create(vals_list)
        audit = {'record_ids': created.ids, 'count': len(created)}
        if self._log_values_on():
            audit['new_values'] = [self._masked_values(values) for values in records]
        self._audit(**audit)
        return {'created': [{'id': rec.id, 'display_name': rec.display_name, 'url': self._record_url(model, rec.id)}
                            for rec in created]}

    @mcp_tool('update_records', 'Write the same values on one or more records.',
              {'type': 'object', 'properties': {'model': MODEL, 'ids': IDS, 'values': VALUES, 'company_id': COMPANY},
               'required': ['model', 'ids', 'values'], 'additionalProperties': False}, destructive=True)
    def tool_update_records(self, model, ids, values, company_id=None):
        target, rule = self._gate(model, 'write', company_id)
        ids = self._checked_ids(ids, self._batch())
        vals = self._checked_values(target, rule, values)
        records = target.browse(ids).exists()
        if len(records) != len(set(ids)):
            raise McpToolError('Some record ids do not exist.')
        audit = {'record_ids': records.ids, 'count': len(records)}
        if self._log_values_on():
            names = [name for name, field in ((n, target._fields[n]) for n in vals) if field.type != 'binary']
            audit['old_values'] = [self._masked_values(row) for row in records.read(names)]
            audit['new_values'] = self._masked_values(values)
        records.write(vals)
        self._audit(**audit)
        return {'updated': len(records)}

    @mcp_tool('delete_records', 'Delete records. This cannot be undone. Ask the user first.',
              {'type': 'object', 'properties': {'model': MODEL, 'ids': IDS, 'company_id': COMPANY},
               'required': ['model', 'ids'], 'additionalProperties': False}, destructive=True)
    def tool_delete_records(self, model, ids, company_id=None):
        target, _rule = self._gate(model, 'unlink', company_id)
        ids = self._checked_ids(ids, self._batch())
        records = target.browse(ids).exists()
        audit = {'record_ids': records.ids, 'count': len(records)}
        if self._log_values_on():
            audit['old_values'] = [{'id': rec.id, 'display_name': rec.display_name} for rec in records]
        records.unlink()
        self._audit(**audit)
        return {'deleted': audit['count']}

    @mcp_tool('call_method', 'Run a business action an administrator allowed, such as action_confirm. See list_models.',
              {'type': 'object', 'properties': {
                  'model': MODEL, 'method': {'type': 'string'}, 'ids': IDS,
                  'args': {'type': 'array'}, 'kwargs': {'type': 'object'}, 'company_id': COMPANY,
              }, 'required': ['model', 'method'], 'additionalProperties': False}, destructive=True)
    def tool_call_method(self, model, method, ids=None, args=None, kwargs=None, company_id=None):
        target, rule = self._gate(model, 'method', company_id)
        if method not in rule._method_list() or not self.env['dotbd.mcp.model']._is_business_method(model, method):
            raise McpDenied("Method '%s' is not allowed on '%s'." % (method, model))
        method_kwargs = dict(kwargs or {})
        if 'context' in method_kwargs:
            raise McpDenied("'context' cannot be passed to a method.")
        records = target.browse(self._checked_ids(ids, self._batch())) if ids else target
        result = getattr(records, method)(*(args or []), **method_kwargs)
        self._audit(record_ids=records.ids, count=len(records), method=method)
        if isinstance(result, models.BaseModel):
            result = {'model': result._name, 'ids': result.ids}
        elif isinstance(result, dict) and result.get('type', '').startswith('ir.actions'):
            result = {'note': 'The method wants to open a screen in Odoo, which is not available here.',
                      'action_name': result.get('name')}
        return {'result': result}
