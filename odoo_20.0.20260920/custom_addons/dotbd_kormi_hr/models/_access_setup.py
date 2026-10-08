# -*- coding: utf-8 -*-
"""Access control, expressed once and applied to whichever schema is present.

── Why this is Python and not ir.model.access.csv + <record model="ir.rule"> ──

Odoo 19.5 merges ir.model.access and ir.rule into a single new model,
ir.access (odoo/addons/base/models/ir_access.py): one row carries a
`group_id`, an `operation` (a CRUD-letter subset, e.g. 'r', 'cru'), and a
`domain`. A row with a group is a *permission* (it grants that operation to
that group, optionally only within `domain`); a row with no group is a
*restriction* (it narrows what everyone, including admins, can see).
ir.model.access.csv and <record model="ir.rule"> no longer exist as models —
loading either on 19.5 raises KeyError at registry build. This was not
documented anywhere found during this project's research; it was discovered
by installing this module and reading the resulting traceback. See
docs/PROTOCOL_NOTES.md.

The manifest's `data` list is parsed with ast.literal_eval (odoo/modules/
module.py), so it cannot itself branch on the server version — there is no
way to declare "this XML file on 19.5, that CSV on 18/19" statically. Hence:
the rules are described once, in ACCESS_RULES below, and _ensure_access_rules
creates whichever schema's rows are appropriate at runtime. It runs from
_register_hook on kormi.config, so it self-heals on every registry build
(install, update, and every normal server start), which costs one query per
rule when everything already matches and is otherwise a no-op.

── The mapping, made explicit ──

  ACL only (no domain)              -> permission row  (group_id=group, no domain)
  Rule with no `groups` (old style) -> restriction row (group_id=False, domain=...)
  Rule scoped to one group          -> permission row  (group_id=group, domain=...)
                                        (equivalent to: grant `operation` to
                                        that group, but only within `domain`)

This is not a fallback shim bolted onto ir.rule semantics — it is what 19.5's
own core security XML does natively (see addons/hr_attendance/security/
ir.access.csv for the same pattern in first-party code).
"""
import logging

from odoo import models

_logger = logging.getLogger(__name__)

# model, name, group_xmlid (None = applies to everyone, i.e. a restriction),
# perms ('crud' subset), domain (None = no restriction beyond the group check)
ACCESS_RULES = [
    # ── kormi.config ────────────────────────────────────────────────────────
    ('kormi.config', 'kormi.config officer',
     'dotbd_kormi_hr.group_kormi_officer', 'r', None),
    ('kormi.config', 'kormi.config admin',
     'dotbd_kormi_hr.group_kormi_admin', 'cru', None),

    # ── kormi.site ──────────────────────────────────────────────────────────
    ('kormi.site', 'kormi.site officer',
     'dotbd_kormi_hr.group_kormi_officer', 'r', None),
    # HR users can edit an employee's own geofence assignments on the
    # employee form. They need read access to site records for the many2many
    # widget and relation write; site administration remains Kormi-admin-only.
    ('kormi.site', 'kormi.site hr employee geofence',
     'hr.group_hr_user', 'r', None),
    ('kormi.site', 'kormi.site admin',
     'dotbd_kormi_hr.group_kormi_admin', 'crud', None),
    ('kormi.site', 'kormi.site: multi-company', None, 'crud',
     "['|', ('company_id', '=', False), ('company_id', 'in', company_ids)]"),

    # ── kormi.access.grant ──────────────────────────────────────────────────
    ('kormi.access.grant', 'kormi.access.grant officer',
     'dotbd_kormi_hr.group_kormi_officer', 'r', None),
    ('kormi.access.grant', 'kormi.access.grant admin',
     'dotbd_kormi_hr.group_kormi_admin', 'crud', None),
    ('kormi.access.grant', 'kormi.access.grant: multi-company', None, 'crud',
     "['|', ('company_id', '=', False), ('company_id', 'in', company_ids)]"),

    # ── kormi.device ────────────────────────────────────────────────────────
    ('kormi.device', 'kormi.device officer',
     'dotbd_kormi_hr.group_kormi_officer', 'ru', None),
    ('kormi.device', 'kormi.device admin',
     'dotbd_kormi_hr.group_kormi_admin', 'crud', None),
    # A portal user may always see (never write) their own enrolled devices,
    # so the app can show "signed in on 2 other phones" without a grant.
    ('kormi.device', 'kormi.device: own devices only',
     'base.group_portal', 'r', "[('user_id', '=', user.id)]"),

    # ── kormi.audit.log — read-only for staff, nobody may write or unlink ───
    ('kormi.audit.log', 'kormi.audit.log officer',
     'dotbd_kormi_hr.group_kormi_officer', 'r', None),
    ('kormi.audit.log', 'kormi.audit.log admin',
     'dotbd_kormi_hr.group_kormi_admin', 'r', None),

    # ── kormi.notification — users reach their own through the API (sudo,
    #    filtered by user); staff can read, admins can clean up ─────────────
    ('kormi.notification', 'kormi.notification officer',
     'dotbd_kormi_hr.group_kormi_officer', 'r', None),
    ('kormi.notification', 'kormi.notification admin',
     'dotbd_kormi_hr.group_kormi_admin', 'rud', None),
]

