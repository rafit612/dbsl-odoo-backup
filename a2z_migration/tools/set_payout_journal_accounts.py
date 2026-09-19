#!/usr/bin/env python3
"""Make payouts from Cash / Bank / MFS journals post real journal entries.

    tools/set_payout_journal_accounts.py --target prod            # dry run
    tools/set_payout_journal_accounts.py --target prod --apply

Why: with om_account_accountant installed Odoo 19 no longer invents an
outstanding account for a payment; a payment method line without a
"payment account" produces a payment WITH NO JOURNAL ENTRY, so a bill it pays
stays "In Payment" with its full amount still owing. Owner's decision
(2026-09-14): payouts post straight to the journal's own account — Dr payable
(partner) / Cr the journal's cash or bank account — final at once, no
reconciliation step.

Only OUTBOUND method lines that have no payment account are touched, on active
cash/bank journals, and only when the journal has a default account. Inbound
(customer receipts) is left as it is. Idempotent; prints every change.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conn as C  # noqa: E402

TARGETS = {
    'test': ('odoo192', '/opt/odoo192/venv/bin/python3', '/etc/odoo192.conf', 'odoo192_db'),
    'prod': ('odoo19', '/opt/odoo19/venv/bin/python3', '/etc/odoo19.conf', 'maryland_live'),
}

SCRIPT = r'''
APPLY = %(apply)s
lines = env['account.payment.method.line'].sudo().search([
    ('payment_method_id.payment_type', '=', 'outbound'),
    ('journal_id.type', 'in', ('cash', 'bank')),
    ('journal_id.active', '=', True),
])
changed = skipped = kept = 0
for line in lines.sorted(lambda l: (l.journal_id.type, l.journal_id.code)):
    journal = line.journal_id
    if line.payment_account_id:
        kept += 1
        print('  keep   %%-6s %%-22s already -> %%s' %% (journal.code, line.name, line.payment_account_id.display_name))
        continue
    if not journal.default_account_id:
        skipped += 1
        print('  SKIP   %%-6s %%-22s journal has no default account' %% (journal.code, line.name))
        continue
    changed += 1
    print('  %%s %%-6s %%-22s -> %%s' %% ('SET   ' if APPLY else 'would ', journal.code, line.name, journal.default_account_id.display_name))
    if APPLY:
        line.payment_account_id = journal.default_account_id
print('%%s: %%d outbound lines set, %%d already configured, %%d skipped' %% ('APPLIED' if APPLY else 'DRY RUN', changed, kept, skipped))
if APPLY:
    env.cr.commit()
else:
    env.cr.rollback()
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--target', choices=sorted(TARGETS), required=True)
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    user, py, conf, db = TARGETS[args.target]
    client = C.connect()
    C.put_text(client, SCRIPT % {'apply': 'True' if args.apply else 'False'}, '/tmp/set_payout_accounts.py')
    rc, out, err = C.run(client,
        'sudo -u %s %s /opt/odoo-src/odoo-bin shell -c %s -d %s --no-http --log-level=error < /tmp/set_payout_accounts.py 2>&1 | tail -60'
        % (user, py, conf, db), use_sudo=True, timeout=900)
    print('[%s / %s]\n%s' % (args.target, db, out or err))
    C.run(client, 'rm -f /tmp/set_payout_accounts.py', use_sudo=True)


if __name__ == '__main__':
    main()
