"""MCP tools. Each tool gets (policy, args) and returns a JSON-serialisable result.

All ORM calls use policy.env, i.e. the run-as user's environment (never sudo), so
Odoo access rights and record rules apply on top of the OpenClaw policy.
"""
import base64
import json

from odoo import fields
from odoo.exceptions import AccessError, UserError

from .policy import PolicyDenied
from .compat import get_param

MAX_TEXT = 4000
MAX_X2MANY = 50
MAX_PDF_BYTES = 5 * 1024 * 1024

READ = {'readOnlyHint': True, 'destructiveHint': False}
CHANGE = {'readOnlyHint': False, 'destructiveHint': False}
DESTROY = {'readOnlyHint': False, 'destructiveHint': True}

_domain_schema = {'type': 'array', 'description': "Odoo domain, e.g. [[\"state\",\"=\",\"sale\"]]",
                  'items': {}}
_ids_schema = {'type': 'array', 'items': {'type': 'integer'}, 'minItems': 1}

TOOLS = {}


def tool(name, description, properties, required=(), annotations=READ, mode='read'):
    def deco(func):
        TOOLS[name] = {
            'func': func,
            'mode': mode,
            'spec': {
                'name': name,
                'description': description,
                'inputSchema': {'type': 'object', 'properties': properties,
                                'required': list(required), 'additionalProperties': False},
                'annotations': annotations,
            },
        }
        return func
    return deco


def _clean(rows):
    for row in rows:
        for key, value in row.items():
            if isinstance(value, str) and len(value) > MAX_TEXT:
                row[key] = value[:MAX_TEXT] + '… [truncated]'
            elif isinstance(value, list) and len(value) > MAX_X2MANY and all(isinstance(v, int) for v in value):
                row[key] = value[:MAX_X2MANY] + [f'… {len(value) - MAX_X2MANY} more']
    return rows


def _read(policy, records, fnames):
    rows = records.with_context(bin_size=True).read(fnames)
    return _clean(policy.mask(records, rows))


def _record_url(record):
    base = get_param(record.env, 'web.base.url', '')
    return f"{base}/odoo/{record._name}/{record.id}"


def _browse(policy, Model, ids, op):
    if not isinstance(ids, (list, tuple)) or not ids or not all(isinstance(i, int) for i in ids):
        raise PolicyDenied("ids must be a non-empty list of integers")
    if len(ids) > policy.conn.max_records:
        raise PolicyDenied(f"At most {policy.conn.max_records} ids per call")
    # restrict to records the connection's extra domain allows, and that exist for this user
    domain = policy.domain(Model, [('id', 'in', list(ids))])
    records = Model.search(domain)
    missing = set(ids) - set(records.ids)
    if missing:
        raise PolicyDenied(f"Records not found or not allowed: {sorted(missing)}")
    records.check_access(op)
    return records


def _note(policy, records, text):
    if policy.conn.post_chatter_note and hasattr(records, 'message_post'):
        for record in records:
            record.message_post(body=text, message_type='comment',
                                subtype_xmlid='mail.mt_note')


# --- discovery -----------------------------------------------------------------

def access_summary(policy):
    """What this connection may do right now: run-as user, groups, connection
    settings and the rights per model (Odoo access rights + connection rules)."""
    env, conn = policy.env, policy.conn
    groups = env.user.all_group_ids
    if 'privilege_id' in groups._fields:  # Odoo 19+: app-level groups only
        groups = groups.filtered('privilege_id')
    models, wizards = {}, 0
    for name in policy.allowed_model_names():
        if env[name]._transient:
            wizards += 1
            continue
        ops = 'r' + ''.join(code for code, op in (('c', 'create'), ('w', 'write'), ('d', 'unlink'))
                            if _allowed(policy, name, op))
        models[name] = ops
    return {
        'database': env.cr.dbname,
        'odoo_url': get_param(env, 'web.base.url'),
        'user': {'id': env.user.id, 'name': env.user.name, 'login': env.user.login},
        'groups': sorted(groups.mapped('full_name')),
        'companies': [{'id': c.id, 'name': c.name} for c in env.companies],
        'connection': {
            'mode': conn.mode,
            'custom_modules': conn.custom_module_access,
            'model_policy': conn.model_policy,
            'max_records_per_call': conn.max_records,
            'calls_per_minute': conn.rate_limit,
            'approval_needed_for': [label for label, on in (
                ('delete', conn.approval_on_unlink),
                (f'changes to more than {conn.approval_bulk_threshold} records', conn.approval_bulk_threshold),
                ('buttons', conn.approval_on_action)) if on],
            'token_expires': fields.Datetime.to_string(conn.token_expiry) if conn.token_expiry else None,
        },
        'models': models,
        'wizards_available': wizards,
        'legend': "models: r=read c=create w=write d=delete",
    }


