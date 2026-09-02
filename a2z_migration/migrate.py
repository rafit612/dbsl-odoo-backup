#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Migrate a mother-software dump into Odoo. One command, start to finish.

    ./migrate.py --dump /path/to/new_dump.sql --commit

Read MAPPING.md next to this file for what comes from where: every source table,
the Odoo model it feeds, the column the link is made on, and the traps in the
data. This script is the executable half of that document.

WHAT IT DOES

    extract   the dump -> out/*.csv (only the ~22 tables that carry data)
    steps     1..20 in dependency order, each idempotent, each reporting
              created / updated / rejected against a control total
    verify    reconciliation: counts vs the source, then the accounting match

WHY IT IS ORDERED THE WAY IT IS
    Order is not cosmetic. Every dependency below was learned by breaking it:
      * step 2 needs step 3's hr.jobs           (ran first once: 4 of 7 rejected)
      * step 8 links schedules through the customer, so step 5 must precede it
      * step 15 must precede 16, or commission records get no project
      * step 18a must precede 18, or payments generate no journal entry at all
      * step 19 must follow the duplicate-line fix, or it copies the duplicates
        onto all five projects
      * steps 25-28 rewrite the ledger step 11 loaded, so they follow it; 27
        must follow 26, or the "& Gong" accounts it attributes do not exist yet
      * step 29 needs step 6's products and step 7's plans to know what is
        actually unsold; it makes no sense before either

TWO DIFFERENT "COMPANIES"
    `--bizid` is the company in the SOURCE dump (six of them; A2Z is 100).
    `--company` is the company in the TARGET Odoo. Since installment_management
    19.0.2.1.94 the Odoo side genuinely isolates companies — record rules,
    per-company accounts and journals, company-scoped rate resolution — so a
    multi-company target now files this data somewhere specific rather than
    everywhere. Leave `--company` unset for a single-company target.

SAFETY
    * Nothing is written without --commit. The default is a dry run that
      reports what WOULD happen and rolls back.
    * --commit takes a pg_dump first unless --no-backup is passed.
    * Every step is resumable: they key on external IDs (`ir.model.data`,
      module `a2z`), so a re-run updates instead of duplicating.
    * Step 18 turns OFF auto-commission and installment payment-sync while it
      runs, and restores them afterwards. Leaving them on double-counts
      commission and overwrites historical payment dates with today.

USAGE
    ./migrate.py --list                       show the steps and stop
    ./migrate.py --dump new.sql               dry run, everything
    ./migrate.py --dump new.sql --commit      for real
    ./migrate.py --steps 16,17 --commit       just those steps
    ./migrate.py --from 13 --commit           step 13 onward
    ./migrate.py --verify-only                just the reconciliation
    ./migrate.py --reset --commit             wipe migrated data, keep the DB
    ./migrate.py --dump new.sql --commit --company "A2Z Business"
                                              import into a NAMED company
                                              (needed once the target has more
                                              than one; without it the run
                                              lands in the admin's default)
"""
import argparse
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'tools'))
import conn as C   # noqa: E402

# ── the pipeline ─────────────────────────────────────────────────────────
# (number, script, what it does, roughly how long on a 4-vCPU box)
# NOTE ON ORDER: the custom modules must be INSTALLED before these run.
# `legacy_agent_code` lives in employee_information_a2z; it was missing when
# step 3 first ran, so every employee got a blank agent code, which silently
# broke identity matching in step 24. tools/deploy_modules.py first, always.
# Step 29 needs `stock` installed for the same reason: no stock, no quants, and
# it reports 0 on hand instead of failing loudly.
STEPS = [
    (1,  'import_01_accounts.py',           'chart of accounts (glchart)',            '1 min'),
    (3,  'import_03_agents.py',             'agents + employees + hr.jobs',           '3 min'),
    (2,  'import_02_designation_rules.py',  'designation commission rates',           '1 min'),
    (0,  'fix_duplicate_commission_lines.py', 'drop duplicate rate lines',            '1 min'),
    (5,  'import_05_customers.py',          'customers (secus)',                      '2 min'),
    (6,  'import_06_products.py',           'plots and flats as products',            '3 min'),
    (7,  'import_07_sales.py',              'sales -> installment plans',             '5 min'),
    (8,  'import_08_schedules.py',          'installment schedules',                  '25 min'),
    (9,  'import_09_collections.py',        'collections applied to the schedule',    '10 min'),
    (92, 'import_08b_missed_schedules.py',  'schedule rows step 08 missed on a re-run','2 min'),
    (93, 'import_13b_net_amount.py',      'net_amount on the migrated commissions', '2 min'),
    (94, 'import_09c_unapplied.py',      'collections with nowhere to land',       '2 min'),
    (95, 'import_11b_unbalanced.py',     'the 3 live vouchers that do not balance','1 min'),
    (96, 'import_05b_phones.py',        'customer numbers held in xphone',        '1 min'),
    (97, 'import_97_delta.py',         'records entered after the dump was taken','3 min'),
    (98, 'import_98_delta_money.py',  'collection money received after the dump','2 min'),
    (99, 'import_99_topup_payments.py','pay invoices whose line was topped up',  '1 min'),
    (100,'import_100_post_orphans.py', 'post entries nothing else represents',   '2 min'),
    (101,'import_101_legacy_is_the_books.py','the legacy ledger becomes the books','40 min'),
    (102,'import_102_attribute_delta.py','party onto the delta vouchers'' lines',  '2 min'),
    (103,'import_103_cancel_invented.py','cancel the invoice layer we invented',   '25 min'),
    (91, 'import_09b_scheduleless.py',     'money on plans that have no schedule',   '1 min'),
    (10, 'import_10_journals.py',           'journals',                               '1 min'),
    (11, 'import_11_ledger.py',             'GL history (glheader/gldetail)',         '30 min'),
    (12, 'import_12_withdrawals.py',        'agent payouts -> withdrawals',           '10 min'),
    (13, 'import_13_commissions.py',        'commission history (agentcommission)',   '45 min'),
    (14, 'import_14_investments.py',        'investment project/product/records',     '2 min'),
    (15, 'import_15_projects.py',           'projects derived from sector',           '3 min'),
    (16, 'import_16_commission_links.py',   'link commissions to plan + project',     '10 min'),
    (17, 'import_17_states.py',             'plan states from payment history',       '10 min'),
    (18, 'import_18a_invoice_config.py',    'payment + income account config',        '2 min'),
    (19, 'import_18_invoices.py',           'invoice + payment per paid installment', '90 min'),
    (20, 'import_20_post_legacy.py',        'post the legacy entries nothing replaces', '30 min'),
    (21, 'import_19_project_config.py',     'project splits + per-project rules',     '2 min'),
    (22, 'import_22_commission_states.py',  'split commission into paid vs owed',     '5 min'),
    (23, 'import_24_agent_codes.py',        'agent code back onto each employee',     '2 min'),
    (24, 'import_23_customer_agent_link.py', 'link agents to the customer they are',  '5 min'),
    (25, 'import_25_attribute_agent_lines.py', 'agent onto the lines that pay agents', '5 min'),
    (26, 'import_26_gong_groups.py',       '"& Gong" -> company contact + members',   '5 min'),
    (27, 'import_27_attribute_ledger.py',  'customer/agent onto every legacy line',   '20 min'),
    (28, 'import_28_narration_periods.py', 'voucher narration + fiscal years',        '15 min'),
    (29, 'import_29_stock.py',             'plots and flats as countable stock',      '5 min'),
]
# Not part of the pipeline — run on demand:
#   person_report.py   everything about one human, as agent AND as customer
#                      A2Z_PERSON="masuda thakur" (or an agent code / mobile)
VERIFY = [('verify.py', 'counts and relations against the source'),
          ('verify_accounting.py', 'the accounting match'),
          ('verify_full.py', 'ledgers, balances, mapping, configuration, stock')]


def log(message, *args):
    print(('[%s] ' % time.strftime('%H:%M:%S')) + (message % args if args else message),
          flush=True)


def install_toolkit(client, cfg):
    """Push the scripts and the step runner to the server.

    The toolkit lives in this repo, not in a scratch directory — an earlier
    version kept it in /tmp and lost a running import when the directory was
    cleaned up mid-run.
    """
    home = cfg['REMOTE_HOME']
    C.run(client, 'mkdir -p %s/import %s/out %s/log' % (home, home, home), use_sudo=True)
    C.run(client, 'chmod 777 %s/import %s/out %s/log' % (home, home, home), use_sudo=True)

    runner = open(os.path.join(HERE, 'tools', 'run_step.sh')).read()
    odoo_user = cfg['ODOO_SERVICE']
    runner = (runner.replace('__REMOTE_HOME__', home)
                    .replace('__ODOO_USER__', odoo_user)
                    .replace('__ODOO_VENV__', cfg['ODOO_VENV'])
                    .replace('__ODOO_CONF__', cfg['ODOO_CONF'])
                    .replace('__ODOO_DB__', cfg['ODOO_DB']))
    C.put_text(client, runner, '/tmp/run_step.sh')
    C.run(client, 'cp /tmp/run_step.sh %s/run_step.sh && chmod 755 %s/run_step.sh'
          % (home, home), use_sudo=True)

    local_import = os.path.join(HERE, 'import')
    names = sorted(f for f in os.listdir(local_import) if f.endswith('.py'))
    for name in names:
        C.put(client, os.path.join(local_import, name), '/tmp/%s' % name)
        C.run(client, 'cp /tmp/%s %s/import/%s && chmod 644 %s/import/%s'
              % (name, home, name, home, name), use_sudo=True)
    log('toolkit installed: %d scripts', len(names))
    return names


def extract(dump_path, only=None):
    """Turn the SQL dump into CSVs. Runs locally — it is pure text work."""
    if not os.path.exists(dump_path):
        raise SystemExit('dump not found: %s' % dump_path)
    log('extracting %s (%.0f MB)', dump_path, os.path.getsize(dump_path) / 1e6)
    env = dict(os.environ, A2Z_DUMP=dump_path)
    cmd = [sys.executable, os.path.join(HERE, 'extract', 'extract.py')] + list(only or [])
    result = subprocess.run(cmd, env=env)
    if result.returncode != 0:
        raise SystemExit('extract failed')
    out = os.path.join(HERE, 'out')
    files = [f for f in os.listdir(out) if f.endswith('.csv')]
    log('extracted %d tables', len(files))
    return files


def upload_csvs(client, cfg):
    home = cfg['REMOTE_HOME']
    out = os.path.join(HERE, 'out')
    files = sorted(f for f in os.listdir(out) if f.endswith('.csv'))
    if not files:
        log('no CSVs in out/ — run with --dump to extract first')
        return 0
    tar = os.path.join(HERE, 'out', '_upload.tgz')
    subprocess.run(['tar', 'czf', tar, '-C', out] + files, check=True)
    C.put(client, tar, '/tmp/_upload.tgz')
    C.run(client, 'tar xzf /tmp/_upload.tgz -C %s/out && chmod 644 %s/out/*.csv'
          % (home, home), use_sudo=True)
    os.remove(tar)
    log('uploaded %d CSVs', len(files))
    return len(files)


def backup(client, cfg):
    stamp = time.strftime('%Y%m%d-%H%M%S')
    path = '/home/%s/backups/%s-%s.dump' % (cfg['SSH_USER'], cfg['ODOO_DB'], stamp)
    C.run(client, 'mkdir -p /home/%s/backups' % cfg['SSH_USER'], use_sudo=True)
    log('backing up %s ...', cfg['ODOO_DB'])
    rc, out, err = C.run(
        client, 'PGPASSWORD=%s pg_dump -h localhost -U %s -Fc -f %s %s'
        % (cfg['DB_PASSWORD'], cfg['DB_USER'], path, cfg['ODOO_DB']),
        use_sudo=True, timeout=3600)
    if rc != 0:
        raise SystemExit('backup FAILED, refusing to continue:\n%s' % (err or out)[:500])
    rc, out, _ = C.run(client, 'ls -lh %s' % path, use_sudo=True)
    log('backup: %s', out.strip())
    return path


def counts(client):
    """A few headline numbers, straight from the database."""
    sql = """
    SELECT 'partners'    AS what, count(*) FROM res_partner WHERE maryland_customer_id IS NOT NULL
    UNION ALL SELECT 'employees',        count(*) FROM hr_employee
    UNION ALL SELECT 'products',         count(*) FROM product_template
    UNION ALL SELECT 'plans',            count(*) FROM installment_plan
    UNION ALL SELECT 'schedule lines',   count(*) FROM installment_schedule
    UNION ALL SELECT 'journal entries',  count(*) FROM account_move WHERE move_type = 'entry'
    UNION ALL SELECT '  of which posted',count(*) FROM account_move WHERE move_type = 'entry' AND state = 'posted'
    UNION ALL SELECT 'invoices',         count(*) FROM account_move WHERE move_type = 'out_invoice'
    UNION ALL SELECT '  of which paid',  count(*) FROM account_move WHERE move_type = 'out_invoice' AND payment_state = 'paid'
    UNION ALL SELECT 'payments',         count(*) FROM account_payment
    UNION ALL SELECT 'commission records', count(*) FROM commission_record
    UNION ALL SELECT 'withdrawals',      count(*) FROM commission_withdrawal
    UNION ALL SELECT 'investments',      count(*) FROM investment_record
    ORDER BY 1;
    """
    rc, out, err = C.run_sql(client, sql)
    return out or err


def already_running(client):
    """Is a step already running on the target?

    Two runs against the same database race each other: both read the same
    "not yet done" queue and both work it. It happened here — the invoice run
    was started twice — and while that particular case turned out clean (each
    step commits per chunk and keys on external IDs), a step that is not
    idempotent would double its work. Cheap to check, so check.
    """
    rc, out, err = C.run(client, 'ps -eo args | grep -c "[o]doo-bin shell"')
    try:
        return int((out or '0').strip()) > 0
    except ValueError:
        return False


def step_env(args):
    """The environment every step runs with.

    `--bizid` selects the company in the SOURCE dump; `--company` selects the
    company in the TARGET Odoo. They are two different things and both matter:
    the dump holds six companies, and since v19.0.2.1.94 the Odoo side can hold
    more than one too. Left unset, the target company is whatever the acting
    user's default is — correct for a single-company database, a silent
    mis-file in any other.
    """
    env = {'A2Z_BIZID': args.bizid}
    if getattr(args, 'company', ''):
        env['A2Z_COMPANY'] = args.company
    return env


def run_step(client, script, commit, extra_env, timeout):
    env = dict(extra_env or {})
    env['A2Z_COMMIT'] = 'YES' if commit else 'NO'
    started = time.time()
    rc, out, err = C.run_odoo_script(client, script, env=env, timeout=timeout)
    text = out or err
    took = time.time() - started
    bad = ('Traceback' in text) or ('MISMATCH' in text) or rc != 0
    tail = [l for l in text.strip().splitlines() if l.strip()]
    for line in tail[-14:]:
        print('      ' + line[:160])
    log('%s -> %s in %.0fs', script, 'FAILED' if bad else 'ok', took)
    return (not bad), text


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--dump', help='mother-software .sql dump to extract first')
    ap.add_argument('--commit', action='store_true', help='write for real (default: dry run)')
    ap.add_argument('--no-backup', action='store_true', help='skip the pre-commit pg_dump')
    ap.add_argument('--steps', help='only these step numbers, comma separated')
    ap.add_argument('--from', dest='from_step', type=int, help='start at this step number')
    ap.add_argument('--skip', help='step numbers to skip, comma separated')
    ap.add_argument('--list', action='store_true', help='show the pipeline and exit')
    ap.add_argument('--verify-only', action='store_true', help='only run the reconciliation')
    ap.add_argument('--reset', action='store_true', help='wipe migrated data first')
    ap.add_argument('--bizid', default='100', help='which company in the dump (default 100)')
    ap.add_argument('--company', default='',
                    help='which company in ODOO to import into (name or id). Default: the '
                         'acting user\'s company, which is right for a single-company target. '
                         'Set it whenever the target has more than one company.')
    ap.add_argument('--stop-on-error', action='store_true',
                    help='halt at the first failing step instead of carrying on')
    ap.add_argument('--target', help='path to a target.env other than the default')
    ap.add_argument('--force', action='store_true',
                    help='start even though a step appears to be running (races it)')
    args = ap.parse_args()

    if args.list:
        print('%-5s %-38s %-46s %s' % ('STEP', 'SCRIPT', 'WHAT IT DOES', 'TIME'))
        for number, script, what, took in STEPS:
            print('%-5s %-38s %-46s %s' % (number or '-', script, what, took))
        print('\nverify: ' + ', '.join(s for s, _ in VERIFY))
        return 0

    cfg = C.load_target(args.target)
    log('target : %s on %s@%s', cfg['ODOO_DB'], cfg['SSH_USER'], cfg['SSH_HOST'])
    log('mode   : %s', 'COMMIT' if args.commit else 'DRY RUN (nothing kept)')
    log('mapping: %s', os.path.join(HERE, 'MAPPING.md'))
    log('         (source table -> Odoo model, the link column, and the traps)')
    log('readme : %s', os.path.join(HERE, 'README.md'))
    log('progress while it runs: %s', os.path.join(HERE, 'tools', 'progress.py'))

    if args.dump:
        extract(args.dump)

    client = C.connect(cfg)
    try:
        install_toolkit(client, cfg)
        if args.dump or not args.verify_only:
            upload_csvs(client, cfg)

        if args.commit and not args.no_backup and not args.verify_only:
            backup(client, cfg)

        if already_running(client) and not args.force:
            raise SystemExit(
                'A migration step is ALREADY running on %s.\n'
                'Two runs against one database race each other. Wait for it, or\n'
                'watch it with tools/progress.py. Use --force only if you are\n'
                'certain the other process is dead.' % cfg['ODOO_DB'])

        if args.reset:
            log('reset: removing migrated data')
            run_step(client, 'reset.py', args.commit, step_env(args), 3600)

        if not args.verify_only:
            wanted = None
            if args.steps:
                wanted = {int(x) for x in re.split(r'[,\s]+', args.steps) if x}
            skip = {int(x) for x in re.split(r'[,\s]+', args.skip or '') if x}
            failures = []
            for number, script, what, _took in STEPS:
                if wanted is not None and number not in wanted:
                    continue
                if args.from_step and number and number < args.from_step:
                    continue
                if number in skip:
                    log('skipping step %s (%s)', number, what)
                    continue
                log('step %-3s %s', number or '-', what)
                good, _text = run_step(client, script, args.commit,
                                       step_env(args), 14400)
                if not good:
                    failures.append((number, script))
                    if args.stop_on_error:
                        log('stopping: %s failed', script)
                        break
            if failures:
                log('FAILED steps: %s', ', '.join('%s (%s)' % f for f in failures))

        print('')
        log('reconciliation')
        for script, what in VERIFY:
            log('  %s — %s', script, what)
            run_step(client, script, False, step_env(args), 3600)

        print('')
        log('where the data landed:')
        print(counts(client))
    finally:
        client.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())
