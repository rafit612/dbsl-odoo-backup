# -*- coding: utf-8 -*-
"""
Step 6 — seitem (2,791 plots) + flats (34) -> product.template

Land, plots and flats are products: each plot is sold once, so it is its own
product with its own code and price. No variants, no stock.

THE TRAP, confirmed against the data and by the owner's senior:
    seitem.xcolor  holds the ROAD NUMBER   ('03', '7/D')  -- not a colour
    seitem.xsize   holds the PLOT NUMBER   ('04', '08')   -- not a size
    seitem.xcat    holds the BLOCK         (Block-A..D)
    seitem.xbrand  holds the SECTOR        (Sector-1/A/B)
Mapping these by column name would load road numbers into a colour attribute
and destroy the identity of all 2,791 plots.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step, load, clean, as_float   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

Tmpl = env['product.template'].sudo()
step = Step(env, 'Step 6 — plots & flats (seitem/flats -> product.template)',
            'product.template', 'item')

# "Commercial" plots in xsource get the commercial type; everything else is a
# residential plot. Those are the only two values in the source.
TYPE_BY_SOURCE = {'Commercial': 'commercial_plot', 'General': 'residential_plot'}

n = seen = 0
codes = set()
for row in load('seitem'):
    n += 1
    code = clean(row.get('xitemcode'))
    if not code:
        step.reject('(no code)', 'item has no xitemcode', row)
        continue
    if code in codes:
        step.reject(code, 'duplicate xitemcode in the source', row)
        continue
    codes.add(code)

    block = clean(row.get('xcat'))        # Block-A .. Block-D
    sector = clean(row.get('xbrand'))     # Sector-1 / A / B
    road = clean(row.get('xcolor'))       # <-- ROAD, not colour
    plot = clean(row.get('xsize'))        # <-- PLOT NUMBER, not size
    name = clean(row.get('xdesc')) or clean(row.get('xlongdesc')) or code

    vals = {
        'name': name[:180],
        'default_code': code,
        'type': 'consu',
        'is_storable': False,
        'sale_ok': True,
        'purchase_ok': False,
        'is_installment_product': True,
        'real_estate_type': TYPE_BY_SOURCE.get(clean(row.get('xsource')), 'residential_plot'),
        're_plot_number': plot or False,
        're_road_number': road or False,
        're_block_sector': ' / '.join(x for x in (block, sector) if x) or False,
        're_location': sector or False,
        'list_price': as_float(row.get('xmrp')) or as_float(row.get('xstdprice')),
        'standard_price': as_float(row.get('xstdcost')),
        'active': clean(row.get('xrecflag')) != 'Deleted',
        'description': ('A2Z item %s\nsite-map coords: %s / %s'
                        % (code, clean(row.get('xtopcords')) or '-',
                           clean(row.get('xbottomcords')) or '-')),
    }
    try:
        step.upsert(code, {k: v for k, v in vals.items() if v is not False})
        seen += 1
    except Exception as exc:
        step.reject(code, '%s: %s' % (type(exc).__name__, str(exc).split('\n')[0][:90]), row)

print('seitem rows read: %s' % '{:,}'.format(n))

# ── flats ────────────────────────────────────────────────────────────────
flat_step = Step(env, 'Step 6b — flats (flats -> product.template)',
                 'product.template', 'flat')
fn = 0
for row in load('flats'):
    fn += 1
    # xflatcode (FN-00044) is the unique key. xflat is the literal string "No"
    # on every row — the same misused-column trap as xcolor/xsize, so the flat's
    # identity is really building + level + unit.
    key = clean(row.get('xflatcode')) or clean(row.get('id')) or str(fn)
    building = clean(row.get('xbuilding'))
    level = clean(row.get('xflat_level'))
    unit = clean(row.get('xflat_unit'))
    name = ' '.join(x for x in (
        building, ('Level %s' % level) if level else '',
        ('Unit %s' % unit) if unit else '') if x) or key
    vals = {
        'name': name[:180],
        'default_code': key,
        'type': 'consu',
        'is_storable': False,
        'sale_ok': True,
        'purchase_ok': False,
        'is_installment_product': True,
        'real_estate_type': 'flat',
        're_unit_number': unit or False,
        're_floor_number': int(level) if level.isdigit() else 0,
        're_size': as_float(row.get('xsquare_feet')),
        're_location': clean(row.get('xflat_area')) or building or False,
        'list_price': as_float(row.get('xrate')) or as_float(row.get('xmaxprice')),
        'active': clean(row.get('xrecflag')) != 'Deleted',
    }
    try:
        flat_step.upsert(key, {k: v for k, v in vals.items() if v is not False})
    except Exception as exc:
        flat_step.reject(key, '%s: %s' % (type(exc).__name__, str(exc)[:80]), row)
print('flats rows read: %s' % '{:,}'.format(fn))

step.report(expected=2791 - len(step.rejects))
flat_step.report(expected=fn - len(flat_step.rejects))

# ── prove the trap was handled ───────────────────────────────────────────
print('')
print('road/plot check — the colour and size columns must NOT have become colour and size:')
for code in list(codes)[:4]:
    p = step.find('product.template', 'item', code)
    if p:
        print('   %-12s road=%-6s plot=%-6s block/sector=%-22s  %s'
              % (code, p.re_road_number or '-', p.re_plot_number or '-',
                 p.re_block_sector or '-', (p.name or '')[:34]))
print('')
print('distinct roads on products : %s'
      % '{:,}'.format(len(set(Tmpl.search([('re_road_number', '!=', False)]).mapped('re_road_number')))))
print('distinct plot numbers      : %s'
      % '{:,}'.format(len(set(Tmpl.search([('re_plot_number', '!=', False)]).mapped('re_plot_number')))))
print('installment products total : %s'
      % '{:,}'.format(Tmpl.search_count([('is_installment_product', '=', True)])))

if DRY:
    env.cr.rollback(); print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit(); print('\nCOMMITTED')