def access_text(summary, max_models=150):
    """Short plain-text version of access_summary for the MCP instructions."""
    conn = summary['connection']
    changeable = {m: ops for m, ops in summary['models'].items() if ops != 'r'}
    readonly = len(summary['models']) - len(changeable)
    listed = ', '.join(f"{m}[{ops[1:]}]" for m, ops in sorted(changeable.items())[:max_models])
    if len(changeable) > max_models:
        listed += f", ... {len(changeable) - max_models} more (see odoo_whoami)"
    lines = [
        f"YOUR ACCESS RIGHT NOW (database {summary['database']}):",
        f"- You act as {summary['user']['name']} ({summary['user']['login']}), "
        f"companies: {', '.join(c['name'] for c in summary['companies'])}.",
        f"- Groups: {', '.join(summary['groups']) or 'internal user only'}.",
        f"- Connection mode: {conn['mode']}; custom modules: {conn['custom_modules']}; "
        f"at most {conn['max_records_per_call']} records per call, {conn['calls_per_minute']} calls per minute.",
        f"- Needs a manager's approval in Odoo: {', '.join(conn['approval_needed_for']) or 'nothing'}.",
        f"- Can change (c=create w=write d=delete): {listed or 'nothing - read only'}.",
        f"- Read only: {readonly} more models. odoo_whoami returns the full list.",
        "- Anything not listed is refused: do not try.",
    ]
    return '\n'.join(lines)


@tool('odoo_whoami', "Your access in this Odoo: user, groups, companies, connection settings and the "
      "read/create/write/delete rights on every model you can reach. Call this first.", {})
def odoo_whoami(policy, args):
    return access_summary(policy)


@tool('odoo_list_models', "List the Odoo models OpenClaw may read. Optional filter on technical or display name.",
      {'filter': {'type': 'string', 'description': "Part of a name, e.g. 'sale' or 'invoice'"}})
def odoo_list_models(policy, args):
    term = (args.get('filter') or '').lower()
    descriptions = {m.model: m.name for m in policy.env['ir.model'].sudo().search([])}
    result = []
    for name in policy.allowed_model_names():
        label = descriptions.get(name, '')
        if term and term not in name.lower() and term not in (label or '').lower():
            continue
        Model = policy.env[name]
        perms = [op for op in ('create', 'write', 'unlink') if _allowed(policy, name, op)]
        result.append({'model': name, 'name': label, 'transient': Model._transient,
                       'custom_module': policy.is_custom(name), 'can': ['read'] + perms})
    return {'count': len(result), 'models': result[:500]}


def _allowed(policy, name, op):
    try:
        policy.model(name, op)
        return True
    except PolicyDenied:
        return False


@tool('odoo_describe_model', "Fields of a model (type, label, required, selection values, related model). "
      "Use before searching or writing.",
      {'model': {'type': 'string'},
       'fields': {'type': 'array', 'items': {'type': 'string'}, 'description': "Only these fields"}},
      required=['model'])
