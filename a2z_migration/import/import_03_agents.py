# -*- coding: utf-8 -*-
"""
Step 3 — emp / agent -> hr.employee   (721 people, company 100)
Step 4 — salesagentparent -> parent_id

`emp` and `agent` are the SAME 720 people (720 codes in both, plus AG-000000,
the root). `emp` is the master: it carries the real designation (xdesig) and
the ladder level (xlevel); `agent` carries only a short name and a type.

The upline is NOT a parent id. `salesagentparent.xparent` is a materialised
PATH of agent serials —

    0,2,3,4,21,19,208,221,324,325,326,422

— so the immediate parent is the LAST element, resolved to an agent code
through `agent.xagsl`. Reading xparent as an id (or matching the whole string)
finds nothing, which is why the mlm tables look empty and this one looks
unusable. Depth runs to 11 levels.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step, load, clean, as_int   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Emp = env['hr.employee'].sudo()
Job = env['hr.job'].sudo()
has_code = 'legacy_agent_code' in Emp._fields

# ── designations, with the ladder level from emp.xlevel ──────────────────
# A2Z counts level 0 at the top; the module counts hierarchy_level 1 at the top
# and larger numbers further down, which is the same direction.
LEVEL_BY_DESIG = {}
for row in load('emp'):
    d, lv = clean(row.get('xdesig')), clean(row.get('xlevel'))
    if d and lv.isdigit():
        LEVEL_BY_DESIG.setdefault(d, int(lv))

# hierarchy_level is UNIQUE across hr.job, and the target database already
# holds this exact ladder in the right relative order (Company > Board Director
# > Director > Joint Director > Deputy Director > Assistant Director >
# Marketing Manager). A2Z numbers the same order differently, so forcing its
# numbers in would collide. Existing jobs are therefore matched by NAME and
# their level left alone; only a genuinely new designation gets a level, and
# then the first free one that keeps it in the right place.
used_levels = set(Job.search([]).mapped('hierarchy_level'))
jobs, created_jobs = {}, []
for row in sorted(load('designation'), key=lambda r: LEVEL_BY_DESIG.get(clean(r.get('xdoctype')), 99)):
    title = clean(row.get('xdoctype'))
    if not title or title in jobs:
        continue
    job = Job.search([('name', '=', title)], limit=1)
    if job:
        job.write({'enable_commission': True})
    else:
        level = LEVEL_BY_DESIG.get(title) or 1
        while level in used_levels:
            level += 1
        used_levels.add(level)
        job = Job.create({'name': title, 'enable_commission': True,
                          'hierarchy_level': level})
        created_jobs.append('%s(new lvl %s)' % (title, level))
    jobs[title] = job
print('designations matched to existing jobs: %s'
      % ', '.join('%s(lvl %s)' % (t, j.hierarchy_level) for t, j in sorted(jobs.items())))
if created_jobs:
    print('designations created: %s' % ', '.join(created_jobs))

# ── people, from emp (the richer table) ──────────────────────────────────
step = Step(env, 'Step 3 — people (emp -> hr.employee)', 'hr.employee', 'agent')
agent_names = {clean(r.get('xagent')): clean(r.get('xshort')) for r in load('agent')}
by_code = {}
n = 0
for row in load('emp'):
    n += 1
    code = clean(row.get('xemp'))
    name = clean(row.get('xfullname')) or agent_names.get(code) or code
    if not code:
        step.reject('(no code)', 'employee row has no xemp agent code', row)
        continue
    desig = clean(row.get('xdesig'))
    vals = {
        'name': name[:120],
        'work_phone': clean(row.get('xmobile')) or False,
        'work_email': clean(row.get('xemail')) or False,
        'active': clean(row.get('zactive')) != '0',
    }
    if desig in jobs:
        vals['job_id'] = jobs[desig].id
        vals['job_title'] = desig
    if has_code:
        vals['legacy_agent_code'] = code
    try:
        by_code[code] = step.upsert(code, {k: v for k, v in vals.items() if v is not False})
    except Exception as exc:
        step.reject(code, '%s: %s' % (type(exc).__name__, str(exc).split('\n')[0][:90]), row)

print('emp rows read: %s' % '{:,}'.format(n))
step.report(expected=n - len(step.rejects))

# ── step 4: the upline, from the materialised path ───────────────────────
print('')
print('Step 4 — upline hierarchy (materialised path -> parent_id)')
serial_to_code = {clean(r.get('xagsl')): clean(r.get('xagent')) for r in load('agent')}
pairs, unresolved, roots, rows_read = {}, 0, 0, 0
for row in load('salesagentparent'):
    rows_read += 1
    child = clean(row.get('xagent'))
    path = [p for p in clean(row.get('xparent')).split(',') if p and p != '0']
    if not child:
        continue
    if not path:
        roots += 1
        continue
    parent = serial_to_code.get(path[-1])
    if not parent:
        unresolved += 1
        continue
    if parent != child:
        pairs.setdefault(child, parent)

applied = cycles = missing = 0
for child, parent in pairs.items():
    c_rec = by_code.get(child) or step.find('hr.employee', 'agent', child)
    p_rec = by_code.get(parent) or step.find('hr.employee', 'agent', parent)
    if not c_rec or not p_rec:
        missing += 1
        continue
    seen, node, loop = set(), p_rec, False
    while node and node.id not in seen:
        seen.add(node.id)
        if node.id == c_rec.id:
            loop = True
            break
        node = node.parent_id
    if loop:
        cycles += 1
        continue
    c_rec.parent_id = p_rec.id
    applied += 1

print('   rows read            : %s' % '{:,}'.format(rows_read))
print('   root rows (no path)  : %s' % '{:,}'.format(roots))
print('   distinct child->parent: %s' % '{:,}'.format(len(pairs)))
print('   applied              : %s' % '{:,}'.format(applied))
print('   skipped, would loop  : %s' % '{:,}'.format(cycles))
print('   skipped, not imported: %s' % '{:,}'.format(missing))
print('   unresolved serials   : %s' % '{:,}'.format(unresolved))
print('')
print('employees now: %s  (with an upline: %s)'
      % ('{:,}'.format(Emp.search_count([])),
         '{:,}'.format(Emp.search_count([('parent_id', '!=', False)]))))
print('by designation:')
for j in Job.search([]):
    cnt = Emp.search_count([('job_id', '=', j.id)])
    if cnt:
        print('   lvl %-3s %-24s %s' % (j.hierarchy_level, j.name[:24], cnt))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
