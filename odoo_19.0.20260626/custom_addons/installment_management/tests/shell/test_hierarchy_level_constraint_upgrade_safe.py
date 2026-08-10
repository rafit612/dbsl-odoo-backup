# Regression test: hr.job._check_hierarchy_level_unique must NEVER block a
# module install/upgrade (v19.0.2.1.20 fix).
#
# Real production incident (2026-08-04): this module's own default data
# (data/investment_data.xml, noupdate="0") re-syncs "Chairman" at
# hierarchy_level=1 on EVERY upgrade. Production already had an unrelated
# "Company" job manually created at level 1 too. The moment the v19.0.2.1.18
# uniqueness constraint shipped, upgrading became permanently impossible on
# that server — ParseError during data loading, button_immediate_upgrade
# failed outright. Fixed by skipping the constraint whenever
# `env.registry.ready` is False (module install/upgrade in progress) —
# it must still fully apply to live admin edits via the UI/API afterward.
#
# Run on the scratch DB via odoo shell; rolls back (except the final
# subprocess check, which is read-only against the same scratch DB).
env = env  # noqa
from odoo.exceptions import ValidationError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

Job = env['hr.job'].sudo()

# ── Reproduce: a duplicate at level 1 already exists (like "Company" on
#    production, colliding with this module's "Chairman" default) ──
dupe = Job.create({'name': 'Upgrade-Safe Dupe Sim', 'hierarchy_level': 45})
env.cr.execute("UPDATE hr_job SET hierarchy_level = 1 WHERE id = %s", (dupe.id,))
env.invalidate_all()
ok('setup: a duplicate job now sits at hierarchy_level 1 (simulating pre-existing production data)')

# ── During install/upgrade (registry not ready): the constraint must be a no-op ──
env.registry.ready = False
try:
    Job.browse(dupe.id).write({'hierarchy_level': 1})  # simulates the XML data resync re-writing Chairman
    ok('write to an already-duplicated level SUCCEEDS while registry.ready is False (module load in progress)')
finally:
    env.registry.ready = True

# ── After load completes (registry ready again): the constraint fully applies to live edits ──
guard = False
try:
    with env.cr.savepoint():
        Job.create({'name': 'Upgrade-Safe Live Admin Attempt', 'hierarchy_level': 1})
except ValidationError:
    guard = True
env.invalidate_all()
assert guard
ok('once registry.ready is True again, a live admin create at the same duplicate level is still BLOCKED')

guard2 = False
try:
    with env.cr.savepoint():
        Job.browse(dupe.id).write({'name': 'Upgrade-Safe Dupe Sim Renamed'})  # touches the row again, live
except ValidationError:
    guard2 = True
env.invalidate_all()
# Renaming alone doesn't touch hierarchy_level/company_id, so the constraint
# (which only depends on those two fields) does NOT re-fire — confirms the
# guard isn't accidentally over-broad either.
assert not guard2
ok('an unrelated live write (e.g. renaming) that never touches hierarchy_level/company_id is unaffected')

env.cr.rollback()
print()
print('=== HIERARCHY LEVEL CONSTRAINT UPGRADE-SAFETY TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
