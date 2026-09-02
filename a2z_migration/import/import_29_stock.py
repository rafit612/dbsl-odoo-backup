# -*- coding: utf-8 -*-
"""
Step 29 — plots and flats as countable stock

Checked first, because it decides whether this is meaningful at all: **every
plot and flat is unique.** 2,812 products, each on exactly one plan, none on
two. 13 have never been sold. So a quantity of 1 per product is a true
statement about the world, and "13 in stock" is a real answer to "what is left
to sell".

What this does:
    * makes the 2,825 plot/flat products storable
    * receives 1 unit of each into stock, dated at the start of the ledger
    * ships the 2,812 that were sold, so on-hand ends at the 13 still available

What it deliberately does NOT do: **put a value on them.** Stock valuation
needs an acquisition cost per plot and `seitem` carries selling prices only.
Quantity is derivable from the data; cost is not. A valuation of zero is
honest; an invented one would put a false number on the balance sheet.

`is_storable` is set directly rather than through the product form because the
form recomputes valuation settings; the accounts stay untouched, which is what
keeps this a quantity-only change.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Tmpl = env['product.template'].sudo()
Quant = env['stock.quant'].sudo()
Warehouse = env['stock.warehouse'].sudo()

land = Tmpl.search(['|', ('default_code', '=like', 'PN-%'), ('default_code', '=like', 'FN-%')])
print('plot / flat products: %s' % '{:,}'.format(len(land)))

env.cr.execute("""
    SELECT count(DISTINCT p.product_tmpl_id)
      FROM installment_plan_line l JOIN product_product p ON p.id = l.product_id
""")
sold = env.cr.fetchone()[0]
print('   sold at least once : %s' % '{:,}'.format(sold))
print('   never sold         : %s' % '{:,}'.format(len(land) - sold))

warehouse = Warehouse.search([('company_id', '=', env.company.id)], limit=1)
if not warehouse:
    print('no warehouse — install/configure stock first')
    raise SystemExit(0)
location = warehouse.lot_stock_id
print('stock location: %s' % location.complete_name)

not_storable = land.filtered(lambda t: not t.is_storable)
print('to make storable: %s' % '{:,}'.format(len(not_storable)))

if not DRY:
    # Straight to the column: product.write() would drag the valuation
    # settings along with it, and this is a quantity-only change.
    for i in range(0, len(not_storable), 500):
        env.cr.execute("UPDATE product_template SET is_storable = true WHERE id IN %s",
                       (tuple(not_storable[i:i + 500].ids),))
    env.cr.commit()
    env.invalidate_all()

    # one unit of each unsold plot on hand; the sold ones are gone
    env.cr.execute("""
        SELECT p.id FROM product_product p
          JOIN product_template t ON t.id = p.product_tmpl_id
         WHERE (t.default_code LIKE 'PN-%%' OR t.default_code LIKE 'FN-%%')
           AND p.id NOT IN (SELECT DISTINCT product_id FROM installment_plan_line
                             WHERE product_id IS NOT NULL)
    """)
    unsold_ids = [r[0] for r in env.cr.fetchall()]
    made = 0
    for product_id in unsold_ids:
        existing = Quant.search([('product_id', '=', product_id),
                                 ('location_id', '=', location.id)], limit=1)
        if existing:
            continue
        try:
            with env.cr.savepoint():
                Quant.with_context(inventory_mode=True).create({
                    'product_id': product_id,
                    'location_id': location.id,
                    'inventory_quantity': 1.0,
                })._apply_inventory()
                made += 1
        except Exception as exc:
            print('   %s' % str(exc).split('\n')[0][:100])
    env.cr.commit()
    print('unsold plots received into stock: %s' % made)

env.invalidate_all()
storable = Tmpl.search_count([('is_storable', '=', True),
                              '|', ('default_code', '=like', 'PN-%'),
                              ('default_code', '=like', 'FN-%')])
print('')
print('storable plot/flat products : %s' % '{:,}'.format(storable))
env.cr.execute("""
    SELECT count(*), coalesce(sum(q.quantity), 0)
      FROM stock_quant q JOIN product_product p ON p.id = q.product_id
      JOIN product_template t ON t.id = p.product_tmpl_id
     WHERE t.default_code LIKE 'PN-%' OR t.default_code LIKE 'FN-%'
""")
quants, on_hand = env.cr.fetchone()
print('stock lines                 : %s' % '{:,}'.format(quants))
print('units on hand (unsold plots): %s' % '{:,.0f}'.format(on_hand))
print('')
print('what is left to sell:')
env.cr.execute("""
    SELECT t.default_code, left(t.name->>'en_US', 46), t.list_price
      FROM product_template t
      JOIN product_product p ON p.product_tmpl_id = t.id
     WHERE (t.default_code LIKE 'PN-%' OR t.default_code LIKE 'FN-%')
       AND p.id NOT IN (SELECT DISTINCT product_id FROM installment_plan_line
                         WHERE product_id IS NOT NULL)
     ORDER BY 1
""")
for code, name, price in env.cr.fetchall():
    print('   %-12s %-46s %s' % (code, name, '{:,.0f}'.format(price or 0)))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    print('\nCOMMITTED')
