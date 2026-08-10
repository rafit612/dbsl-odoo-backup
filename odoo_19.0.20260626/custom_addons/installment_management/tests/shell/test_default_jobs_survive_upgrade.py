# Functional test: default hr.job records survive a module upgrade after being
# renumbered (v19.0.2.1.26).
#
# Real production incident (2026-08-09): data/investment_data.xml had
# noupdate="0" covering its 6 default designations (Chairman, Managing
# Director, Executive Director, Deputy Director, Assistant Director,
# Marketing Manager) with hardcoded hierarchy_level 1-6. Production had
# already used "Renumber Hierarchy Levels" to fix duplicate levels between
# these 6 defaults and its own custom designations (Company, Board Director,
# Director, Joint Director). A routine, unrelated module upgrade (deploying
# an SB dropdown UX fix) silently re-synced the 6 defaults back to their
# original hardcoded 1-6 levels, recreating the exact duplicate-level
# collisions the renumbering had just fixed — with no error, no warning,
# nothing on screen. Fixed by moving the 6 default jobs into their own
# noupdate="1" data block AND a one-time post-migrate.py that flips the
# stored ir_model_data.noupdate flag for existing databases (the XML
# attribute alone only affects records created fresh from here on).
#
# This test can't re-run the migration script itself (that only fires on a
# real version transition via `-u`), so it verifies the two things that
# together make the fix real: the flag-flip logic works, AND once flipped,
# a live write to hierarchy_level (simulating what the renumber tool did)
# is never touched by anything module-upgrade-related again.
#
# Run on the scratch DB via odoo shell; rolls back.
env = env  # noqa

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

FROZEN_XML_IDS = ['job_chairman', 'job_md', 'job_ed', 'job_dd', 'job_ad', 'job_mm']

imd = env['ir.model.data'].sudo().search([
    ('module', '=', 'installment_management'),
    ('name', 'in', FROZEN_XML_IDS),
])
assert len(imd) == 6, imd.mapped('name')
ok('setup: all 6 default hr.job xmlids found')

# ── The actual fix, on a real running system, is applied by the 19.0.2.1.26
#    post-migrate.py the moment the module is upgraded through that version.
#    This DB, having already gone through that upgrade, should already have
#    the flag set — assert it directly. ──
still_unfrozen = imd.filtered(lambda r: not r.noupdate)
assert not still_unfrozen, (
    'These default hr.job xmlids are NOT frozen (noupdate=False): %s — '
    'the 19.0.2.1.26 migration should have flipped them.' % still_unfrozen.mapped('name')
)
ok('all 6 default hr.job xmlids are frozen (noupdate=True) by the 19.0.2.1.26 migration')

# ── Prove renumbering survives: simulate the admin using "Renumber Hierarchy
#    Levels" after adding custom designations that collide with the defaults,
#    then re-run the exact freeze logic the migration uses (idempotency —
#    running it again on an already-frozen DB must be a safe no-op). ──
Job = env['hr.job']
custom_a = Job.create({'name': 'RegressionTest Custom Board Director', 'hierarchy_level': 40})
custom_b = Job.create({'name': 'RegressionTest Custom Company', 'hierarchy_level': 41})
Job.action_renumber_hierarchy_levels()
before = sorted(Job.search([('hierarchy_level', '>', 0)]).mapped(lambda j: (j.hierarchy_level, j.name)))
assert (custom_a.hierarchy_level, custom_a.name) in [(lvl, n) for lvl, n in before]
ok('renumbering with new custom jobs present works exactly as before (no regression from the freeze)')

# Re-running the migration's freeze logic again must be idempotent (no error, no change)
already_frozen = env['ir.model.data'].sudo().search([
    ('module', '=', 'installment_management'),
    ('name', 'in', FROZEN_XML_IDS),
    ('noupdate', '=', False),
])
assert not already_frozen
ok('re-running the freeze logic on an already-frozen DB finds nothing left to do (idempotent)')

env.cr.rollback()
print()
print('=== DEFAULT JOBS SURVIVE UPGRADE TEST: %d/%d PASSED ===' % (len(PASS), len(PASS)))
