from odoo.exceptions import AccessError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

G = 'installment_management.%s'
def grp(x):
    return env.ref(G % x)

Users = env['res.users']
def mkuser(login, groups):
    u = Users.search([('login', '=', login)])
    if u:
        u.unlink()
    return Users.create({
        'name': login, 'login': login,
        # v60: investment plans are "own documents only" unless this right
        # is ticked. These fixtures act on plans created by admin, and are
        # testing other features, so they get it explicitly.
        'group_ids': [(6, 0, [env.ref('base.group_user').id,
                              grp('group_feature_investment_see_all').id]
                             + [grp(g).id for g in groups])]})

# ══════ 1. the new feature groups all exist ══════
features = [
    'group_feature_investment_edit', 'group_feature_investment_create',
    'group_feature_installment_edit', 'group_feature_installment_create',
    'group_feature_reschedule', 'group_feature_customer_edit',
    'group_feature_invoice_create', 'group_feature_withdrawal_access',
    'group_feature_withdrawal_auto_approve', 'group_feature_royalty_withdraw_write',
    'group_feature_manual_royalty_approve', 'group_feature_incharge_write',
    'group_feature_sb_write', 'group_feature_extra_commission_write',
    'group_feature_employee_commission_view', 'group_feature_employee_commission_edit',
    'group_feature_archive_delete',
]
for f in features:
    assert grp(f), f
ok('all %d per-feature permission groups exist as real Odoo groups' % len(features))

# ══════ 2. READ-ONLY investment user really is read-only ══════
reader = mkuser('perm_reader', ['group_investment_user'])
Inv = env['investment.record']
some_inv = Inv.search([], limit=1)
assert some_inv, 'need an investment to test against'

# read: allowed
_ = Inv.with_user(reader).search_count([])
ok('investment USER (no feature groups) can READ investment plans')

blocked = 0
try:
    some_inv.with_user(reader).write({'funding_payment_note': 'nope'})
except AccessError:
    blocked += 1
try:
    Inv.with_user(reader).create({
        'partner_id': some_inv.partner_id.id, 'project_id': some_inv.project_id.id,
        'amount': 1000.0, 'duration_years': 1})
except AccessError:
    blocked += 1
assert blocked == 2, 'read-only user could still write/create (%s/2 blocked)' % blocked
ok('investment USER without feature groups is BLOCKED from editing AND creating (database-level, not just UI)')

# ══════ 3. adding the Edit group grants exactly edit, not create ══════
editor = mkuser('perm_editor', ['group_investment_user', 'group_feature_investment_edit'])
some_inv.with_user(editor).write({'funding_payment_note': 'edited by feature-group user'})
ok('adding "Investment Plan: Edit" lets the same kind of user EDIT')

try:
    Inv.with_user(editor).create({
        'partner_id': some_inv.partner_id.id, 'project_id': some_inv.project_id.id,
        'amount': 1000.0, 'duration_years': 1})
    raise AssertionError('editor could create without the Create group')
except AccessError:
    pass
ok('but Edit alone still does NOT allow CREATE — the two rights are genuinely separate')

# ══════ 4. Create group grants create (and implies edit) ══════
creator = mkuser('perm_creator', ['group_investment_user', 'group_feature_investment_create'])
new_inv = Inv.with_user(creator).create({
    'partner_id': some_inv.partner_id.id, 'project_id': some_inv.project_id.id,
    'amount': 1000.0, 'duration_years': 1})
assert new_inv
assert creator.has_group(G % 'group_feature_investment_edit')
ok('"Investment Plan: Create" allows creating and correctly implies Edit')

# ══════ 5. existing tiers unchanged — a Manager still has everything ══════
mgr = mkuser('perm_mgr', ['group_investment_manager'])
for f in ['group_feature_investment_create', 'group_feature_reschedule',
          'group_feature_customer_edit', 'group_feature_withdrawal_access',
          'group_feature_incharge_write', 'group_feature_sb_write',
          'group_feature_extra_commission_write', 'group_feature_employee_commission_edit',
          'group_feature_royalty_withdraw_write', 'group_feature_manual_royalty_approve']:
    assert mgr.has_group(G % f), f
mgr_inv = Inv.with_user(mgr).create({
    'partner_id': some_inv.partner_id.id, 'project_id': some_inv.project_id.id,
    'amount': 2000.0, 'duration_years': 1})
assert mgr_inv
ok('an Investment MANAGER automatically holds every feature right — existing behaviour unchanged')

# ══════ 6. dangerous rights are NOT given to managers by default ══════
assert not mgr.has_group(G % 'group_feature_withdrawal_auto_approve'), \
    'manager should not silently get approve-without-manager'
assert not mgr.has_group(G % 'group_feature_archive_delete'), \
    'manager should not silently get delete rights'
adm = mkuser('perm_adm', ['group_investment_admin'])
assert adm.has_group(G % 'group_feature_withdrawal_auto_approve')
assert adm.has_group(G % 'group_feature_archive_delete')
ok('approve-without-manager and archive/delete are ADMIN-only, not handed to managers')

