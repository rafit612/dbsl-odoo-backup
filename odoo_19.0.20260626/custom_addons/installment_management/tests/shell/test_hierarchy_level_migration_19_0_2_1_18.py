# Functional test: migrations/19.0.2.1.18/post-migrate.py — flags existing
# duplicate hierarchy_level job positions (data that predates the new
# uniqueness constraint) with a To-Do activity, without blocking the
# upgrade or touching any data.
#
# Run on the scratch DB via odoo shell; rolls back.
env = env  # noqa
import importlib.util
from pathlib import Path
from odoo.modules.module import get_module_path

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

mig_path = Path(get_module_path('installment_management')) / 'migrations' / '19.0.2.1.18' / 'post-migrate.py'
spec = importlib.util.spec_from_file_location('mig_19_0_2_1_18', mig_path)
mig = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mig)

Job = env['hr.job']

# ── No duplicates: migration is a silent no-op ──
before = env['mail.activity'].search_count([('res_model', '=', 'hr.job')])
mig.migrate(env.cr, '19.0.2.1.17')
after = env['mail.activity'].search_count([('res_model', '=', 'hr.job')])
assert after == before, (before, after)
ok('migration is a no-op when no hierarchy_level is duplicated')

# ── Simulate pre-existing duplicate data (created before the new constraint
#    existed — bypass it via raw SQL, exactly like real production data) ──
j1 = Job.create({'name': 'Mig18 Level A', 'hierarchy_level': 33})
j2 = Job.create({'name': 'Mig18 Level B', 'hierarchy_level': 34})
env.cr.execute("UPDATE hr_job SET hierarchy_level = 33 WHERE id = %s", (j2.id,))
env.invalidate_all()
assert j1.hierarchy_level == 33 and j2.hierarchy_level == 33
ok('setup: two job positions now share hierarchy_level 33 (simulating pre-existing production data)')

before2 = env['mail.activity'].search_count([('res_model', '=', 'hr.job')])
mig.migrate(env.cr, '19.0.2.1.17')
after2 = env['mail.activity'].search_count([('res_model', '=', 'hr.job')])
assert after2 - before2 == 2, (before2, after2)
ok('migration creates a To-Do activity on BOTH duplicate job positions (2 new activities)')

acts = env['mail.activity'].search([('res_model', '=', 'hr.job'), ('res_id', 'in', [j1.id, j2.id])])
assert all('Duplicate Hierarchy Level 33' in a.summary for a in acts)
assert all('Mig18 Level' in (a.note or '') for a in acts)
ok('activity summary/note clearly name the conflicting level and the other job position')

# ── Level 0 ("not in the sales hierarchy") never triggers a flag, however many share it ──
Job.create({'name': 'Mig18 Zero A', 'hierarchy_level': 0})
Job.create({'name': 'Mig18 Zero B', 'hierarchy_level': 0})
Job.create({'name': 'Mig18 Zero C', 'hierarchy_level': 0})
before3 = env['mail.activity'].search_count([('res_model', '=', 'hr.job')])
mig.migrate(env.cr, '19.0.2.1.17')
after3 = env['mail.activity'].search_count([('res_model', '=', 'hr.job')])
assert after3 == before3, (before3, after3)  # already flagged the level-33 pair once; re-running adds no more
ok('level 0 never gets flagged, and re-running the migration does not duplicate existing activities beyond the first pass')

env.cr.rollback()
print()
print('=== HIERARCHY LEVEL MIGRATION (19.0.2.1.18) TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