_PERM_LETTERS = {'read': 'r', 'write': 'u', 'create': 'c', 'unlink': 'd'}


def _perms_to_flags(perms):
    return {
        'perm_read': 'r' in perms,
        'perm_write': 'u' in perms,
        'perm_create': 'c' in perms,
        'perm_unlink': 'd' in perms,
    }


def _changed(existing, vals, skip=()):
    """Fields in `vals` whose stored value actually differs from `existing`.

    A relational field reads back as a recordset, so comparing it to the raw
    id in `vals` is not just wrong but silently wrong: Odoo answers
    "unsupported operand" (emitting a UserWarning with a traceback), treats
    the two as unequal, and so every field looks changed on every call. That
    turned this idempotent self-heal into an unconditional rewrite of every
    ACL row on every registry build. Compare ids for relational fields.
    """
    diff = {}
    for key, new in vals.items():
        if key in skip:
            continue
        current = existing[key]
        if isinstance(current, models.BaseModel):
            current = current.id or False
            new = new or False
        if current != new:
            diff[key] = vals[key]
    return diff


def ensure_access_rules(env, rules=None):
    """Idempotently create/update our ACL and rule rows on whichever schema
    this server exposes. Safe to call on every registry build.

    [rules] lets an add-on module (dotbd_kormi_chat) register its own rows
    the same way; by default this module's ACCESS_RULES."""
    rules = ACCESS_RULES if rules is None else rules
    if 'ir.access' in env.registry:
        _ensure_unified(env, rules)
    elif 'ir.model.access' in env.registry and 'ir.rule' in env.registry:
        _ensure_legacy(env, rules)
    else:
        # Should be unreachable on any supported version; fail loudly rather
        # than silently leaving the module with no access control at all.
        raise RuntimeError(
            'kormi: neither ir.access nor ir.model.access/ir.rule are '
            'present in this registry. Cannot install access control.')


def _model_id(env, model_name):
    rec = env['ir.model'].sudo().search([('model', '=', model_name)], limit=1)
    if not rec:
        raise RuntimeError('kormi: model %r not found in ir.model — is the '
                           'module fully loaded?' % model_name)
    return rec.id


def _ensure_unified(env, rules):
    """Odoo 19.5+: one ir.access row per rule."""
    Access = env['ir.access'].sudo()
    for model_name, name, group_xmlid, perms, domain in rules:
        model_id = _model_id(env, model_name)
        group_id = (env.ref(group_xmlid, raise_if_not_found=False).id
                    if group_xmlid else False)
        vals = {
            'name': name,
            'model_id': model_id,
            'group_id': group_id,
            'operation': perms,
            'domain': domain or False,
        }
        existing = Access.search([
            ('name', '=', name), ('model_id', '=', model_id),
            ('group_id', '=', group_id),
        ], limit=1)
        if existing:
            diff = _changed(existing, vals)
            if diff:
                existing.write(diff)
        else:
            Access.create(vals)


def _ensure_legacy(env, rules):
    """18.0 / 19.0: separate ir.model.access and ir.rule rows.

    A rule with a group and a domain becomes BOTH an ACL row (the group needs
    read/write/etc at all) AND an ir.rule scoped to that same group with that
    domain — together they reproduce exactly what a single ir.access
    permission row means on 19.5.
    """
    Access = env['ir.model.access'].sudo()
    Rule = env['ir.rule'].sudo()
    for model_name, name, group_xmlid, perms, domain in rules:
        model_id = _model_id(env, model_name)
        flags = _perms_to_flags(perms)

        if group_xmlid:
            vals = dict(flags, name=name, model_id=model_id,
                       group_id=env.ref(group_xmlid).id)
            existing = Access.search([
                ('name', '=', name), ('model_id', '=', model_id),
                ('group_id', '=', vals['group_id']),
            ], limit=1)
            if existing:
                diff = _changed(existing, vals)
                if diff:
                    existing.write(diff)
            else:
                Access.create(vals)

        if domain:
            rule_vals = {
                'name': name,
                'model_id': model_id,
                'domain_force': domain,
                'perm_read': flags['perm_read'],
                'perm_write': flags['perm_write'],
                'perm_create': flags['perm_create'],
                'perm_unlink': flags['perm_unlink'],
            }
            rule_domain = [('name', '=', name), ('model_id', '=', model_id)]
            if group_xmlid:
                rule_vals['groups'] = [(6, 0, [env.ref(group_xmlid).id])]
                rule_domain.append(('groups', 'in', [env.ref(group_xmlid).id]))
            else:
                rule_domain.append(('groups', '=', False))
            existing = Rule.search(rule_domain, limit=1)
            if existing:
                diff = _changed(existing, rule_vals, skip=('groups',))
                if diff:
                    existing.write(diff)
            else:
                Rule.create(rule_vals)
