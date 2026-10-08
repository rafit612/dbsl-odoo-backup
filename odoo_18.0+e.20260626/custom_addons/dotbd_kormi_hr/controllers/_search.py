# -*- coding: utf-8 -*-
"""Odoo-style search for list endpoints: a search box, filters and group by.

Each list declares the same choices Odoo's own search view offers (search
fields, filters in sections, group-bys). The app only ever sends their keys —
never a domain — so a phone cannot widen what the person's Odoo rights allow.

As in Odoo web: filters in the same section are OR-ed, sections are AND-ed.
"""
from datetime import date, timedelta

from odoo import fields

try:                                    # Odoo 19+: odoo.osv is gone in 20
    from odoo.fields import Domain

    def AND(domains):
        return Domain.AND(domains)

    def OR(domains):
        return Domain.OR(domains)
except ImportError:                     # Odoo 18
    from odoo.osv import expression

    def AND(domains):
        return expression.AND(domains)

    def OR(domains):
        return expression.OR(domains)


class SearchSpec:
    """`fields`: (key, label, field path searched with ilike).
    `filters`: (key, label, section, domain or callable(env) -> domain, scopes).
    `group_bys`: (key, label, groupby spec such as 'employee_id' or 'date:month').
    """

    def __init__(self, fields=(), filters=(), group_bys=()):
        self.fields = list(fields)
        self.filters = list(filters)
        self.group_bys = list(group_bys)

    # ── what the app draws ──────────────────────────────────────────────────
    def describe(self):
        return {
            'search_fields': [{'key': k, 'label': label} for k, label, _path in self.fields],
            'filters': [{'key': k, 'label': label, 'section': section,
                         'scopes': list(scopes) if scopes else None}
                        for k, label, section, _dom, scopes in self.filters],
            'group_bys': [{'key': k, 'label': label} for k, label, _spec in self.group_bys],
        }

    # ── domain ──────────────────────────────────────────────────────────────
    def domain(self, env, search=None, search_in=None, filters=None):
        parts = []
        text = (search or '').strip()
        if text and self.fields:
            paths = {k: path for k, _label, path in self.fields}
            path = paths.get(search_in) or self.fields[0][2]
            parts.append([(path, 'ilike', text)])
        chosen = set(filters or [])
        sections = {}
        for key, _label, section, dom, _scopes in self.filters:
            if key in chosen:
                sections.setdefault(section, []).append(dom(env) if callable(dom) else dom)
        for domains in sections.values():
            parts.append(OR(domains))
        return AND(parts) if parts else []

    def uses_archived(self, filters):
        return 'archived' in (filters or [])

    # ── group by ────────────────────────────────────────────────────────────
    def _spec(self, key):
        return next((spec for k, _label, spec in self.group_bys if k == key), None)

    def groups(self, model, domain, key, aggregates=()):
        """[{value, label, count, <aggregate>…}] for the chosen group-by."""
        spec = self._spec(key)
        if not spec:
            return None
        fname = spec.split(':')[0]
        field = model._fields[fname]
        aggs = ['__count'] + [a for a in aggregates]
        rows = []
        for group_value, *values in model._read_group(domain, [spec], aggs):
            count = values[0]
            row = {'count': count}
            for agg, value in zip(aggregates, values[1:]):
                row[agg.split(':')[0]] = value or 0.0
            if field.type == 'many2one':
                row['value'] = group_value.id or False
                row['label'] = group_value.display_name if group_value else 'None'
            elif field.type == 'selection':
                labels = dict(field._description_selection(model.env))
                row['value'] = group_value
                row['label'] = labels.get(group_value, group_value or 'None')
            elif field.type in ('date', 'datetime'):
                row['value'] = fields.Date.to_string(group_value) if group_value else False
                row['label'] = group_value.strftime('%B %Y') if group_value else 'None'
            else:
                row['value'] = group_value
                row['label'] = str(group_value) if group_value not in (False, None) else 'None'
            rows.append(row)
        return rows

    def group_domain(self, model, key, value):
        """Domain for one group, when the app opens it."""
        spec = self._spec(key)
        if not spec:
            return []
        fname = spec.split(':')[0]
        field = model._fields[fname]
        if field.type in ('date', 'datetime') and value:
            start = fields.Date.to_date(value)
            nxt = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
            return [(fname, '>=', start), (fname, '<', nxt)]
        if field.type == 'many2one':
            return [(fname, '=', int(value) if value else False)]
        return [(fname, '=', value or False)]


def month_range(offset=0):
    """(first day, first day of next month) of this month + offset."""
    today = date.today()
    y, m = today.year, today.month + offset
    while m < 1:
        y, m = y - 1, m + 12
    while m > 12:
        y, m = y + 1, m - 12
    start = date(y, m, 1)
    nxt = date(y + (m == 12), m % 12 + 1, 1)
    return start, nxt
