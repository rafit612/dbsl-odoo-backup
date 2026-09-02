# -*- coding: utf-8 -*-
"""
Step 26 — "& Gong" is a GROUP: make it a company contact with its members under it

`Gong` (also Gonj, Gonh) is Bengali for a group. Land, plots and flats are
routinely bought by several people together, so one customer account stands for
several buyers — and the buyers' names are usually inside the account name,
comma separated:

    Abdul Jalil & Gong
    Md. Anwar Hossain, Sakira Khatun
    Rochsana Begum, Mohini Sarker, Taslima Akter, Md. Gias Uddin & Gong

1,349 of the 2,817 customers are groups like this: 1,114 say Gong, 300 carry
comma-separated names, and some hold a dozen buyers in a single account.

Per the owner: **the account keeps its name and becomes a COMPANY-type contact**
— treat the group the way a company with shareholders is treated — and the
individual buyers become people underneath it. Nothing is renamed and nothing
moves: the plans, invoices, schedule and payments all stay on the group account,
which is the party to the contract. The members are added so you can see WHO
owns the plot.

Parsing rules, kept deliberately conservative:
  * split on commas and on ` & ` / ` and `
  * drop the trailing Gong/Gonj/Gonh token — it means "and others", not a person
  * a fragment must contain at least two letters and look like a name to be
    kept; initials and stray punctuation are skipped
  * a member is only created when the group yields TWO OR MORE named people.
    A single name plus "& Gong" tells us others exist but not who they are, so
    the group is marked as a company and the one known buyer added, with the
    rest left honestly unknown rather than invented.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
LIMIT = int(os.environ.get('A2Z_GONG_LIMIT', '0'))
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Partner = env['res.partner'].sudo()

GROUP_WORD = re.compile(r'\b(gong|gonj|gonh|gang)\b', re.I)
SPLIT = re.compile(r'\s*(?:,|&|\band\b)\s*', re.I)
NOISE = re.compile(r'^[\s.,&-]*$')


def members(name):
    """The individual people named inside a group account name."""
    text = GROUP_WORD.sub('', name or '')
    out = []
    for part in SPLIT.split(text):
        part = re.sub(r'\s+', ' ', part).strip(' .,-')
        if NOISE.match(part) or len(re.sub(r'[^A-Za-z]', '', part)) < 3:
            continue
        if part.lower() in ('others', 'other', 'group'):
            continue
        out.append(part)
    return out


groups = Partner.search([
    ('maryland_customer_id', '!=', False),
    '|', '|', ('name', 'ilike', 'gong'), ('name', 'ilike', 'gonj'),
    '|', ('name', 'ilike', 'gonh'), ('name', 'like', ','),
], limit=LIMIT or None)
print('group-looking customer accounts: %s' % '{:,}'.format(len(groups)))

plan, single, skipped = [], [], 0
for partner in groups:
    people = members(partner.name)
    if len(people) >= 2:
        plan.append((partner, people))
    elif len(people) == 1 and GROUP_WORD.search(partner.name or ''):
        single.append((partner, people))
    else:
        skipped += 1

print('   with 2+ named buyers            : %s' % '{:,}'.format(len(plan)))
print('   one name + "Gong" (others unknown): %s' % '{:,}'.format(len(single)))
print('   nothing parseable               : %s' % '{:,}'.format(skipped))
print('   members to create               : %s'
      % '{:,}'.format(sum(len(p) for _g, p in plan) + sum(len(p) for _g, p in single)))

print('')
print('examples:')
for partner, people in (plan[:6] + single[:3]):
    print('   %-42s -> %s' % ((partner.name or '')[:42], ' | '.join(people[:6])))

created = promoted = existing = 0
if not DRY:
    for partner, people in plan + single:
        try:
            with env.cr.savepoint():
                if not partner.is_company:
                    # The group is the contracting party — a company-type
                    # contact, the way a company with shareholders is held.
                    partner.write({'is_company': True, 'company_type': 'company'})
                    promoted += 1
                have = {(child.name or '').strip().lower() for child in partner.child_ids}
                for person in people:
                    if person.strip().lower() in have:
                        existing += 1
                        continue
                    Partner.create({
                        'name': person,
                        'parent_id': partner.id,
                        'type': 'contact',
                        'is_company': False,
                        'function': 'Joint buyer',
                        'phone': partner.phone,
                        'comment': 'Joint buyer of %s, taken from the group '
                                   'account name.' % (partner.maryland_customer_id or partner.name),
                    })
                    created += 1
        except Exception as exc:
            print('   %s: %s' % (partner.name[:30], str(exc).split('\n')[0][:80]))
    env.cr.commit()
    env.invalidate_all()

print('')
print('groups turned into company contacts : %s' % '{:,}'.format(promoted))
print('joint buyers created                : %s' % '{:,}'.format(created))
print('already present                     : %s' % '{:,}'.format(existing))

env.cr.execute("""
    SELECT count(*) FILTER (WHERE is_company) AS companies,
           count(*) FILTER (WHERE parent_id IS NOT NULL) AS members
      FROM res_partner WHERE active
""")
companies, member_rows = env.cr.fetchone()
print('')
print('company contacts now : %s' % '{:,}'.format(companies))
print('people under a parent: %s' % '{:,}'.format(member_rows))

sample = Partner.search([('is_company', '=', True), ('child_ids', '!=', False),
                         ('maryland_customer_id', '!=', False)], limit=3)
for partner in sample:
    print('')
    print('   %s [%s]' % (partner.name, partner.maryland_customer_id))
    print('      plans: %s   invoices on the group: %s'
          % (len(partner.installment_plan_ids),
             env['account.move'].sudo().search_count(
                 [('partner_id', '=', partner.id), ('move_type', '=', 'out_invoice')])))
    for child in partner.child_ids:
        print('      member: %s' % child.name)

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    print('\nCOMMITTED')
