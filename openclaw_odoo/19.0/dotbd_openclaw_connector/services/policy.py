"""Restriction layer applied on top of Odoo's own access rights.

Every check here only *narrows* what the run-as user may do: the ORM calls made by
the tools still run as that user, so access rights and record rules always apply.
"""
import re

try:  # Odoo 19+
    from odoo.fields import Domain

    def _and(domains):
        return Domain.AND(domains)
except ImportError:  # Odoo 18
    from odoo.osv import expression

    def _and(domains):
        return expression.AND(domains)

# Never reachable through OpenClaw, whatever the connection says.
BLOCKED_MODELS = {
    'res.users.apikeys', 'res.users.apikeys.description', 'res.users.apikeys.show',
    'res.users.identitycheck', 'change.password.wizard', 'change.password.user', 'change.password.own',
    'ir.config_parameter', 'ir.cron', 'ir.cron.trigger', 'ir.cron.progress',
    'ir.model.access', 'ir.rule', 'ir.access',
    'ir.actions.server', 'ir.actions.actions', 'ir.actions.act_window', 'ir.actions.client',
    'ir.actions.act_url', 'ir.actions.report',
    'ir.module.module', 'ir.module.module.dependency', 'ir.module.module.exclusion',
    'base.module.update', 'base.module.upgrade', 'base.module.uninstall',
    'base.automation', 'ir.model', 'ir.model.fields', 'ir.model.fields.selection',
    'ir.model.constraint', 'ir.model.relation', 'ir.model.data',
    'ir.ui.view', 'ir.ui.menu', 'ir.mail_server', 'fetchmail.server', 'ir.logging',
    'res.users.log', 'res.device', 'res.device.log', 'auth_totp.device', 'ir.profile',
    'ir.asset', 'ir.http', 'ir.qweb', 'bus.bus', 'bus.presence',
    'res.config', 'res.config.settings', 'res.config.installer', 'res.users.settings',
    'base.language.install', 'base.import.module', 'reset.view.arch.wizard',
}
BLOCKED_PREFIXES = ('openclaw.',)
# Readable at most: changing them would change security or the system itself.
READONLY_MODELS = {'res.users', 'res.groups', 'res.groups.privilege', 'res.company'}
READONLY_PREFIXES = ('ir.', 'base.', 'bus.', 'res.users.')

SENSITIVE_RE = re.compile(
    r'(password|passwd|secret|token|api_?key|private_?key|totp|credential|access_key|'
    r'signup_|oauth_|_hash$|^pin$)', re.I)
MAGIC_FIELDS = {'id', 'create_uid', 'create_date', 'write_uid', 'write_date', '__last_update', 'display_name'}
DEFAULT_FIELDS = ['display_name', 'name', 'state', 'partner_id', 'date', 'date_order', 'amount_total',
                  'user_id', 'company_id', 'active']
ORDER_RE = re.compile(r'^\s*([a-zA-Z0-9_]+(\.[a-zA-Z0-9_]+)?)(\s+(asc|desc))?(\s+nulls\s+(first|last))?\s*$', re.I)
METHOD_RE = re.compile(r'^(action|button)_[a-z0-9_]+$')
FORBIDDEN_METHODS = {
    'create', 'write', 'unlink', 'copy', 'browse', 'search', 'read', 'sudo', 'with_user', 'with_env',
    'with_context', 'with_company', 'export_data', 'load', 'invalidate_recordset', 'init', 'flush_model',
}

OPS = ('read', 'create', 'write', 'unlink')


class PolicyDenied(Exception):
    pass


class ApprovalRequired(Exception):
    pass