def odoo_describe_model(policy, args):
    Model = policy.model(args['model'], 'read')
    names = policy.visible_fields(Model)
    if args.get('fields'):
        names = [f for f in args['fields'] if f in names]
    info = Model.fields_get(names, attributes=['string', 'type', 'required', 'readonly', 'relation',
                                               'selection', 'help', 'store'])
    _hidden, readonly = policy._rule_sets(Model._name)
    for fname in readonly:
        if fname in info:
            info[fname]['readonly'] = True
    return {'model': Model._name, 'fields': info, 'methods_hint': "Use odoo_call_button for action_* methods."}


# --- reading -------------------------------------------------------------------

@tool('odoo_search', "Search records and read fields (search_read). Returns at most the connection's limit.",
      {'model': {'type': 'string'}, 'domain': _domain_schema,
       'fields': {'type': 'array', 'items': {'type': 'string'}},
       'order': {'type': 'string', 'description': "e.g. 'date_order desc'"},
       'limit': {'type': 'integer'}, 'offset': {'type': 'integer'}},
      required=['model'])
def odoo_search(policy, args):
    Model = policy.model(args['model'], 'read')
    domain = policy.domain(Model, args.get('domain'))
    fnames, refused = policy.read_fields(Model, args.get('fields'))
    limit = policy.limit(Model, args.get('limit'))
    offset = max(0, int(args.get('offset') or 0))
    records = Model.search(domain, order=policy.order(Model, args.get('order')), limit=limit, offset=offset)
    total = Model.search_count(domain)
    result = {'model': Model._name, 'total': total, 'offset': offset, 'returned': len(records),
              'records': _read(policy, records, fnames)}
    if refused:
        result['refused_fields'] = refused
    return result


@tool('odoo_count', "Count records matching a domain.",
      {'model': {'type': 'string'}, 'domain': _domain_schema}, required=['model'])
def odoo_count(policy, args):
    Model = policy.model(args['model'], 'read')
    return {'model': Model._name, 'count': Model.search_count(policy.domain(Model, args.get('domain')))}


@tool('odoo_read', "Read records by id.",
      {'model': {'type': 'string'}, 'ids': _ids_schema, 'fields': {'type': 'array', 'items': {'type': 'string'}}},
      required=['model', 'ids'])
def odoo_read(policy, args):
    Model = policy.model(args['model'], 'read')
    records = _browse(policy, Model, args['ids'], 'read')
    fnames, refused = policy.read_fields(Model, args.get('fields'))
    rows = _read(policy, records, fnames)
    for row, record in zip(rows, records):
        row['_url'] = _record_url(record)
    result = {'model': Model._name, 'records': rows}
    if refused:
        result['refused_fields'] = refused
    return result


@tool('odoo_group_totals', "Totals grouped by fields, e.g. sales per salesperson per month.",
      {'model': {'type': 'string'}, 'domain': _domain_schema,
       'groupby': {'type': 'array', 'items': {'type': 'string'}, 'description': "e.g. ['user_id', 'date_order:month']"},
       'aggregates': {'type': 'array', 'items': {'type': 'string'},
                      'description': "e.g. ['amount_total:sum', '__count']"},
       'limit': {'type': 'integer'}},
      required=['model', 'groupby'])
def odoo_group_totals(policy, args):
    Model = policy.model(args['model'], 'read')
    domain = policy.domain(Model, args.get('domain'))
    groupby = args.get('groupby') or []
    aggregates = args.get('aggregates') or ['__count']
    if not isinstance(groupby, list) or not isinstance(aggregates, list):
        raise PolicyDenied("groupby and aggregates must be lists")
    for spec in groupby + aggregates:
        fname = str(spec).split(':')[0].split('.')[0]
        if fname != '__count':
            policy._check_path(Model, fname)
    limit = policy.limit(Model, args.get('limit'))
    if hasattr(Model, 'formatted_read_group'):
        groups = Model.formatted_read_group(domain, groupby=groupby, aggregates=aggregates, limit=limit)
    else:  # Odoo 18
        fields_spec = [a for a in aggregates if a != '__count']
        groups = Model.read_group(domain, fields_spec, groupby, limit=limit, lazy=False)
    for group in groups:
        group.pop('__domain', None)
        group.pop('__extra_domain', None)
    return {'model': Model._name, 'groups': json.loads(json.dumps(groups, default=str))}


