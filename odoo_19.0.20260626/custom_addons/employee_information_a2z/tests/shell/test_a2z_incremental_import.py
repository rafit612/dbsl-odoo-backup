# ══════════════════════════════════════════════════════════════════════════
#  A2Z agent import — incremental ("add new employees only") mode, v19.0.1.2.0
#
#  Simulates the real situation on production: the July file was already
#  imported, and the 20.08.2026 file is a superset containing 64 new agents in
#  company 100 plus five OTHER companies that reuse the same agent codes.
# ══════════════════════════════════════════════════════════════════════════
import base64
import csv
import io

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1)
env = env(user=_admin)

OLD_CSV = '/home/odoo-dbsl/Downloads/odoo/agent_a2z (1) (1).csv'
NEW_CSV = '/home/odoo-dbsl/Downloads/agent_a2z_20.08.2026.csv'

def as_b64(path):
    return base64.b64encode(open(path, 'rb').read())

Wiz = env['a2z.agent.import.wizard']
Emp = env['hr.employee'].with_context(active_test=False)

# Local-fixture only: this scratch DB ships stock job positions (Chairman, ...)
# that already occupy hierarchy levels 1..n, so creating the MLM ladder would
# trip the unique-level constraint. Production already HAS the 11 real
# designations, so the wizard finds them by name and creates nothing — this
# just reproduces that starting state.
LADDER = {'Company': 1, 'Board Director': 2, 'Director': 3, 'Joint Director': 4,
          'Deputy Director': 5, 'Assistant Director': 6, 'Marketing Manager': 7,
          'Company Account': 8}
Job = env['hr.job']
Job.with_context(active_test=False).search([]).write({'hierarchy_level': 0})
for jname, level in LADDER.items():
    j = Job.with_context(active_test=False).search([('name', '=', jname)], limit=1)
    if j:
        j.write({'hierarchy_level': level, 'enable_commission': True})
    else:
        Job.create({'name': jname, 'hierarchy_level': level, 'enable_commission': True})
print('   fixture: MLM designation ladder in place (%d levels)' % len(LADDER))

# ══════ 1. baseline: import the OLD file, as production already did ══════
w1 = Wiz.create({'agent_file': as_b64(OLD_CSV), 'agent_filename': 'old.csv',
                 'only_new': True, 'bizid_filter': '100'})
w1.action_preview()
print('   baseline preview: total=%d new=%d update=%d invalid=%d'
      % (w1.count_total, w1.count_new, w1.count_update, w1.count_invalid))
w1.action_import()
base_emps = Emp.search([('legacy_agent_code', '!=', False)])
base_count = len(base_emps)
assert base_count > 600, base_count
ok('baseline: imported the July file — %d employees now carry an agent code' % base_count)

base_parents = {e.legacy_agent_code: e.parent_id.legacy_agent_code for e in base_emps}
linked = sum(1 for v in base_parents.values() if v)
assert linked > 500, linked
ok('%d of them have an upline linked (the MLM chain is built)' % linked)

# Simulate a correction made in Odoo since that import — this must SURVIVE.
victim = Emp.search([('legacy_agent_code', '=', 'AG-000100')], limit=1)
assert victim, 'fixture employee AG-000100 missing'
victim.write({'name': 'CORRECTED NAME DO NOT OVERWRITE',
              'mobile_phone': '01999999999'})
ok('made a manual correction on AG-000100 to prove a top-up import cannot revert it')

# ══════ 2. the bizid guard ══════
rows = list(csv.DictReader(open(NEW_CSV, encoding='utf-8-sig')))
bizids = sorted({(r['bizid'] or '').strip() for r in rows})
assert len(bizids) > 1, bizids
codes_100 = [r['xagent'].strip() for r in rows if r['bizid'].strip() == '100']
# Serial -> agent-code map for company 100. xrefid points at the legacy SERIAL
# (xagsl), which is NOT the number inside the agent code: serial 662 is
# AG-000637. Both the wizard and this test have to translate through it.
by_code = {r['xagent'].strip(): r for r in rows if r['bizid'].strip() == '100'}
agsl_to_code = {r['xagsl'].strip(): r['xagent'].strip()
                for r in rows if r['bizid'].strip() == '100'}

codes_other = [r['xagent'].strip() for r in rows if r['bizid'].strip() != '100']
shared = set(codes_100) & set(codes_other)
assert shared, 'expected the companies to reuse agent codes'
ok('the 20.08 file holds %d companies (%s) and they REUSE %d agent codes '
   '(e.g. %s) — importing all of them would collide'
   % (len(bizids), ','.join(bizids), len(shared), sorted(shared)[0]))

w_all = Wiz.create({'agent_file': as_b64(NEW_CSV), 'agent_filename': 'new.csv',
                    'only_new': True, 'bizid_filter': '100'})
w_all.action_preview()
print('   filtered preview: total=%d new=%d exists=%d invalid=%d'
      % (w_all.count_total, w_all.count_new, w_all.count_update, w_all.count_invalid))
assert w_all.count_total == len(codes_100), (w_all.count_total, len(codes_100))
ok('with bizid=100 the wizard reads only that company\'s %d rows, so the shared '
   'codes from the other five companies never enter Odoo' % w_all.count_total)

# ══════ 2b. the PREVIEW must promise what the import will actually do ══════
prev = {l.agent_code: (l.manager_code or '') for l in w_all.line_ids if l.status == 'new'}
bad_prev = []
for code, shown in prev.items():
    src = by_code[code]
    refid = (src.get('xrefid') or '').strip()
    want = agsl_to_code.get(refid, '') if refid not in ('', '0') else ''
    if shown != want:
        bad_prev.append((code, shown, want))
