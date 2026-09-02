# -*- coding: utf-8 -*-
"""
Shared machinery for the import steps.

Every imported record carries a deterministic external ID (`a2z.<key>`), which
is what makes a step idempotent: a second run finds the same record through
`ir.model.data` and updates it instead of creating a twin. That matters more
than anything else here — a migration gets re-run many times while mappings are
being corrected, and a step that duplicates on the second run is worse than one
that fails outright.
"""

import csv
import os
import sys

NULL = '\\N'
OUT = os.environ.get('A2Z_OUT', '/home/adminuser/a2z/out')
REJECTS = os.environ.get('A2Z_REJECTS', '/tmp')

# `bizid` is the company. The dump carries SIX companies in its configuration
# tables — glchart (227 accounts x 6), glchartsub, designation (7 ranks x 6),
# agent and emp — while every transactional table holds company 100 only.
# Loading without this filter silently multiplies the chart of accounts by six
# and mixes five other companies' commission rates into A2Z's.
BIZID = os.environ.get('A2Z_BIZID', '100')


def load(table, limit=None, bizid=None):
    """Rows of one extracted table as dicts, filtered to one company.

    SQL NULL comes back as ''. Pass bizid='' to read every company.
    """
    want = BIZID if bizid is None else bizid
    path = os.path.join(OUT, '%s.csv' % table)
    with open(path, newline='', encoding='utf-8') as fh:
        n = 0
        for row in csv.DictReader(fh):
            if want and row.get('bizid') and row['bizid'] != want:
                continue
            if limit and n >= limit:
                return
            n += 1
            yield {k: ('' if v == NULL else (v or '')) for k, v in row.items()}


def clean(value):
    v = (value or '').strip()
    return '' if v in ('NULL', 'None', '\\N') else v


def as_float(value, default=0.0):
    try:
        return float(str(value).replace(',', '').strip())
    except (TypeError, ValueError):
        return default


def as_int(value, default=0):
    return int(as_float(value, default))


def as_date(value):
    """A real date, or False. The source holds '0000-00-00' and blanks."""
    v = clean(value)[:10]
    if not v or v in ('0000-00-00',):
        return False
    parts = v.split('-')
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return False
    y, m, d = (int(p) for p in parts)
    if not (1900 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31):
        return False
    return v


class Step(object):
    """Counts, rejects and the external-ID upsert for one import step."""

    def __init__(self, env, name, model, prefix):
        self.env = env
        self.name = name
        self.model = model
        self.prefix = prefix
        self.created = self.updated = 0
        self.rejects = []

    # ── external-ID upsert ────────────────────────────────────────────────
    def xmlid(self, key):
        safe = ''.join(c if (c.isalnum() or c in '_-') else '_' for c in str(key))
        return '%s_%s' % (self.prefix, safe)

    def upsert(self, key, vals):
        """Create or update the record for `key`. Returns the record."""
        name = self.xmlid(key)
        Data = self.env['ir.model.data'].sudo()
        existing = Data.search([('module', '=', 'a2z'), ('name', '=', name)], limit=1)
        if existing and existing.res_id:
            record = self.env[self.model].browse(existing.res_id).exists()
            if record:
                record.write(vals)
                self.updated += 1
                return record
            existing.unlink()          # pointed at something deleted since
        record = self.env[self.model].create(vals)
        Data.create({'module': 'a2z', 'name': name,
                     'model': self.model, 'res_id': record.id,
                     'noupdate': True})
        self.created += 1
        return record

    def find(self, model, prefix, key):
        """Resolve a record imported by an earlier step, or an empty recordset."""
        safe = ''.join(c if (c.isalnum() or c in '_-') else '_' for c in str(key))
        data = self.env['ir.model.data'].sudo().search(
            [('module', '=', 'a2z'), ('name', '=', '%s_%s' % (prefix, safe))], limit=1)
        return self.env[model].browse(data.res_id) if data else self.env[model].browse()

    # ── bulk path, for the large tables ───────────────────────────────────
    def bulk(self, items, chunk=1000):
        """Create/update many records with batched SQL.

        `upsert` does one search and one create per row, which is fine for a
        few thousand masters but hopeless for the 442,220 schedule lines and
        570,480 commission rows — that is 1M+ round trips. This resolves all
        existing external IDs in one query, then creates in chunks, so the same
        work costs a few hundred statements.

        `items` is a list of (key, vals).
        """
        Data = self.env['ir.model.data'].sudo()
        Model = self.env[self.model]
        names = [self.xmlid(k) for k, _ in items]
        existing = {}
        for i in range(0, len(names), 5000):
            for d in Data.search([('module', '=', 'a2z'),
                                  ('name', 'in', names[i:i + 5000])]):
                existing[d.name] = d.res_id

        to_create, create_keys, updates = [], [], []
        for (key, vals), name in zip(items, names):
            res_id = existing.get(name)
            if res_id:
                updates.append((res_id, vals))
            else:
                to_create.append(vals)
                create_keys.append(name)

        # tracking_disable skips the mail/chatter machinery, which otherwise
        # fires per record; prefetch_fields off stops Odoo pulling related
        # records it will not use. Both matter at 442,000 rows.
        Model = Model.with_context(tracking_disable=True, prefetch_fields=False,
                                   mail_create_nolog=True, mail_create_nosubscribe=True)
        for i in range(0, len(to_create), chunk):
            batch = to_create[i:i + chunk]
            records = Model.create(batch)
            Data.create([{'module': 'a2z', 'name': n, 'model': self.model,
                          'res_id': r.id, 'noupdate': True}
                         for n, r in zip(create_keys[i:i + chunk], records)])
            self.created += len(records)
            self.env.cr.flush()
            self.env.invalidate_all()          # keep the cache from growing unbounded
            if (i // chunk) % 10 == 0:
                print('      ... %s / %s created' %
                      ('{:,}'.format(self.created), '{:,}'.format(len(to_create))),
                      flush=True)

        # Updates are grouped by identical vals so unchanged re-runs are cheap.
        for res_id, vals in updates:
            Model.browse(res_id).write(vals)
            self.updated += 1
        return True

    # ── reporting ─────────────────────────────────────────────────────────
    def reject(self, key, reason, row=None):
        self.rejects.append({'key': key, 'reason': reason,
                             'row': str(row)[:400] if row else ''})

    def report(self, expected=None):
        total = self.created + self.updated
        print('')
        print('%s' % self.name)
        print('  created  %s' % '{:,}'.format(self.created))
        print('  updated  %s' % '{:,}'.format(self.updated))
        print('  rejected %s' % '{:,}'.format(len(self.rejects)))
        if expected is not None:
            tick = 'OK' if total == expected else '*** MISMATCH ***'
            print('  expected %s -> imported %s  %s'
                  % ('{:,}'.format(expected), '{:,}'.format(total), tick))
        if self.rejects:
            path = os.path.join(REJECTS, 'rejects_%s.csv' % self.prefix)
            with open(path, 'w', newline='', encoding='utf-8') as fh:
                w = csv.DictWriter(fh, fieldnames=['key', 'reason', 'row'])
                w.writeheader()
                w.writerows(self.rejects)
            print('  rejects written to %s' % path)
            seen = {}
            for r in self.rejects:
                seen[r['reason']] = seen.get(r['reason'], 0) + 1
            for reason, n in sorted(seen.items(), key=lambda kv: -kv[1])[:6]:
                print('     %-52s %s' % (reason[:52], n))
        return len(self.rejects) == 0
