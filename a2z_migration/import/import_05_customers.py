# -*- coding: utf-8 -*-
"""
Step 5 — secus (2,817) -> res.partner

Run:  odoo-bin shell -c <conf> -d odoo192_db --no-http < import_05_customers.py

Mapped by VALUE, not by column name. Three columns hold something other than
what they are called, confirmed with the owner's senior:
    xbillingadd  -> father's name   (not a billing address)
    xdeliveryadd -> mother's name   (not a delivery address)
    xcountry     -> nationality "Bangladeshi"  (not a country)
The real postal address is in xadd1 / xadd2.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import Step, load, clean, as_date, as_float   # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

step = Step(env, 'Step 5 — customers (secus -> res.partner)', 'res.partner', 'secus')
Partner = env['res.partner'].sudo()
has_nominee = 'nominee_name' in Partner._fields

country_bd = env['res.country'].search([('code', '=', 'BD')], limit=1)
seen_ids = set()
n = 0

for row in load('secus'):
    n += 1
    key = clean(row.get('xcus'))
    name = clean(row.get('xshort'))
    if not key:
        step.reject('(no xcus)', 'customer has no A2Z id', row)
        continue
    if not name:
        step.reject(key, 'customer has no name', row)
        continue
    if key in seen_ids:
        step.reject(key, 'duplicate xcus in the source', row)
        continue
    seen_ids.add(key)

    vals = {
        'name': name,
        'maryland_customer_id': key.upper(),
        'customer_rank': 1,
        'company_type': 'person',
        # the REAL address — xbillingadd/xdeliveryadd are parents' names
        'street': clean(row.get('xadd1'))[:128] or False,
        'street2': clean(row.get('xadd2'))[:128] or False,
        # `xmobile` is where almost every number lives, but four customers
        # have theirs in `xphone` and nothing in `xmobile`. Reading only
        # one column silently drops them.
        'phone': clean(row.get('xmobile')) or clean(row.get('xphone')) or False,
        'email': clean(row.get('xemail')) or False,
        # KYC
        'fathers_name': clean(row.get('xbillingadd')) or False,
        'mothers_name': clean(row.get('xdeliveryadd')) or False,
        'nid': clean(row.get('xnid')) or False,
        'occupation': clean(row.get('xoccupation')) or False,
        'religion': clean(row.get('xreligion')) or False,
        'nationality': clean(row.get('xcountry')) or False,
        'date_of_birth': as_date(row.get('xdob')),
    }
    if country_bd and 'bangla' in clean(row.get('xcountry')).lower():
        vals['country_id'] = country_bd.id
    if has_nominee:
        vals['nominee_name'] = clean(row.get('xnoname')) or False
        vals['nominee_relation'] = clean(row.get('xnorelation')) or False
    try:
        step.upsert(key, {k: v for k, v in vals.items() if v is not False})
    except Exception as exc:
        step.reject(key, '%s: %s' % (type(exc).__name__, str(exc).split('\n')[0][:90]), row)

print('source rows read: %s' % '{:,}'.format(n))
if not has_nominee:
    print('NOTE: res.partner has no nominee_name/nominee_relation yet — '
          'those two columns were NOT imported.')
step.report(expected=2817 - len(step.rejects))

# what actually landed
print('')
print('spot check:')
for k in list(seen_ids)[:3]:
    p = step.find('res.partner', 'secus', k)
    if p:
        print('   %-12s %-26s father=%-20s mother=%-18s nid=%s'
              % (k, (p.name or '')[:26], (p.fathers_name or '-')[:20],
                 (p.mothers_name or '-')[:18], p.nid or '-'))
print('')
print('partners with an A2Z id now: %s'
      % '{:,}'.format(Partner.search_count([('maryland_customer_id', '!=', False)])))
print('  with father filled : %s' % '{:,}'.format(Partner.search_count([('fathers_name', '!=', False)])))
print('  with mother filled : %s' % '{:,}'.format(Partner.search_count([('mothers_name', '!=', False)])))

if DRY:
    env.cr.rollback()
    print('\nROLLED BACK — set A2Z_COMMIT=YES to keep it')
else:
    env.cr.commit()
    print('\nCOMMITTED')