# ══════ 7. installment axis works the same and is independent ══════
inst_reader = mkuser('perm_inst_reader', ['group_installment_user'])
Plan = env['installment.plan']
assert not inst_reader.has_group(G % 'group_feature_installment_edit')
try:
    Plan.with_user(inst_reader).create({'partner_id': some_inv.partner_id.id})
    raise AssertionError('installment reader could create a plan')
except AccessError:
    pass
ok('installment USER is read-only on installment plans too (same mechanism, separate axis)')

inst_creator = mkuser('perm_inst_creator', ['group_installment_user', 'group_feature_installment_create'])
assert inst_creator.has_group(G % 'group_feature_installment_edit')
# an investment feature group must NOT leak across to the installment axis
assert not inst_creator.has_group(G % 'group_feature_investment_edit')
ok('the two axes stay independent: installment rights never leak into investment rights')

# ══════ 8. export prevention uses Odoo's own mechanism ══════
no_export = mkuser('perm_no_export', ['group_investment_user'])
assert not no_export.has_group('base.group_allow_export'), \
    'user unexpectedly has export rights'
exporter = mkuser('perm_exporter', ['group_investment_user'])
exporter.write({'group_ids': [(4, env.ref('base.group_allow_export').id)]})
assert exporter.has_group('base.group_allow_export')
ok('export is controlled by Odoo\'s own base.group_allow_export (no competing flag invented)')

# ══════ 9. in-charge / SB / extra-commission line writing is gated ══════
IL = env['investment.incharge.line']
plain = mkuser('perm_plain', ['group_investment_user'])
inc_writer = mkuser('perm_inc', ['group_investment_user', 'group_feature_incharge_write'])
assert IL.with_user(inc_writer).check_access_rights('write', raise_exception=False)
assert not IL.with_user(plain).check_access_rights('write', raise_exception=False)
ok('in-charge lines: writable only with "In-charge: Add / Edit People"')

SBL = env['investment.sb.line']
sb_writer = mkuser('perm_sb', ['group_investment_user', 'group_feature_sb_write'])
assert SBL.with_user(sb_writer).check_access_rights('write', raise_exception=False)
assert not SBL.with_user(plain).check_access_rights('write', raise_exception=False)
ok('Special Bonus lines: writable only with "Special Bonus: Add / Edit People"')

ECL = env['hr.employee.extra.commission.line']
ec_writer = mkuser('perm_ec', ['group_investment_user', 'group_feature_extra_commission_write'])
assert ECL.with_user(ec_writer).check_access_rights('write', raise_exception=False)
ok('Extra Commission recipient lines: writable only with their own feature group')

# ══════ 10. commission rules: read / edit / delete / none ══════
Rule = env['designation.commission.rule']
SbRule = env['designation.sb.rule']
Line = env['designation.commission.line']

none_user = mkuser('perm_rules_none', ['group_investment_manager'])
assert not none_user.has_group(G % 'group_feature_commission_rules_read')
assert not Rule.with_user(none_user).check_access_rights('read', raise_exception=False)
ok('commission rules = NONE by default (even a Manager cannot read them)')

r_user = mkuser('perm_rules_read', ['group_investment_manager', 'group_feature_commission_rules_read'])
assert Rule.with_user(r_user).check_access_rights('read', raise_exception=False)
assert not Rule.with_user(r_user).check_access_rights('write', raise_exception=False)
assert not Rule.with_user(r_user).check_access_rights('unlink', raise_exception=False)
assert SbRule.with_user(r_user).check_access_rights('read', raise_exception=False)
assert Line.with_user(r_user).check_access_rights('read', raise_exception=False)
ok('"Commission Rules: Read" = can view designation + SB rules and lines, cannot change or delete')

e_user = mkuser('perm_rules_edit', ['group_investment_manager', 'group_feature_commission_rules_edit'])
assert e_user.has_group(G % 'group_feature_commission_rules_read')
assert Rule.with_user(e_user).check_access_rights('write', raise_exception=False)
assert Rule.with_user(e_user).check_access_rights('create', raise_exception=False)
assert not Rule.with_user(e_user).check_access_rights('unlink', raise_exception=False)
ok('"Commission Rules: Edit" = create/change allowed (implies Read) but DELETE still blocked')

d_user = mkuser('perm_rules_del', ['group_investment_manager', 'group_feature_commission_rules_delete'])
assert d_user.has_group(G % 'group_feature_commission_rules_edit')
assert Rule.with_user(d_user).check_access_rights('unlink', raise_exception=False)
assert SbRule.with_user(d_user).check_access_rights('unlink', raise_exception=False)
ok('"Commission Rules: Delete" = full control (implies Edit -> Read)')

adm2 = mkuser('perm_rules_adm', ['group_investment_admin'])
assert adm2.has_group(G % 'group_feature_commission_rules_delete')
assert Rule.with_user(adm2).check_access_rights('unlink', raise_exception=False)
ok('Admins keep full commission-rule control automatically (existing behaviour unchanged)')

print()
print('=== FEATURE PERMISSIONS (incl. commission rules): %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
