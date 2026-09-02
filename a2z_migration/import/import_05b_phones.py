# -*- coding: utf-8 -*-
"""
Step 96 — the four customer phone numbers step 05 dropped

`secus` holds a number in either `xmobile` or `xphone`. Step 05 read only
`xmobile`, so four customers whose number sits in `xphone` came across with no
contact number at all. Step 05 now reads both; this backfills the customers
already imported, and touches nothing that already has a number.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(
    os.environ.get('A2Z_IMPORT_DIR', '/home/adminuser/a2z/import/x'))))
from _base import load, clean  # noqa: E402

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

env = env(context=dict(env.context, tracking_disable=True, mail_notrack=True))
Partner = env['res.partner'].sudo()

by_code = {}
for partner in Partner.search([('maryland_customer_id', '!=', False)]):
    by_code[partner.maryland_customer_id] = partner

fixed = 0
for row in load('secus'):
    code = clean(row.get('xcus'))
    partner = by_code.get(code)
    if not partner or partner.phone:
        continue
    number = clean(row.get('xmobile')) or clean(row.get('xphone'))
    if not number:
        continue
    partner.phone = number
    print('%-12s phone set to %s' % (code, number))
    fixed += 1

print('')
print('customers given their number: %s' % fixed)
print('still with no number anywhere: %s'
      % Partner.search_count([('maryland_customer_id', '!=', False),
                              '|', ('phone', '=', False), ('phone', '=', '')]))

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
