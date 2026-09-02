# -*- coding: utf-8 -*-
"""
Step 23 — one human, one contact: link each agent to the customer they already are

The business rule, from the owner: **to become an agent you must first be a
customer.** The company then decides whether to make that customer an agent. So
the same person legitimately exists in `secus` AND in `agent`, and in Odoo they
must be ONE partner — otherwise an agent's own plans, payments and commission
never meet on one record.

WHICH KEY, AND WHY — every candidate was measured on this data, not assumed:

  `xnid`   **REJECTED.** It is not a National ID. The owner said his developer
           filled it with generated numbers, and the data agrees: lengths run
           from 2 to 20 digits (a real Bangladeshi NID is 10, 13 or 17), and
           **277 customer values are shared by more than one customer** —
           `3720569304` alone belongs to four different people. An earlier
           version of this step matched on it and produced 217 links that could
           not be trusted; they were reversed.
  email    Unusable: 2 agents and 42 customers have one, and NOT ONE address
           appears in both sets.
  mobile   **The key.** 299 numbers appear in both sets; 152 are exactly one
           agent to one customer. But a mobile is shared inside a family and
           across joint accounts ("Abdul Jalil & Gong"), so it is never enough
           on its own.
  name     Never alone. This project already stamped the wrong Md. Yousuf with
           another man's customer ID — two different men, same name.

THE RULE: **same mobile AND the same name.** Both, together. Names are
normalised first (lowercased, punctuation dropped, and the honorifics and
joint-account suffixes this data is full of — Md., Mr., Alhaj, "& Gong",
"Group" — removed), so "Md. Abdul Matin" and "Abdul Matin & Gong" compare as
the same person.

Everything the rule does not settle is written to a CSV for a human. 700-odd
rows is reviewable; a wrong merge is not undoable.
"""
import csv
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
REPORT = os.environ.get('A2Z_REJECTS', '/tmp') + '/a2z_agent_customer_review.csv'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Partner = env['res.partner'].sudo()
Emp = env['hr.employee'].sudo()

COMPANY_WORDS = ('company', 'share holder', 'head office')
# above this many same-name accounts on one mobile, ask a human instead
MANY = int(os.environ.get('A2Z_MANY_ACCOUNTS', '5'))
# Honorifics and joint-account words, dropped before names are compared.
# The female forms matter as much as the male ones: "Mst . Masuda Thakur"
# (employee) and "Mosammat Masuda Thakur" (customer) are one woman, and
# leaving Mst/Mosammat in made them look like two people.
STOP = {
    # male honorifics
    'md', 'mr', 'mohammad', 'muhammad', 'mohd', 'alhaj', 'alhajj', 'hajj',
    'alhaz', 'hazi', 'haji', 'janab',
    # female honorifics — Mst., Most., Mosammat, Musammat all mean the same
    'mrs', 'ms', 'miss', 'mst', 'most', 'mosammat', 'musammat', 'mossammat',
    'most', 'srimati', 'sreemoti',
    # joint-account and filler words
    'gong', 'gonj', 'gonh', 'gang', 'and', 'group', 'late', 'others',
}


def digits(value):
    out = re.sub(r'\D', '', value or '')
    if len(out) > 11 and out.startswith('88'):
        out = out[2:]
    return out if len(out) >= 10 else ''


def norm(name):
    """The comparable form of a name: no honorifics, no joint-account suffix,
    no punctuation, words sorted so 'Abdul Matin' == 'Matin Abdul'."""
    parts = re.split(r'[^a-z]+', (name or '').lower())
    return ' '.join(sorted(p for p in parts if len(p) > 1 and p not in STOP))


customers = Partner.search([('maryland_customer_id', '!=', False)])
by_mobile = defaultdict(list)
for partner in customers:
    key = digits(partner.phone)
    if key:
        by_mobile[key].append(partner)
print('customers: %s | employees: %s'
      % ('{:,}'.format(len(customers)), '{:,}'.format(Emp.search_count([]))))

link, review = [], []
for emp in Emp.search([]):
    name = emp.name or ''
    if any(word in name.lower() for word in COMPANY_WORDS):
        review.append((emp, None, 'company account, not a person'))
        continue
    mobile = digits(emp.work_phone) or digits(emp.mobile_phone)
    if not mobile:
        review.append((emp, None, 'employee has no mobile'))
        continue
    hits = by_mobile.get(mobile, [])
    if not hits:
        review.append((emp, None, 'mobile matches no customer'))
        continue
    same_name = [p for p in hits if norm(p.name) == norm(name)]
    if len(same_name) == 1:
        link.append((emp, same_name[0], 'mobile + same name'))
    elif len(same_name) > 1:
        # One person genuinely holds several customer accounts — one per plot.
        # But a HANDFUL is a buyer; fifty is a warning. "Abdus Salam" matched 52
        # accounts on one mobile, which is what it looks like when an agent
        # registers customers under his OWN number. A few, link the earliest; a
        # crowd, let a human look.
        if len(same_name) <= MANY:
            link.append((emp, min(same_name, key=lambda p: p.id),
                         'mobile + same name (%d accounts)' % len(same_name)))
        else:
            review.append((emp, min(same_name, key=lambda p: p.id),
                           'mobile + name match %d customer accounts — likely the '
                           'agent\'s own number on customers he registered'
                           % len(same_name)))
    else:
        review.append((emp, hits[0] if len(hits) == 1 else None,
                       'mobile matches %d customer(s) but the name differs' % len(hits)))

