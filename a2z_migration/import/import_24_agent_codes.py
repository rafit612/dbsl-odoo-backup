# -*- coding: utf-8 -*-
"""
Step 24 — put the A2Z agent code back on each employee

`hr.employee.legacy_agent_code` is defined by `employee_information_a2z`, which
was not installed when step 3 ran. So step 3 could not write it, every employee
has an empty agent code, and that silently broke NID matching in step 23 (no
code -> no NID -> no identity link). It also makes the module's own name_search
by agent code useless.

The codes were never lost: step 3 stamped an external ID `a2z.agent_<code>` on
every employee, which is exactly the mapping needed.

This is why the pipeline installs modules BEFORE the import steps: a field that
appears later is a field the import cannot fill.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Emp = env['hr.employee'].sudo()
if 'legacy_agent_code' not in Emp._fields:
    print('!! hr.employee.legacy_agent_code does not exist — install '
          'employee_information_a2z first (tools/deploy_modules.py)')
    raise SystemExit(0)

env.cr.execute("""
    SELECT substring(name from 7), res_id
      FROM ir_model_data
     WHERE module = 'a2z' AND model = 'hr.employee' AND name LIKE 'agent_%'
""")
rows = env.cr.fetchall()
print('agent external IDs found: %s' % '{:,}'.format(len(rows)))
before = Emp.search_count([('legacy_agent_code', '!=', False)])
print('employees already carrying a code: %s' % '{:,}'.format(before))

updated = 0
for code, emp_id in rows:
    # step 3 wrote the external id with '-' turned into '_' (AG_000637);
    # the human-facing code keeps the hyphen.
    pretty = code.replace('_', '-')
    env.cr.execute("UPDATE hr_employee SET legacy_agent_code = %s "
                   "WHERE id = %s AND (legacy_agent_code IS NULL OR legacy_agent_code = '')",
                   (pretty, emp_id))
    updated += env.cr.rowcount

env.invalidate_all()
print('codes written: %s' % '{:,}'.format(updated))
print('employees carrying a code now: %s'
      % '{:,}'.format(Emp.search_count([('legacy_agent_code', '!=', False)])))
print('')
print('sample:')
for emp in Emp.search([('legacy_agent_code', '!=', False)], limit=6, order='legacy_agent_code'):
    print('   %-14s %-30s %s' % (emp.legacy_agent_code, (emp.name or '')[:30],
                                 emp.job_id.name or '(no designation)'))
print('')
print('search by agent code works: %s'
      % ('yes' if Emp.name_search('AG-000637') else 'NO MATCH'))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