# --- changing ------------------------------------------------------------------

@tool('odoo_create', "Create one record. Check required fields with odoo_describe_model first.",
      {'model': {'type': 'string'}, 'values': {'type': 'object'}},
      required=['model', 'values'], annotations=CHANGE, mode='write')
def odoo_create(policy, args):
    Model = policy.model(args['model'], 'create')
    policy.check_vals(Model, args['values'], 'create')
    policy.require_approval('create', Model)
    record = Model.create(args['values'])
    _note(policy, record, f"Created through OpenClaw ({policy.conn.name}).")
    return {'model': Model._name, 'id': record.id, 'display_name': record.display_name,
            '_url': _record_url(record)}


@tool('odoo_write', "Change fields on records by id.",
      {'model': {'type': 'string'}, 'ids': _ids_schema, 'values': {'type': 'object'}},
      required=['model', 'ids', 'values'], annotations=CHANGE, mode='write')
def odoo_write(policy, args):
    Model = policy.model(args['model'], 'write')
    vals = args['values']
    policy.check_vals(Model, vals, 'write')
    records = _browse(policy, Model, args['ids'], 'write')
    policy.require_approval('write', Model, len(records))
    simple = [f for f in vals if Model._fields[f].type not in ('one2many', 'many2many', 'binary')]
    before = {r['id']: r for r in records.read(simple)} if simple else {}
    records.write(vals)
    after = {r['id']: r for r in records.read(simple)} if simple else {}
    changes = {rid: {f: [before[rid][f], after[rid][f]] for f in simple if before[rid][f] != after[rid][f]}
               for rid in before}
    _note(policy, records, f"Changed through OpenClaw ({policy.conn.name}): {', '.join(vals)}.")
    return {'model': Model._name, 'updated': records.ids, '_changes': changes}


@tool('odoo_delete', "Delete records by id. Usually needs a manager's approval in Odoo.",
      {'model': {'type': 'string'}, 'ids': _ids_schema},
      required=['model', 'ids'], annotations=DESTROY, mode='full')
def odoo_delete(policy, args):
    Model = policy.model(args['model'], 'unlink')
    records = _browse(policy, Model, args['ids'], 'unlink')
    policy.require_approval('unlink', Model, len(records))
    names = records.mapped('display_name')
    ids = records.ids
    records.unlink()
    return {'model': Model._name, 'deleted': ids, 'names': names}


@tool('odoo_call_button', "Press a button (call an action_* / button_* method) on records, "
      "e.g. action_confirm on sale.order. The result of wizards is returned as data.",
      {'model': {'type': 'string'}, 'ids': _ids_schema, 'method': {'type': 'string'}},
      required=['model', 'ids', 'method'], annotations=DESTROY, mode='write')
def odoo_call_button(policy, args):
    Model = policy.model(args['model'], 'write')
    method = args['method']
    policy.check_method(Model, method)
    records = _browse(policy, Model, args['ids'], 'write')
    policy.require_approval('action', Model, len(records))
    result = getattr(records, method)()
    _note(policy, records, f"Button {method} pressed through OpenClaw ({policy.conn.name}).")
    out = {'model': Model._name, 'ids': records.ids, 'method': method}
    if isinstance(result, dict):
        # an action (wizard, report...) - describe it, never execute it blindly
        out['returned_action'] = {k: result.get(k) for k in ('type', 'res_model', 'res_id', 'name', 'context')
                                  if k in result}
        out['hint'] = "This button opens a wizard; create it with odoo_create and press its button."
    elif result not in (None, True, False):
        out['result'] = str(result)[:MAX_TEXT]
    return out


