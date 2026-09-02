# -*- coding: utf-8 -*-
"""
Reset — remove everything this migration created, and nothing else.

Every imported record carries an `a2z.<prefix>_<key>` external ID, so the
migration's footprint is exactly knowable. That is what makes a surgical reset
possible instead of dropping the database: pre-existing configuration, users,
demo records and the Odoo chart survive untouched.

Deletion runs in reverse dependency order. Links that would block a delete are
cleared first (employee parents, journal default accounts), and journal entries
are reset to draft before removal.

Set A2Z_RESET=YES to actually do it; without that it only reports.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step   # noqa: E402

ARMED = os.environ.get('A2Z_RESET') == 'YES'
print('MODE: %s' % ('*** RESETTING ***' if ARMED else 'REPORT ONLY (set A2Z_RESET=YES to run)'))

Data = env['ir.model.data'].sudo()

# reverse of the order they were created in
ORDER = [
    ('payout',  'commission.withdrawal',            'agent payouts'),
    ('earn',    'commission.record',                'commission earnings'),
    ('move',    'account.move',                     'journal entries'),
    ('sched',   'installment.schedule',             'schedule lines'),
    ('sale',    'installment.plan',                 'installment plans'),
    ('desrule', 'designation.commission.rule',      'commission rules'),
    ('item',    'product.template',                 'plots'),
    ('flat',    'product.template',                 'flats'),
    ('secus',   'res.partner',                      'customers'),
    ('agent',   'hr.employee',                      'employees'),
    ('journal', 'account.journal',                  'A2Z journals'),
    ('bankj',   'account.journal',                  'bank/cash journals'),
    ('acc',     'account.account',                  'accounts'),
]

print('')
print('%-24s %-34s %10s' % ('PREFIX', 'MODEL', 'RECORDS'))
print('-' * 72)
total = 0
plan = []
for prefix, model, label in ORDER:
    ids = Data.search([('module', '=', 'a2z'), ('name', '=like', prefix + '_%')])
    n = len(ids)
    total += n
    plan.append((prefix, model, label, ids))
    print('%-24s %-34s %10s' % (label, model, '{:,}'.format(n)))
print('-' * 72)
print('%-59s %10s' % ('total external IDs', '{:,}'.format(total)))

if not ARMED:
    print('\nNothing deleted. Set A2Z_RESET=YES to perform the reset.')
else:
    print('')
    for prefix, model, label, data_ids in plan:
        if not data_ids:
            continue
        res_ids = [d.res_id for d in data_ids]
        records = env[model].sudo().browse(res_ids).exists()
        # clear links that would block the delete
        if model == 'hr.employee':
            records.write({'parent_id': False})
        if model == 'account.move':
            records.filtered(lambda m: m.state == 'posted').button_draft()
        if model == 'account.journal':
            records.write({'default_account_id': False})
        deleted = failed = 0
        for chunk_start in range(0, len(records), 500):
            chunk = records[chunk_start:chunk_start + 500]
            try:
                with env.cr.savepoint():
                    chunk.unlink()
                deleted += len(chunk)
            except Exception:
                for rec in chunk:              # fall back one at a time
                    try:
                        with env.cr.savepoint():
                            rec.unlink()
                        deleted += 1
                    except Exception:
                        failed += 1
        data_ids.unlink()
        print('   %-34s deleted %s%s'
              % (label, '{:,}'.format(deleted),
                 ('  (kept %s — still referenced)' % '{:,}'.format(failed)) if failed else ''))
    env.cr.commit()
    print('')
    print('remaining a2z external IDs: %s'
          % '{:,}'.format(Data.search_count([('module', '=', 'a2z')])))
    for model, label in (('res.partner', 'partners'), ('product.template', 'products'),
                         ('hr.employee', 'employees'), ('installment.plan', 'plans'),
                         ('installment.schedule', 'schedules'), ('account.move', 'moves'),
                         ('commission.record', 'commission records'),
                         ('commission.withdrawal', 'withdrawals'),
                         ('account.account', 'accounts')):
        print('   %-22s %s' % (label, '{:,}'.format(env[model].sudo().search_count([]))))
    print('')
    print('RESET COMMITTED')
