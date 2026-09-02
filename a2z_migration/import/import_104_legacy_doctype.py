# -*- coding: utf-8 -*-
"""
Step 104 — put the mother software's own commission classification back

`agentcommission` classifies every commission two ways:

* `xcomtype` — five values (Installment, Sales, Booking Payment, Booking
  Payment Extend, Down Payment). This is what step 13 migrated, as
  `commission_record.stream_type`.
* `xdoctype` — **twenty-nine** values, and this is the one that answers the
  questions the company actually asks: `Installment SB Bonus`,
  `Down Payment Company Bonus`, `Booking Extra Rest Of Money`,
  `Installment Company Account`, and so on.

Migrating only `xcomtype` kept every taka and lost the reason for it. SB Bonus
(162,274 rows, 31,449,550) became indistinguishable from ordinary installment
commission, and "does SB Bonus exist in the source?" could not be answered
from Odoo at all — the honest answer from Odoo alone was "no", and it was
wrong.

Every commission carries the external ID `a2z.comm_<xsl>`, where `xsl` is the
dump row's own primary key, so this maps back one to one with nothing to guess.

Writes ONE column on rows that already exist. Touches no amount, no state, no
link, and nothing in the ledger.
"""
import csv
import os

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
CHUNK = int(os.environ.get('A2Z_POST_CHUNK', '5000'))
SRC = os.path.join(os.environ.get('A2Z_OUT', '/home/adminuser/a2z/out'),
                   'agentcommission.csv')
BIZID = os.environ.get('A2Z_BIZID', '100')
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

env = env(context=dict(env.context, tracking_disable=True, mail_create_nolog=True,
                       mail_notrack=True, mail_auto_subscribe_no_notify=True))

# xsl -> xdoctype, straight from the dump.
want = {}
with open(SRC, newline='', encoding='utf-8', errors='replace') as fh:
    for row in csv.DictReader(fh):
        if row.get('bizid') and row['bizid'] != BIZID:
            continue
        doctype = (row.get('xdoctype') or '').strip()
        if doctype and row.get('xsl'):
            want['comm_%s' % row['xsl'].strip()] = doctype
print('classifications in the dump: %s' % '{:,}'.format(len(want)))

env.cr.execute("""
    SELECT name, res_id FROM ir_model_data
     WHERE module = 'a2z' AND model = 'commission.record'""")
by_xmlid = dict(env.cr.fetchall())
print('commission records in Odoo:  %s' % '{:,}'.format(len(by_xmlid)))

# Group by classification so this is one UPDATE per distinct value, not one
# per row: 29 statements instead of 570,480.
groups = {}
for xmlid, doctype in want.items():
    rid = by_xmlid.get(xmlid)
    if rid:
        groups.setdefault(doctype, []).append(rid)

missing = len(want) - sum(len(v) for v in groups.values())
print('matched to a record:         %s' % '{:,}'.format(sum(len(v) for v in groups.values())))
if missing:
    print('in the dump with no Odoo record: %s' % '{:,}'.format(missing))

done = 0
for doctype in sorted(groups, key=lambda d: -len(groups[d])):
    ids = groups[doctype]
    for i in range(0, len(ids), CHUNK):
        env.cr.execute(
            "UPDATE commission_record SET legacy_doctype = %s WHERE id = ANY(%s)",
            (doctype, ids[i:i + CHUNK]))
    done += len(ids)
    print('   %-34s %9s' % (doctype, '{:,}'.format(len(ids))), flush=True)

print('')
print('rows classified: %s' % '{:,}'.format(done))

env.cr.execute("""
    SELECT count(*) FROM commission_record
     WHERE legacy_doctype IS NULL OR legacy_doctype = ''""")
print('still unclassified (Odoo-native commissions): %s'
      % '{:,}'.format(env.cr.fetchone()[0]))

env.cr.execute("""
    SELECT count(*), round(sum(commission_amount)::numeric, 0)
      FROM commission_record WHERE legacy_doctype ILIKE '%%SB Bonus%%'""")
n, amt = env.cr.fetchone()
print('SB Bonus now answerable: %s rows, %s' % ('{:,}'.format(n), '{:,.0f}'.format(amt or 0)))

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