@tool('odoo_post_message', "Post a note (internal) or a message (sent to followers) on a record's chatter.",
      {'model': {'type': 'string'}, 'id': {'type': 'integer'}, 'body': {'type': 'string'},
       'internal': {'type': 'boolean', 'default': True}},
      required=['model', 'id', 'body'], annotations=CHANGE, mode='write')
def odoo_post_message(policy, args):
    Model = policy.model(args['model'], 'read')
    level = policy.conn.custom_module_access if policy.is_custom(Model._name) else policy.conn.mode
    if level in ('none', 'read'):
        raise PolicyDenied("Read-only access: cannot post messages.")
    record = _browse(policy, Model, [args['id']], 'read')
    if not hasattr(record, 'message_post'):
        raise PolicyDenied(f"{Model._name} has no chatter")
    internal = args.get('internal', True)
    msg = record.message_post(body=args['body'], message_type='comment',
                              subtype_xmlid='mail.mt_note' if internal else 'mail.mt_comment')
    return {'message_id': msg.id, 'internal': internal}


# --- documents -----------------------------------------------------------------

@tool('odoo_report_pdf', "Render a PDF report (e.g. invoice, quotation) for a record. "
      "Use odoo_list_reports to find the report name.",
      {'report': {'type': 'string', 'description': "Report technical name, e.g. account.report_invoice"},
       'ids': _ids_schema},
      required=['report', 'ids'])
def odoo_report_pdf(policy, args):
    Report = policy.env['ir.actions.report']
    report = Report.sudo()._get_report_from_name(args['report'])
    if not report:
        raise PolicyDenied(f"Unknown report {args['report']}")
    if report.group_ids and not (report.group_ids & policy.env.user.all_group_ids):
        raise PolicyDenied("The user may not print this report.")
    Model = policy.model(report.model, 'read')
    records = _browse(policy, Model, args['ids'], 'read')
    pdf, _fmt = Report.with_env(policy.env)._render_qweb_pdf(report.report_name, records.ids)
    if len(pdf) > MAX_PDF_BYTES:
        raise PolicyDenied("The PDF is larger than 5 MB.")
    return {'_resource': {'mimeType': 'application/pdf', 'blob': base64.b64encode(pdf).decode(),
                          'name': f"{report.name}.pdf"},
            'report': report.report_name, 'ids': records.ids, 'size': len(pdf)}


@tool('odoo_list_reports', "PDF reports available for a model.", {'model': {'type': 'string'}}, required=['model'])
def odoo_list_reports(policy, args):
    Model = policy.model(args['model'], 'read')
    reports = policy.env['ir.actions.report'].sudo().search(
        [('model', '=', Model._name), ('report_type', '=', 'qweb-pdf')])
    groups = policy.env.user.all_group_ids
    return {'reports': [{'report': r.report_name, 'name': r.name} for r in reports
                        if not r.group_ids or r.group_ids & groups]}


@tool('odoo_attachments', "List the files attached to a record (name, type, size, id).",
      {'model': {'type': 'string'}, 'id': {'type': 'integer'}}, required=['model', 'id'])
def odoo_attachments(policy, args):
    Model = policy.model(args['model'], 'read')
    record = _browse(policy, Model, [args['id']], 'read')
    atts = policy.env['ir.attachment'].search([('res_model', '=', Model._name), ('res_id', '=', record.id)])
    return {'attachments': [{'id': a.id, 'name': a.name, 'mimetype': a.mimetype, 'size': a.file_size}
                            for a in atts]}


# --- approvals ------------------------------------------------------------------

@tool('odoo_approval_status', "Status and result of an approval request created by an earlier call.",
      {'id': {'type': 'integer'}}, required=['id'])
def odoo_approval_status(policy, args):
    approval = policy.env['openclaw.approval'].sudo().search(
        [('id', '=', args['id']), ('connection_id', '=', policy.conn.id)])
    if not approval:
        raise PolicyDenied("Unknown approval request")
    return approval._as_dict()


EXPECTED_ERRORS = (PolicyDenied, AccessError, UserError, ValueError, KeyError, TypeError)
