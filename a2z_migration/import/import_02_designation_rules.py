# -*- coding: utf-8 -*-
"""
Step 2 — designation (7 ranks, company 100) -> designation.commission.rule

A2Z keeps three rates per rank, by what the money is FOR:

    xpctbm          booking money
    xpctdp          down payment
    xflat_percent   flat sales

Those map onto the module's per-payment-type commission lines. The rates below
are A2Z's own (bizid 100) — the five other companies in the file use a
different schedule, which is what made this look like two conflicting versions
until the company filter went in.

    Marketing Manager   40 / 13 / 5
    Board Director       5 /  5 / 2.5
    Assistant Director   3 /  3 / 1.5
    Deputy Director      2 /  2 / 1
    Joint Director       2 /  2 / 1
    Company              2 /  2 / 1
    Director             1 /  1 / 0.5

Rules are created WITHOUT a project, i.e. as the global fallback, because A2Z
has no usable project dimension (`salesdt.xproj` holds only blank or
"Head Office"). A per-project rule can be added later and will override.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step, load, clean, as_float   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Rule = env['designation.commission.rule'].sudo()
Job = env['hr.job'].sudo()
PT = env['installment.payment.type'].sudo()
company = env.company

# which payment type carries which A2Z rate
BOOK = PT.search([('code', '=', 'BOOK')], limit=1)
DOWN = PT.search([('code', '=', 'DOWN')], limit=1)
INST = PT.search([('code', '=', 'INSTALL')], limit=1)
print('payment types: BOOK=%s DOWN=%s INSTALL=%s'
      % (BOOK.name or 'MISSING', DOWN.name or 'MISSING', INST.name or 'MISSING'))

step = Step(env, 'Step 2 — designation commission rules', 'designation.commission.rule', 'desrule')
n = 0
for row in load('designation'):
    if clean(row.get('xrecflag')) != 'Live':
        continue
    title = clean(row.get('xdoctype'))
    job = Job.search([('name', '=', title)], limit=1)
    if not job:
        step.reject(title, 'no hr.job named %r' % title, row)
        continue
    n += 1
    book = as_float(row.get('xpctbm'))
    down = as_float(row.get('xpctdp'))
    flat = as_float(row.get('xflat_percent'))
    lines = []
    for ptype, rate, label in ((BOOK, book, 'booking'), (DOWN, down, 'down payment'),
                               (INST, flat, 'installment / flat')):
        if not ptype or rate <= 0:
            continue
        lines.append((0, 0, {
            'payment_type_id': ptype.id,
            'rate_type': 'percent',
            'rate': rate,
            # next_rate is only valid on investment-renewal lines; these are
            # plot/flat sales, where the rate does not change by year.
            'scope_type': 'all',
        }))
    if not lines:
        step.reject(title, 'every rate is zero', row)
        continue
    vals = {
        'name': 'A2Z — %s' % title,
        'designation_level_id': job.id,
        'project_id': False,          # global fallback; A2Z has no project dimension
        'company_id': company.id,
        'commission_line_ids': lines,
        'note': ('<p>Migrated from A2Z (company 100). Booking %s%%, down payment %s%%, '
                 'flat %s%%.</p>' % (book, down, flat)),
    }
    try:
        step.upsert(title, vals)
        print('   %-22s booking=%-6s down=%-6s flat=%-6s (%d lines)'
              % (title, book, down, flat, len(lines)))
    except Exception as exc:
        step.reject(title, '%s: %s' % (type(exc).__name__, str(exc).split('\n')[0][:90]), row)

print('designation rows (company 100): %s' % '{:,}'.format(n))
step.report(expected=n - len(step.rejects))
print('')
print('commission rules now: %s (global: %s)'
      % ('{:,}'.format(Rule.search_count([])),
         '{:,}'.format(Rule.search_count([('project_id', '=', False)]))))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