print('')
counts = defaultdict(int)
for _e, _p, why in link:
    counts[why.split(' (')[0]] += 1
for why, n in sorted(counts.items(), key=lambda kv: -kv[1]):
    print('   %-46s %8s' % (why, '{:,}'.format(n)))
print('   %-46s %8s' % ('TOTAL to link', '{:,}'.format(len(link))))
print('   %-46s %8s' % ('needing a human decision', '{:,}'.format(len(review))))
why_counts = defaultdict(int)
for _e, _p, why in review:
    why_counts[why.split(' but')[0].split(' matches')[0]] += 1
for why, n in sorted(why_counts.items(), key=lambda kv: -kv[1]):
    print('      %-43s %8s' % (why, '{:,}'.format(n)))

print('')
print('first ten links:')
for emp, partner, why in link[:10]:
    print('   %-26s -> %-12s %-28s (%s)'
          % (emp.name[:26], partner.maryland_customer_id, (partner.name or '')[:28], why))

# ── reverse anything the OLD, NID-based rule linked that this rule does not ──
correct = {emp.id: partner.id for emp, partner, _ in link}
wrongly_linked = []
for emp in Emp.search([('work_contact_id.maryland_customer_id', '!=', False)]):
    if correct.get(emp.id) != emp.work_contact_id.id:
        wrongly_linked.append(emp)
print('')
print('links made by the rejected NID rule that this rule does NOT support: %s'
      % '{:,}'.format(len(wrongly_linked)))

fixed = relinked = restored = 0
if not DRY:
    # Give each wrongly-linked employee their own contact back. The partner
    # archived earlier carries the employee's name and no customer id, so it
    # can be un-archived; if it cannot be found, a fresh one is created —
    # which is what Odoo itself does for a new employee.
    # Every record gets its own savepoint. Without one, a single failing row
    # aborts the whole transaction and every statement after it dies with
    # "current transaction is aborted" — which is exactly what happened here,
    # and it hides the real error behind a hundred fake ones.
    problems = {}
    for emp in wrongly_linked:
        try:
            with env.cr.savepoint():
                own = Partner.with_context(active_test=False).search(
                    [('name', '=', emp.name), ('maryland_customer_id', '=', False),
                     ('active', '=', False)], limit=1)
                if own:
                    own.active = True
                    restored += 1
                else:
                    own = Partner.create({'name': emp.name})
                emp.work_contact_id = own.id
                fixed += 1
        except Exception as exc:
            key = '%s: %s' % (type(exc).__name__, str(exc).split('\n')[0][:110])
            problems[key] = problems.get(key, 0) + 1
    env.cr.commit()
    for key, n in sorted(problems.items(), key=lambda kv: -kv[1])[:5]:
        print('   undo problem  %5s x %s' % ('{:,}'.format(n), key))

    problems = {}
    for emp, partner, _why in link:
        if emp.work_contact_id.id == partner.id:
            continue
        old = emp.work_contact_id
        try:
            with env.cr.savepoint():
                emp.work_contact_id = partner.id
                relinked += 1
        except Exception as exc:
            key = '%s: %s' % (type(exc).__name__, str(exc).split('\n')[0][:110])
            problems[key] = problems.get(key, 0) + 1
            continue
        # retire the duplicate, but only when nothing else points at it
        if old and not old.maryland_customer_id:
            env.cr.execute("SELECT count(*) FROM account_move_line WHERE partner_id = %s", (old.id,))
            used = env.cr.fetchone()[0]
            env.cr.execute("SELECT count(*) FROM account_move WHERE partner_id = %s", (old.id,))
            used += env.cr.fetchone()[0]
            if not used and not old.child_ids:
                try:
                    with env.cr.savepoint():
                        old.active = False
                except Exception:
                    pass
    env.cr.commit()
    env.invalidate_all()
    for key, n in sorted(problems.items(), key=lambda kv: -kv[1])[:5]:
        print('   link problem  %5s x %s' % ('{:,}'.format(n), key))

try:
    with open(REPORT, 'w', newline='', encoding='utf-8') as handle:
        writer = csv.writer(handle)
        writer.writerow(['employee_id', 'employee', 'agent_code', 'employee_mobile',
                         'possible_customer', 'possible_customer_name', 'why_not_linked'])
        for emp, partner, why in review:
            writer.writerow([emp.id, emp.name, emp.legacy_agent_code or '',
                             emp.work_phone or '',
                             partner.maryland_customer_id if partner else '',
                             partner.name if partner else '', why])
    print('review list: %s (%s rows)' % (REPORT, '{:,}'.format(len(review))))
except Exception as exc:
    print('could not write the review list: %s' % exc)

print('')
print('wrong NID links undone   : %s (%s partners un-archived)'
      % ('{:,}'.format(fixed), '{:,}'.format(restored)))
print('linked on mobile + name  : %s' % '{:,}'.format(relinked))
env.cr.execute("""
    SELECT count(*) FROM hr_employee e JOIN res_partner p ON p.id = e.work_contact_id
     WHERE p.maryland_customer_id IS NOT NULL
""")
print('employees sharing a contact with their customer record: %s'
      % '{:,}'.format(env.cr.fetchone()[0]))
print('control: %s' % '{:,}'.format(len(link)))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    print('\nCOMMITTED')