class Policy:
    def __init__(self, connection, env, approved=False):
        self.conn = connection.sudo()
        self.env = env
        self.approved = approved

    # --- models -------------------------------------------------------------
    def model_blocked(self, model_name):
        return model_name in BLOCKED_MODELS or model_name.startswith(BLOCKED_PREFIXES)

    def model(self, model_name, op='read'):
        """Return the model (run-as env) after checking OpenClaw rules and ACL for op."""
        if not isinstance(model_name, str) or model_name not in self.env:
            raise PolicyDenied(f"Unknown model: {model_name}")
        if self.model_blocked(model_name):
            raise PolicyDenied(f"Model {model_name} is never available to OpenClaw.")
        Model = self.env[model_name]
        if Model._abstract:
            raise PolicyDenied(f"{model_name} is an abstract model.")
        is_custom = self.is_custom(model_name)
        level = self.conn.custom_module_access if is_custom else self.conn.mode
        if level == 'none':
            raise PolicyDenied(f"{model_name} belongs to a custom module and this connection "
                               f"has no access to custom modules.")
        if op != 'read':
            if model_name in READONLY_MODELS or model_name.startswith(READONLY_PREFIXES):
                raise PolicyDenied(f"{model_name} is read-only for OpenClaw.")
            what = "custom modules" if is_custom else "this connection"
            if level == 'read':
                raise PolicyDenied(f"Read-only access for {what}.")
            if op == 'unlink' and level != 'full':
                raise PolicyDenied(f"Deleting is not allowed for {what}.")
        rule = self.conn._rule_for(model_name)
        if rule:
            if not rule[f"perm_{op}"]:
                raise PolicyDenied(f"The connection rule for {model_name} does not allow {op}.")
        elif self.conn.model_policy == 'listed' and not is_custom:
            raise PolicyDenied(f"{model_name} is not in this connection's model list.")
        if not Model.has_access(op):
            raise PolicyDenied(f"User {self.env.user.login} has no {op} access on {model_name}.")
        return Model

    def is_custom(self, model_name):
        return model_name in self.conn._custom_model_names()

    def allowed_model_names(self):
        names = []
        for name in sorted(self.env.registry.models):
            Model = self.env[name]
            if Model._abstract or self.model_blocked(name):
                continue
            if self.conn.model_policy == 'listed' and not self.conn._rule_for(name) and not self.is_custom(name):
                continue
            try:
                self.model(name, 'read')
            except PolicyDenied:
                continue
            names.append(name)
        return names

    # --- fields -------------------------------------------------------------
    def _rule_sets(self, model_name):
        rule = self.conn._rule_for(model_name)
        if not rule:
            return set(), set()
        return set(rule.hidden_field_ids.mapped('name')), set(rule.readonly_field_ids.mapped('name'))

    def field_hidden(self, Model, fname):
        field = Model._fields.get(fname)
        if field is None:
            return True
        if SENSITIVE_RE.search(fname):
            return True
        if field.groups and not Model.env.user.has_groups(field.groups):
            return True
        hidden, _ro = self._rule_sets(Model._name)
        return fname in hidden

    def visible_fields(self, Model):
        return [f for f in Model._fields if not self.field_hidden(Model, f)]

    def read_fields(self, Model, requested):
        """Validate requested fields; returns (fields, refused)."""
        if not requested:
            requested = [f for f in DEFAULT_FIELDS if f in Model._fields]
        if not isinstance(requested, (list, tuple)):
            raise PolicyDenied("fields must be a list of field names")
        ok, refused = [], []
        for f in requested:
            if isinstance(f, str) and not self.field_hidden(Model, f):
                ok.append(f)
            else:
                refused.append(f)
        return ok or ['display_name'], refused

    def check_vals(self, Model, vals, op):
        if not isinstance(vals, dict) or not vals:
            raise PolicyDenied("values must be a non-empty object")
        _hidden, readonly = self._rule_sets(Model._name)
        for fname, value in vals.items():
            field = Model._fields.get(fname)
            if field is None:
                raise PolicyDenied(f"{Model._name} has no field {fname}")
            if fname in MAGIC_FIELDS or self.field_hidden(Model, fname) or fname in readonly:
                raise PolicyDenied(f"Field {fname} of {Model._name} cannot be set by OpenClaw.")
            if field.type in ('one2many', 'many2many') and isinstance(value, (list, tuple)):
                self._check_commands(field, value)

    def _check_commands(self, field, commands):
        Comodel = self.env[field.comodel_name]
        for cmd in commands:
            if isinstance(cmd, int):
                continue  # plain list of ids for a many2many
            if not isinstance(cmd, (list, tuple)) or not cmd:
                raise PolicyDenied(f"Invalid command for field {field.name}")
            code = cmd[0]
            if code == 0:
                self.model(Comodel._name, 'create')
                self.check_vals(Comodel, cmd[2], 'create')
            elif code == 1:
                self.model(Comodel._name, 'write')
                self.check_vals(Comodel, cmd[2], 'write')
            elif code == 2:
                self.model(Comodel._name, 'unlink')
            elif code not in (3, 4, 5, 6):
                raise PolicyDenied(f"Invalid command {code} for field {field.name}")

    # --- domains / order / limits -------------------------------------------
    def domain(self, Model, user_domain):
        user_domain = list(user_domain or [])
        self._check_domain(Model, user_domain)
        rule = self.conn._rule_for(Model._name)
        extra = rule._domain() if rule else []
        return _and([user_domain, extra]) if extra else user_domain

    def _check_domain(self, Model, domain):
        if not isinstance(domain, (list, tuple)):
            raise PolicyDenied("domain must be a list")
        for leaf in domain:
            if isinstance(leaf, str):
                if leaf not in ('&', '|', '!'):
                    raise PolicyDenied(f"Invalid domain operator {leaf!r}")
                continue
            if not isinstance(leaf, (list, tuple)) or len(leaf) != 3:
                raise PolicyDenied(f"Invalid domain leaf {leaf!r}")
            path, op, value = leaf
            if not isinstance(path, str):
                raise PolicyDenied(f"Invalid domain leaf {leaf!r}")
            target = self._check_path(Model, path)
            if isinstance(op, str) and op.lower() in ('any', 'not any') and target is not None:
                self._check_domain(target, value)

    def _check_path(self, Model, path):
        """Each step of a dotted path must be a visible field. Returns the last comodel."""
        current = Model
        for part in path.split('.'):
            if part == 'id':
                return None
            if current is None or self.field_hidden(current, part):
                raise PolicyDenied(f"Field {path} cannot be used by OpenClaw.")
            field = current._fields[part]
            current = self.env[field.comodel_name] if field.relational else None
            if current is not None and self.model_blocked(current._name):
                raise PolicyDenied(f"Field {path} leads to a blocked model.")
        return current

    def order(self, Model, order):
        if not order:
            return None
        parts = str(order).split(',')
        for part in parts:
            m = ORDER_RE.match(part)
            if not m:
                raise PolicyDenied(f"Invalid order: {order}")
            self._check_path(Model, m.group(1))
        return ', '.join(p.strip() for p in parts)

    def limit(self, Model, requested):
        rule = self.conn._rule_for(Model._name)
        cap = (rule.max_records if rule and rule.max_records else 0) or self.conn.max_records
        try:
            requested = int(requested or cap)
        except (TypeError, ValueError):
            raise PolicyDenied("limit must be a number")
        return max(1, min(requested, cap))

    # --- methods ------------------------------------------------------------
    def check_method(self, Model, method):
        if not isinstance(method, str) or method.startswith('_') or method in FORBIDDEN_METHODS:
            raise PolicyDenied(f"Method {method!r} cannot be called by OpenClaw.")
        rule = self.conn._rule_for(Model._name)
        allowed = rule._method_list() if rule else []
        if allowed:
            if method not in allowed:
                raise PolicyDenied(f"{method} is not in the allowed buttons of {Model._name}.")
        elif not METHOD_RE.match(method):
            raise PolicyDenied(f"Only action_* / button_* methods can be called on {Model._name}.")
        func = getattr(type(Model), method, None)
        if not callable(func):
            raise PolicyDenied(f"{Model._name} has no method {method}")

    # --- approvals ----------------------------------------------------------
    def require_approval(self, op, Model, count=1):
        if self.approved:
            return
        conn = self.conn
        rule = conn._rule_for(Model._name)
        reasons = []
        if op == 'unlink' and (conn.approval_on_unlink or (rule and rule.approve_unlink)):
            reasons.append("deletes need approval")
        if op == 'create' and rule and rule.approve_create:
            reasons.append(f"creating {Model._name} needs approval")
        if op == 'write' and rule and rule.approve_write:
            reasons.append(f"changing {Model._name} needs approval")
        if op == 'action' and (conn.approval_on_action or (rule and rule.approve_action)):
            reasons.append("buttons need approval")
        threshold = conn.approval_bulk_threshold
        if op in ('write', 'unlink') and threshold and count > threshold:
            reasons.append(f"{count} records is above the limit of {threshold}")
        if reasons:
            raise ApprovalRequired('; '.join(reasons))

    # --- output -------------------------------------------------------------
    def mask(self, Model, rows):
        """Drop anything hidden that slipped into a result (e.g. via read of display fields)."""
        for row in rows:
            for key in list(row):
                if key != 'id' and key in Model._fields and self.field_hidden(Model, key):
                    row.pop(key)
        return rows