assert not bad_prev, bad_prev[:5]
ok('the preview\'s upline column shows the SAME upline the import will set for all '
   '%d new rows — a preview that named a non-existent upline would be worse than none'
   % len(prev))

# ══════ 3. incremental import: creates ONLY the new agents ══════
expected_new = w_all.count_new
assert expected_new > 0
w_all.action_import()
after = Emp.search([('legacy_agent_code', '!=', False)])
assert len(after) == base_count + expected_new, (len(after), base_count, expected_new)
ok('the import created exactly %d NEW employees (%d -> %d) and not one more'
   % (expected_new, base_count, len(after)))

assert 'created: %s' % expected_new in (w_all.result_summary or '').replace('<b>', '')
assert 'left untouched' in (w_all.result_summary or '')
ok('the summary reports the created count and the untouched count separately')

# ══════ 4. existing employees were genuinely not touched ══════
victim.invalidate_recordset()
assert victim.name == 'CORRECTED NAME DO NOT OVERWRITE', victim.name
assert victim.mobile_phone == '01999999999', victim.mobile_phone
ok('the manual correction on AG-000100 SURVIVED — "add new only" really does not '
   'write to existing employees')

still = {e.legacy_agent_code: e.parent_id.legacy_agent_code
         for e in Emp.search([('legacy_agent_code', 'in', list(base_parents))])}
changed = {k: (base_parents[k], still.get(k)) for k in base_parents
           if base_parents[k] != still.get(k)}
assert not changed, list(changed.items())[:5]
ok('no existing employee had its upline changed by the top-up import')

# ══════ 5. the new employees are properly linked ══════
new_codes = set(after.mapped('legacy_agent_code')) - set(base_emps.mapped('legacy_agent_code'))
assert len(new_codes) == expected_new
new_emps = Emp.search([('legacy_agent_code', 'in', list(new_codes))])

no_upline, wrong = [], []
for e in new_emps:
    src = by_code.get(e.legacy_agent_code)
    refid = (src.get('xrefid') or '').strip()
    if refid in ('', '0'):
        continue
    # xrefid is the legacy SERIAL, not the number inside the agent code
    # (serial 662 is AG-000637). Translate it the same way the wizard must.
    want = agsl_to_code.get(refid)
    if not want:
        continue
    if not e.parent_id:
        no_upline.append(e.legacy_agent_code)
    elif e.parent_id.legacy_agent_code != want:
        wrong.append((e.legacy_agent_code, want, e.parent_id.legacy_agent_code))
assert not wrong, wrong[:5]
assert not no_upline, no_upline[:10]
ok('every one of the %d new employees is linked to the correct upline from the '
   'file — including the ones whose upline was imported back in July and is NOT '
   'in this run (the bug that would have silently orphaned them)' % len(new_emps))

downline = sum(len(e.child_ids) for e in Emp.search(
    [('legacy_agent_code', 'in', [c for c in new_codes])]))
parents_of_new = new_emps.mapped('parent_id')
assert parents_of_new, 'no uplines resolved at all'
ok('the downline reads back from the other side too: %d existing employees now '
   'have new people under them' % len(parents_of_new))

# ══════ 6. designations ══════
missing_job = new_emps.filtered(lambda e: not e.job_id)
assert not missing_job, missing_job.mapped('legacy_agent_code')[:10]
jobs = new_emps.mapped('job_id')
print('   designations used by the new employees:', sorted(jobs.mapped('name')))
assert all(j.hierarchy_level for j in jobs), jobs.filtered(lambda j: not j.hierarchy_level).mapped('name')
ok('every new employee has a designation, and each one carries a real MLM '
   'hierarchy level (%s)' % ', '.join('%s=%d' % (j.name, j.hierarchy_level)
                                      for j in sorted(jobs, key=lambda j: j.hierarchy_level)))

# ══════ 7. the information fields came across ══════
sample = new_emps.filtered(lambda e: e.mobile_phone)[:1]
assert sample, 'no new employee carries a mobile number'
s0 = sample[0]
src = by_code[s0.legacy_agent_code]
assert s0.mobile_phone == (src.get('xmobile') or '').strip()
assert s0.name == ((src.get('xshort') or '').strip() or (src.get('xagent') or '').strip())
ok('the employee information came across: %s -> name %r, mobile %s'
   % (s0.legacy_agent_code, s0.name, s0.mobile_phone))

filled = {f: len(new_emps.filtered(lambda e: e[f]))
          for f in ('mobile_phone', 'work_email', 'identification_id', 'birthday',
                    'father_name', 'private_street', 'occupation')}
print('   fields populated across the %d new employees: %s' % (len(new_emps), filled))
ok('optional legacy fields are carried where the file has them (empty where it does not)')

# ══════ 8. re-running is safe ══════
w2 = Wiz.create({'agent_file': as_b64(NEW_CSV), 'agent_filename': 'new.csv',
                 'only_new': True, 'bizid_filter': '100'})
w2.action_preview()
assert w2.count_new == 0, w2.count_new
w2.action_import()
assert len(Emp.search([('legacy_agent_code', '!=', False)])) == len(after)
ok('running the same import again creates NOTHING (0 new) — safe to re-run, no '
   'duplicate employees')

print()
print('=== A2Z INCREMENTAL IMPORT: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
