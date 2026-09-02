# Functional test: multi-company support (v19.0.2.1.94)
#
# What this proves, in order:
#   1. a single-company database behaves exactly as it did before — every
#      already-configured ir.config_parameter account still resolves
#   2. a company's own setting wins over the global one
#   3. a globally-configured account belonging to ANOTHER company is refused
#      rather than used (the bug this release exists to fix: company B was
#      posting into company A's accounts)
#   4. designation rate resolution picks this company's rule, not whichever
#      one the search reached first
#   5. the record rules actually isolate: a user in company B cannot read
#      company A's commission records
#   6. an employee's commission balance is their own company's money only
env = env  # noqa
from odoo.exceptions import AccessError

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

ICP = env['ir.config_parameter'].sudo()
Company = env['res.company'].sudo()
Account = env['account.account'].sudo()
Journal = env['account.journal'].sudo()

company_a = env.company
company_b = Company.create({'name': 'MC Test Company B'})

# ── 1. single company still resolves the legacy global setting ─────────
legacy_account = Account.search([('account_type', '=', 'expense')], limit=1)
assert legacy_account, 'no expense account in company A to test with'
ICP.set_param('installment_management.commission_expense_account_id', legacy_account.id)
resolved = company_a._installment_config_record(
    'installment_management.commission_expense_account_id', 'account.account')
assert resolved == legacy_account, 'legacy global value stopped resolving: %s' % resolved
ok('legacy ir.config_parameter value still resolves for its own company')

# ── 2. the company's own field wins ────────────────────────────────────
own_account = Account.create({
    'name': 'MC Commission Expense A', 'code': 'MCEXPA',
    'account_type': 'expense', 'company_ids': [(6, 0, [company_a.id])],
})
company_a.installment_commission_expense_account_id = own_account.id
resolved = company_a._installment_config_record(
    'installment_management.commission_expense_account_id', 'account.account')
assert resolved == own_account, 'company field did not win over the global value'
ok("the company's own setting wins over the system-wide one")

# ── 3. another company's account is refused, not handed over ───────────
company_a.installment_commission_expense_account_id = False
resolved_b = company_b._installment_config_record(
    'installment_management.commission_expense_account_id', 'account.account')
assert not resolved_b, (
    'company B was handed company A account %s — this is the cross-company '
    'posting bug' % resolved_b)
ok("another company's globally-configured account is refused")

b_account = Account.create({
    'name': 'MC Commission Expense B', 'code': 'MCEXPB',
    'account_type': 'expense', 'company_ids': [(6, 0, [company_b.id])],
})
company_b.installment_commission_expense_account_id = b_account.id
assert company_b._installment_config_record(
    'installment_management.commission_expense_account_id',
    'account.account') == b_account
ok('company B resolves its own account once configured')

# ── 4. designation rate resolution is company-scoped ───────────────────
Job = env['hr.job'].sudo()
Rule = env['designation.commission.rule'].sudo()
job = Job.search([], limit=1) or Job.create({'name': 'MC Designation'})
rule_a = Rule.create({'designation_level_id': job.id, 'company_id': company_a.id})
rule_b = Rule.create({'designation_level_id': job.id, 'company_id': company_b.id})

found_a = Rule.find_rule(job, False, company=company_a)
found_b = Rule.find_rule(job, False, company=company_b)
assert found_a == rule_a, 'company A resolved %s, expected its own rule' % found_a
assert found_b == rule_b, 'company B resolved %s, expected its own rule' % found_b
ok('find_rule returns each company its own designation rule')

rule_b.active = False
shared = Rule.create({'designation_level_id': job.id, 'company_id': False})
found_b = Rule.find_rule(job, False, company=company_b)
assert found_b == shared, (
    'with no company rule, company B should fall back to the shared rule, got %s'
    % found_b)
assert found_b != rule_a, "company B fell back to company A's rule"
ok('a company with no rule of its own falls back to the SHARED rule, never another company\'s')

# ── 5. the record rules isolate ────────────────────────────────────────
emp_a = env['hr.employee'].sudo().create({
    'name': 'MC Employee A', 'company_id': company_a.id, 'enable_commission': True})
emp_b = env['hr.employee'].sudo().create({
    'name': 'MC Employee B', 'company_id': company_b.id, 'enable_commission': True})
partner = env['res.partner'].sudo().create({'name': 'MC Customer'})

def make_commission(employee, company, amount):
    return env['commission.record'].sudo().create({
        'employee_id': employee.id, 'partner_id': partner.id,
        'company_id': company.id, 'commission_type': 'direct',
        'base_amount': amount * 10, 'commission_amount': amount,
        'state': 'approved',
    })

com_a = make_commission(emp_a, company_a, 1000.0)
com_b = make_commission(emp_b, company_b, 500.0)

user_b = env['res.users'].sudo().create({
    'name': 'MC User B', 'login': 'mc_user_b',
    'company_id': company_b.id, 'company_ids': [(6, 0, [company_b.id])],
    'group_ids': [(4, env.ref('installment_management.group_installment_manager').id)],
})
visible = env['commission.record'].with_user(user_b).search([('id', 'in', (com_a + com_b).ids)])
assert com_b in visible, 'company B user cannot see their own commission'
assert com_a not in visible, (
    'company B user can read company A commission %s — isolation is not working'
    % com_a)
ok('a user in company B cannot read company A commission records')

# ── 6. balances are the employee's own company only ────────────────────
# Deliberately stamp a company-A commission onto the company-B employee: the
# balance must ignore it, because that money is not company B's to pay.
stray = make_commission(emp_b, company_a, 9999.0)
totals = env['commission.record'].sudo()._read_balance_totals([emp_b.id])
earned = totals[emp_b.id]['earned']
assert abs(earned - 500.0) < 0.01, (
    'company B employee earned %.2f — the company A row leaked in' % earned)
ok("an employee's balance counts only their own company's commission")

mixed = env['commission.record'].sudo()._read_balance_totals([emp_a.id, emp_b.id])
assert abs(mixed[emp_a.id]['earned'] - 1000.0) < 0.01, mixed[emp_a.id]
assert abs(mixed[emp_b.id]['earned'] - 500.0) < 0.01, mixed[emp_b.id]
ok('a mixed-company batch reads each employee against their own company')

print('\n%d/%d PASSED' % (len(PASS), len(PASS)))
