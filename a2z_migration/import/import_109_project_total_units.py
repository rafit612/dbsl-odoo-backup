# -*- coding: utf-8 -*-
"""
Step 109 — set project.total_units from the plots the project actually holds

`project.project.total_units` is a stored column the migration never
populated: it is 0 on all five projects. `units_sold` computes correctly —
34 + 2,764 + 11 + 3 = 2,812 — so the dashboard's Sell-through Rate was
dividing a right numerator by a missing denominator and reporting 0.0% on an
estate that is almost entirely sold.

The number of units in a project is not a figure anyone has to supply: it is
how many plot/flat products are classified into it. That is what this writes.

`capital_target` is deliberately left alone. It is a business target nobody
has given us, and inventing one would make "Capital Raised — 0.0% of target"
into a confident lie instead of an obvious gap.

Writes one integer per project. No money, no schedule, no ledger.
"""
import os

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Project = env['project.project'].sudo()
Product = env['product.template'].sudo()
projects = Project.search([('is_real_estate', '=', True)])

print('%-34s %8s %8s %8s' % ('project', 'was', 'products', 'sold'))
for project in projects:
    products = Product.search_count([('real_estate_project_id', '=', project.id)])
    was = project.total_units
    print('%-34s %8s %8s %8s' % (project.display_name[:34], was, products,
                                 project.units_sold))
    if products and products != was:
        project.total_units = products

env.flush_all()
print('')
print('after:')
total_units = total_sold = 0
for project in projects:
    total_units += project.total_units
    total_sold += project.units_sold
    pct = (100.0 * project.units_sold / project.total_units) if project.total_units else 0
    print('   %-34s %6s units  %6s sold  %5.1f%%'
          % (project.display_name[:34], project.total_units, project.units_sold, pct))
print('   %-34s %6s units  %6s sold  %5.1f%%'
      % ('ALL', total_units, total_sold,
         (100.0 * total_sold / total_units) if total_units else 0))

env.cr.execute("""
    SELECT round((sum(l.debit) - sum(l.credit))::numeric, 2)
      FROM account_move_line l JOIN account_move m ON m.id = l.move_id
     WHERE m.state = 'posted'""")
print('trial balance dr - cr: %s   (must be unchanged at 0)' % (env.cr.fetchone()[0] or 0))

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
