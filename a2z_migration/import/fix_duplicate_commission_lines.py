# -*- coding: utf-8 -*-
"""
Fix duplicated commission lines on the global designation rules.

Step 2 was re-run on the rebuilt database (the first run happened before step 3
had created the hr.jobs, so 4 of 7 rules were rejected). The re-run's update
path ADDED its lines instead of replacing them, so three rules ended up with
each rate twice:

    Marketing Manager   BOOK 40 + 40   DOWN 13 + 13   INSTALL 5 + 5
    Assistant Director  BOOK  3 +  3   DOWN  3 +  3   INSTALL 1.5 + 1.5
    Deputy Director     BOOK  2 +  2   DOWN  2 +  2   INSTALL 1 + 1

Historical commission is unaffected — it was imported from `agentcommission`,
not calculated. But every FUTURE sale confirmed in Odoo would have resolved two
matching lines for those ranks. Marketing Manager alone would have paid 80% of
booking money instead of 40%.

Found by counting lines per (rule, payment type) before step 19 copied the
global rules onto each project, which would have propagated the fault to all
five projects.

Keeps the lowest-id line of each (payment type, rate type, scope) group and
deletes the rest.
"""
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))

ARMED = os.environ.get('A2Z_COMMIT') == 'YES'
print('MODE: %s' % ('*** COMMITTING ***' if ARMED else 'REPORT ONLY'))

Rule = env['designation.commission.rule'].sudo()
Line = env['designation.commission.line'].sudo()

doomed = []
for rule in Rule.search([]):
    groups = defaultdict(list)
    for line in rule.commission_line_ids.sorted('id'):
        groups[(line.payment_type_id.id, line.rate_type, line.scope_type,
                line.is_invest_sale, line.is_invest_trail)].append(line)
    for key, lines in groups.items():
        if len(lines) > 1:
            keep, extra = lines[0], lines[1:]
            doomed += extra
            print('   %-22s %-8s keep %s, drop %s  (rate %s)'
                  % (rule.designation_level_id.name,
                     keep.payment_type_id.code or '-', keep.id,
                     ', '.join(str(l.id) for l in extra), keep.rate))

print('')
print('duplicate lines found: %s' % len(doomed))
if not doomed:
    print('nothing to do')
elif not ARMED:
    print('set A2Z_COMMIT=YES to delete them')
else:
    Line.browse([l.id for l in doomed]).unlink()
    env.cr.commit()
    print('deleted %s duplicate lines' % len(doomed))

print('')
print('%-22s %6s  %s' % ('DESIGNATION', 'LINES', 'RATES'))
for rule in Rule.search([('project_id', '=', False)], order='id'):
    print('%-22s %6s  %s'
          % (rule.designation_level_id.name, len(rule.commission_line_ids),
             ', '.join('%s=%s%%' % (l.payment_type_id.code or '-', l.rate)
                       for l in rule.commission_line_ids.sorted('id'))))
