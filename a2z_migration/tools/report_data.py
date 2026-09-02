#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Collect everything the migration report needs, in one pass.

Two sides are gathered and kept apart on purpose:

  * SOURCE — row counts and sums straight out of the extracted CSVs, filtered
    to A2Z's own company (bizid 100) exactly as the import filters them.
  * ODOO   — the same quantities read from the target database.

They are never reconciled inside this script. It reports both numbers and the
difference and leaves the judgement to the person reading, because a difference
is not automatically an error: 570,480 source commission rows becoming 570,550
Odoo rows is the 70 rows step 13 legitimately splits, and a script that quietly
"explained" that away would hide the one case where the gap is real.

    tools/report_data.py > report.json
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import conn as C  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), 'out')
BIZID = '100'


def source_rows(table, bizid=BIZID):
    """Rows of one extracted table, filtered the way the import filters them."""
    path = os.path.join(OUT, '%s.csv' % table)
    if not os.path.exists(path):
        return []
    with open(path, newline='', encoding='utf-8', errors='replace') as fh:
        rows = []
        for row in csv.DictReader(fh):
            if bizid and row.get('bizid') and row['bizid'] != bizid:
                continue
            rows.append(row)
        return rows


def source_count(table, bizid=BIZID):
    return len(source_rows(table, bizid))


def source_sum(table, column, bizid=BIZID):
    total = 0.0
    for row in source_rows(table, bizid):
        try:
            total += float(row.get(column) or 0)
        except (TypeError, ValueError):
            pass
    return total


class SqlError(RuntimeError):
    """psql refused the query. Never silently a zero result."""


def q(client, sql):
    """One query -> list of dicts. psql output is parsed rather than using a
    driver, because the database is only reachable through the SSH session.

    A REFUSED query raises. It used to return [], and an empty list reads
    exactly like a clean pass: `WHERE e.job_id IS NULL` on Odoo 19 errors
    (the column moved to hr_version) and was reported as "0 agents with no
    designation" when there were three; a wrong column name in the receipt
    check reported "0 customers disagree" when it had compared nothing at
    all. Both looked like good news. A genuinely empty result still comes
    back as [] — psql prints a header and "(0 rows)" for that, so the two
    cases are distinguishable and must stay so.
    """
    rc, out, err = C.run_sql(client, sql)
    if rc != 0 or 'ERROR:' in (err or ''):
        first = next((l for l in (err or '').splitlines() if 'ERROR:' in l),
                     (err or '').strip()[:200])
        raise SqlError('%s\n  in: %s' % (first, ' '.join(sql.split())[:200]))
    text = out or ''
    lines = [l for l in text.splitlines() if l.strip()]
    if len(lines) < 2:
        return []
    header = [h.strip() for h in lines[0].split('|')]
    rows = []
    for line in lines[2:]:
        if line.strip().startswith('(') and 'row' in line:
            continue
        parts = [p.strip() for p in line.split('|')]
        if len(parts) != len(header):
            continue
        rows.append(dict(zip(header, parts)))
    return rows


def one(client, sql, default=0):
    rows = q(client, sql)
    if not rows:
        return default
    value = list(rows[0].values())[0]
    try:
        return float(value) if '.' in str(value) else int(value)
    except (TypeError, ValueError):
        return value


def main():
    client = C.connect()
    data = {}
    try:
        # ── identity ────────────────────────────────────────────────
        data['meta'] = {
            'database': client.a2z_cfg['ODOO_DB'],
            'host': client.a2z_cfg.get('SSH_HOST', ''),
            'module_version': one(client,
                "SELECT latest_version FROM ir_module_module "
                "WHERE name='installment_management'", ''),
            'company': one(client, "SELECT name FROM res_company ORDER BY id LIMIT 1", ''),
            'company_count': one(client, "SELECT count(*) FROM res_company"),
            'currency': one(client,
                "SELECT c.name FROM res_currency c JOIN res_company co "
                "ON co.currency_id=c.id ORDER BY co.id LIMIT 1", ''),
        }

        # ── control totals: source vs Odoo ──────────────────────────
        checks = [
            ('Customers',            source_count('secus'),
             "SELECT count(*) FROM res_partner WHERE maryland_customer_id IS NOT NULL"),
            ('Agents / employees',   source_count('emp'),
             "SELECT count(*) FROM hr_employee"),
            ('Plots & flats',        source_count('seitem') + source_count('flats'),
             "SELECT count(*) FROM product_template WHERE real_estate_project_id IS NOT NULL"),
            ('Sales -> plans',       source_count('salesdt'),
             "SELECT count(*) FROM installment_plan"),
            ('Schedule rows',        source_count('installmentmst'),
             "SELECT count(*) FROM installment_schedule"),
            # Collections do not map one-to-one onto anything in Odoo: money
            # is applied to schedule lines, and each line that ends up
            # carrying money gets one invoice and one payment. Counting
            # vouchers against payments would compare two different things,
            # so the control here is the count of lines that hold money.
            # Not the same unit on each side, and it cannot be: one collection
            # voucher can settle several installments and one installment can
            # take several vouchers. Both numbers are right; they count
            # different things, which is why the money trail above is the
            # check that matters here and this row is context.
            ('Collections / paid lines', source_count('installmentcoll'),
             "SELECT count(*) FROM installment_schedule WHERE paid_amount > 0"),
            ('Commission records',   source_count('agentcommission'),
             "SELECT count(*) FROM commission_record"),
            ('Agent payouts',        source_count('payment'),
             "SELECT count(*) FROM commission_withdrawal"),
            # Count only what the migration created, not what Odoo added on
            # top. account_move also holds 25,862 customer invoices and 25,886
            # payment entries that never existed in the source; counting those
            # against glheader shows a +51,768 "difference" that is not one.
            ('GL vouchers',          source_count('glheader'),
             "SELECT count(*) FROM ir_model_data "
             " WHERE module='a2z' AND model='account.move'"),
            ('GL lines',             source_count('gldetail'),
             "SELECT count(*) FROM account_move_line l "
             "  JOIN ir_model_data d ON d.model='account.move' "
             "   AND d.module='a2z' AND d.res_id=l.move_id"),
            ('Chart of accounts',    source_count('glchart'),
             "SELECT count(*) FROM ir_model_data "
             " WHERE module='a2z' AND model='account.account'"),
        ]
        data['control'] = []
        for label, src, sql in checks:
            odoo = one(client, sql)
            data['control'].append({
                'label': label, 'source': src, 'odoo': odoo,
                'diff': (odoo - src) if isinstance(odoo, int) else None,
            })

        # ── accounting ──────────────────────────────────────────────
        data['moves'] = q(client, """
            SELECT state, move_type, count(*) AS entries,
                   round(sum(amount_total)::numeric, 0) AS amount
              FROM account_move GROUP BY state, move_type
             ORDER BY state, move_type""")
        data['journals'] = q(client, """
            SELECT j.name->>'en_US' AS journal, j.type,
                   count(m.id) AS entries,
                   count(*) FILTER (WHERE m.state='posted') AS posted,
                   count(*) FILTER (WHERE m.state='draft')  AS draft
              FROM account_journal j LEFT JOIN account_move m ON m.journal_id=j.id
             GROUP BY j.name, j.type ORDER BY count(m.id) DESC""")
        # Odoo 19 keeps the account code in `code_store`, a jsonb keyed by
        # company id — there is no `code` column any more.
        cid = one(client, "SELECT id FROM res_company ORDER BY id LIMIT 1", 1)
        data['trial_balance'] = q(client, """
            SELECT a.code_store->>'%(cid)s' AS code, a.name->>'en_US' AS account, a.account_type,
                   round(sum(l.debit)::numeric, 0)  AS debit,
                   round(sum(l.credit)::numeric, 0) AS credit,
                   round(sum(l.balance)::numeric, 0) AS balance,
                   count(*) AS lines
              FROM account_move_line l
              JOIN account_account a ON a.id = l.account_id
              JOIN account_move m ON m.id = l.move_id
             WHERE m.state = 'posted'
             GROUP BY a.code_store, a.name, a.account_type
            HAVING sum(l.debit) <> 0 OR sum(l.credit) <> 0
             ORDER BY abs(sum(l.balance)) DESC LIMIT 40""" % {'cid': cid})
        data['tb_totals'] = q(client, """
            SELECT round(sum(l.debit)::numeric, 0) AS debit,
                   round(sum(l.credit)::numeric, 0) AS credit,
                   round(sum(l.balance)::numeric, 0) AS difference
              FROM account_move_line l JOIN account_move m ON m.id=l.move_id
             WHERE m.state='posted'""")
        data['pnl'] = q(client, """
            SELECT a.account_type,
                   round(sum(l.balance)::numeric, 0) AS balance,
                   count(*) AS lines
              FROM account_move_line l
              JOIN account_account a ON a.id=l.account_id
              JOIN account_move m ON m.id=l.move_id
             WHERE m.state='posted'
               AND a.account_type IN ('income','income_other','expense',
                                      'expense_depreciation','expense_direct_cost')
             GROUP BY a.account_type ORDER BY a.account_type""")
        data['unposted'] = q(client, """
            SELECT j.name->>'en_US' AS journal, count(*) AS draft_entries
              FROM account_move m JOIN account_journal j ON j.id=m.journal_id
             WHERE m.state='draft' GROUP BY j.name ORDER BY count(*) DESC LIMIT 10""")

        # ── partner ledger / receivables ────────────────────────────
        data['receivables'] = q(client, """
            SELECT count(DISTINCT l.partner_id)                AS partners,
                   count(*)                                     AS lines,
                   count(*) FILTER (WHERE l.partner_id IS NULL) AS anonymous_lines,
                   round(sum(l.balance)::numeric, 0)            AS balance
              FROM account_move_line l
              JOIN account_account a ON a.id=l.account_id
              JOIN account_move m ON m.id=l.move_id
             WHERE m.state='posted' AND a.account_type='asset_receivable'""")
        data['ledger_named'] = q(client, """
            SELECT count(*)                                     AS lines,
                   count(*) FILTER (WHERE l.partner_id IS NULL) AS without_partner
              FROM account_move_line l JOIN account_move m ON m.id=l.move_id
             WHERE m.state='posted'""")

        # ── sales / plans ───────────────────────────────────────────
        data['plans'] = q(client, """
            SELECT state, count(*) AS plans,
                   round(sum(total_amount)::numeric, 0) AS contract_value
              FROM installment_plan GROUP BY state ORDER BY count(*) DESC""")
        data['schedule'] = q(client, """
            SELECT state, count(*) AS rows,
                   round(sum(amount)::numeric, 0)      AS due,
                   round(sum(paid_amount)::numeric, 0) AS paid
              FROM installment_schedule GROUP BY state ORDER BY count(*) DESC""")
        data['invoices'] = q(client, """
            SELECT state, payment_state, count(*) AS invoices,
                   round(sum(amount_total)::numeric, 0)    AS total,
                   round(sum(amount_residual)::numeric, 0) AS residual
              FROM account_move WHERE move_type='out_invoice'
             GROUP BY state, payment_state ORDER BY count(*) DESC""")

        # ── commission ──────────────────────────────────────────────
        data['commission_state'] = q(client, """
            SELECT state, count(*) AS records,
                   round(sum(commission_amount)::numeric, 0) AS amount
              FROM commission_record GROUP BY state ORDER BY count(*) DESC""")
        data['commission_stream'] = q(client, """
            SELECT coalesce(stream_type, '(none)') AS stream, count(*) AS records,
                   round(sum(commission_amount)::numeric, 0) AS amount
              FROM commission_record GROUP BY stream_type
             ORDER BY sum(commission_amount) DESC NULLS LAST LIMIT 15""")
        data['commission_links'] = q(client, """
            SELECT count(*)                                    AS records,
                   count(*) FILTER (WHERE installment_plan_id IS NULL) AS no_plan,
                   count(*) FILTER (WHERE project_id IS NULL)  AS no_project,
                   count(*) FILTER (WHERE employee_id IS NULL) AS no_employee
              FROM commission_record""")
        data['withdrawals'] = q(client, """
            SELECT state, count(*) AS withdrawals,
                   round(sum(withdrawal_amount)::numeric, 0) AS amount
              FROM commission_withdrawal GROUP BY state ORDER BY count(*) DESC""")
        data['top_agents'] = q(client, """
            SELECT e.name AS agent,
                   count(*)                                                    AS records,
                   round(sum(c.commission_amount)::numeric, 0)                 AS earned,
                   round(sum(c.commission_amount) FILTER (WHERE c.state='approved')::numeric, 0) AS owed
              FROM commission_record c JOIN hr_employee e ON e.id=c.employee_id
             GROUP BY e.name ORDER BY sum(c.commission_amount) DESC LIMIT 15""")

        # ── investments / royalty ───────────────────────────────────
        data['investments'] = q(client, """
            SELECT state, count(*) AS records,
                   round(sum(amount)::numeric, 0) AS amount
              FROM investment_record GROUP BY state ORDER BY count(*) DESC""")
        data['royalty'] = q(client, """
            SELECT state, count(*) AS lines,
                   round(sum(expected_amount)::numeric, 0) AS expected,
                   round(sum(paid_amount)::numeric, 0)     AS paid
              FROM investment_royalty_line GROUP BY state ORDER BY count(*) DESC""")

        # ── products / inventory / projects / map ───────────────────
        data['projects'] = q(client, """
            SELECT p.name->>'en_US' AS project,
                   count(t.id) AS products
              FROM project_project p
              LEFT JOIN product_template t ON t.real_estate_project_id = p.id
             GROUP BY p.name ORDER BY count(t.id) DESC LIMIT 10""")
        data['stock'] = q(client, """
            SELECT round(sum(q.quantity)::numeric, 0) AS on_hand,
                   count(DISTINCT q.product_id)       AS products
              FROM stock_quant q
              JOIN stock_location loc ON loc.id = q.location_id
             WHERE loc.usage = 'internal'""")
        data['employees'] = q(client, """
            SELECT count(*)                                         AS employees,
                   count(*) FILTER (WHERE legacy_agent_code IS NOT NULL) AS with_agent_code,
                   count(*) FILTER (WHERE work_contact_id IS NOT NULL)   AS with_contact
              FROM hr_employee""")

        # ── the money trail, source to Odoo ─────────────────────────
        # The single figure an accountant checks first: every taka the mother
        # software recorded as received, and where each part of it now sits.
        # Bounced cheques and the plans that were paid but had no schedule are
        # named rather than netted off, because a lump sum that "happens to
        # agree" hides exactly the case worth finding.
        collections = source_rows('installmentcoll')
        def _amt(row):
            try:
                return float(row.get('xamount') or 0)
            except (TypeError, ValueError):
                return 0.0
        bounced = [r for r in collections if (r.get('xstatus') or '').strip() == 'Bounced']
        good = [r for r in collections if r not in bounced]
        data['money_trail'] = {
            'source_vouchers': len(collections),
            'source_received': sum(_amt(r) for r in good),
            'bounced_vouchers': len(bounced),
            'bounced_amount': sum(_amt(r) for r in bounced),
            'odoo_on_schedule': one(client,
                "SELECT round(sum(paid_amount)::numeric, 0) FROM installment_schedule"),
            'odoo_payments': one(client,
                "SELECT round(sum(amount)::numeric, 0) FROM account_payment"),
            'odoo_payment_count': one(client, "SELECT count(*) FROM account_payment"),
        }

        # Whatever is left after the schedule has taken all it can, named
        # rather than left as an unexplained residual. Two shapes only:
        # money from someone who has no sale in the source at all, and money
        # paid beyond a plan's own schedule total — an advance, not a loss.
        with_plan = {r['cus'] for r in q(client,
            "SELECT DISTINCT p.maryland_customer_id AS cus FROM installment_plan ip "
            "JOIN res_partner p ON p.id = ip.partner_id "
            "WHERE p.maryland_customer_id IS NOT NULL") if r.get('cus')}
        paid_by_customer = {r['cus']: float(r['paid'] or 0) for r in q(client,
            "SELECT p.maryland_customer_id AS cus, "
            "       round(coalesce(sum(s.paid_amount), 0)::numeric, 0) AS paid "
            "  FROM installment_plan ip "
            "  JOIN res_partner p ON p.id = ip.partner_id "
            "  LEFT JOIN installment_schedule s ON s.plan_id = ip.id "
            " WHERE p.maryland_customer_id IS NOT NULL GROUP BY 1") if r.get('cus')}
        by_customer = {}
        for row in good:
            key = (row.get('xcus') or '').strip()
            by_customer[key] = by_customer.get(key, 0.0) + _amt(row)
        no_sale = advance = 0.0
        no_sale_n = advance_n = 0
        for key, amount in by_customer.items():
            if key not in with_plan:
                no_sale += amount
                no_sale_n += 1
                continue
            over = amount - paid_by_customer.get(key, 0.0)
            if over > 1:
                advance += over
                advance_n += 1
        # Money the live application recorded after the dump was taken, loaded
        # by step 98. It is not in the dump at all, so without this line Odoo
        # would appear to hold more than the source — reading as an error when
        # it is the opposite, the migration keeping up with the business.
        delta_total = 0.0
        delta_rows = 0
        delta_path = os.path.join(OUT, 'delta_collections.csv')
        if os.path.exists(delta_path):
            with open(delta_path, newline='', encoding='utf-8') as fh:
                for row in csv.DictReader(fh):
                    try:
                        delta_total += float((row.get('Amount') or '0').replace(',', ''))
                        delta_rows += 1
                    except (TypeError, ValueError):
                        pass

        data['money_trail'].update({
            'no_sale_amount': no_sale, 'no_sale_count': no_sale_n,
            'advance_amount': advance, 'advance_count': advance_n,
            'delta_amount': delta_total, 'delta_count': delta_rows,
            # Money from customers whose sale is not in Odoo — the two flat
            # buyers who signed after the dump. Booked as a credit on their
            # account, so it is placed, not missing.
            'unallocated_amount': one(client,
                "SELECT round(coalesce(sum(p.amount), 0)::numeric, 0) "
                "  FROM account_payment p "
                "  JOIN ir_model_data d ON d.model = 'account.payment' "
                "   AND d.module = 'a2z' AND d.res_id = p.id "
                "   AND d.name LIKE 'delta_receipt_%'"),
            'unallocated_count': one(client,
                "SELECT count(*) FROM ir_model_data "
                " WHERE module = 'a2z' AND model = 'account.payment' "
                "   AND name LIKE 'delta_receipt_%'"),
        })

        # The 35 sales the mother software never gave a schedule, and the
        # money that was nonetheless paid against them (step 91).
        # The three live vouchers whose own debits and credits disagree, and
        # what became of each. Traced against the raw dump, not the CSVs.
        data['unbalanced'] = q(client, """
            SELECT d.name AS key,
                   m.ref,
                   m.date,
                   m.state,
                   round(sum(l.debit)::numeric, 0)  AS debit,
                   round(sum(l.credit)::numeric, 0) AS credit,
                   round(coalesce(sum(l.debit) FILTER (
                       WHERE a.code_store->>'1' = '9999'), 0)::numeric, 0)
                 + round(coalesce(sum(l.credit) FILTER (
                       WHERE a.code_store->>'1' = '9999'), 0)::numeric, 0) AS suspense
              FROM ir_model_data d
              JOIN account_move m ON m.id = d.res_id
              JOIN account_move_line l ON l.move_id = m.id
              LEFT JOIN account_account a ON a.id = l.account_id
             WHERE d.module = 'a2z' AND d.model = 'account.move'
               AND d.name IN ('move_JV--68300087', 'move_JV--68300130',
                              'move_PAY-68807601')
             GROUP BY d.name, m.ref, m.date, m.state
             ORDER BY 7 DESC""")

        data['suspense_balance'] = one(client,
            "SELECT round(coalesce(sum(l.balance), 0)::numeric, 0) "
            "  FROM account_move_line l "
            "  JOIN account_account a ON a.id = l.account_id "
            " WHERE a.code_store->>'1' = '9999'")

        data['scheduleless'] = q(client, """
            SELECT ip.name AS plan,
                   round(ip.total_amount::numeric, 0) AS plan_total,
                   round(coalesce(sum(s.paid_amount), 0)::numeric, 0) AS received,
                   count(s.id) AS lines
              FROM installment_plan ip
              LEFT JOIN installment_schedule s ON s.plan_id = ip.id
             WHERE ip.id IN (
                   -- the single line step 91 created carries the plan id in
                   -- its external ID, which is what makes the step idempotent
                   SELECT x.plan_id FROM installment_schedule x
                     JOIN ir_model_data d ON d.res_id = x.id
                    WHERE d.module = 'a2z' AND d.model = 'installment.schedule'
                      AND d.name LIKE 'sched_full_%%')
                OR NOT EXISTS (SELECT 1 FROM installment_schedule x WHERE x.plan_id = ip.id)
             GROUP BY ip.name, ip.total_amount
             ORDER BY 3 DESC""")

        # ── every source table, and where its rows went ─────────────
        # The question "is all the data migrated?" answered table by table
        # rather than in aggregate, with the deliberate exclusions named. The
        # config tables carry all six companies in the dump, so the source
        # figure here is A2Z's own rows (bizid 100) — comparing against the
        # raw file would show a 6x phantom gap.
        data['coverage'] = [
            {'source': 'secus', 'rows': source_count('secus'),
             'landed': 'res.partner', 'odoo': one(client,
                "SELECT count(*) FROM res_partner WHERE maryland_customer_id IS NOT NULL"),
             'note': ''},
            {'source': 'emp', 'rows': source_count('emp'),
             'landed': 'hr.employee', 'odoo': one(client,
                "SELECT count(*) FROM hr_employee"), 'note': "+1 is Odoo's own admin"},
            {'source': 'agent', 'rows': source_count('agent'),
             'landed': 'hr.employee.legacy_agent_code', 'odoo': one(client,
                "SELECT count(*) FROM hr_employee WHERE legacy_agent_code IS NOT NULL"),
             'note': ''},
            {'source': 'salesagentparent', 'rows': source_count('salesagentparent'),
             'landed': 'hr.employee.parent_id', 'odoo': one(client,
                "SELECT count(*) FROM hr_employee WHERE parent_id IS NOT NULL"),
             'note': 'a materialised path repeated per sale — 422 distinct '
                     'child-to-parent pairs, all applied'},
            {'source': 'designation', 'rows': source_count('designation'),
             'landed': 'hr.job', 'odoo': one(client, "SELECT count(*) FROM hr_job"),
             'note': "plus Odoo's own starter jobs"},
            {'source': 'seitem + flats',
             'rows': source_count('seitem') + source_count('flats'),
             'landed': 'product.template', 'odoo': one(client,
                "SELECT count(*) FROM product_template WHERE real_estate_project_id IS NOT NULL"),
             'note': ''},
            {'source': 'salesdt', 'rows': source_count('salesdt'),
             'landed': 'installment.plan', 'odoo': one(client,
                "SELECT count(*) FROM installment_plan"),
             'note': "2 rows carry xstatus 'Deleted' and are skipped"},
            {'source': 'installmentmst', 'rows': source_count('installmentmst'),
             'landed': 'installment.schedule', 'odoo': one(client,
                "SELECT count(*) FROM installment_schedule"),
             'note': '-50,000 corrupt INS-002278, -10 rows whose customer has '
                     'no sale at all, +32 lines step 91 created'},
            {'source': 'installmentcoll', 'rows': source_count('installmentcoll'),
             'landed': 'schedule.paid_amount + account.payment', 'odoo': one(client,
                "SELECT count(*) FROM account_payment"),
             'note': 'money, not rows — see the money trail above'},
            {'source': 'agentcommission', 'rows': source_count('agentcommission'),
             'landed': 'commission.record', 'odoo': one(client,
                "SELECT count(*) FROM commission_record"),
             'note': 'step 13 splits 70 payouts that settle more than one earning'},
            {'source': 'payment', 'rows': source_count('payment'),
             'landed': 'commission.withdrawal', 'odoo': one(client,
                "SELECT count(*) FROM commission_withdrawal"), 'note': ''},
            {'source': 'glchart + glchartsub',
             'rows': source_count('glchart') + source_count('glchartsub'),
             'landed': 'account.account', 'odoo': one(client,
                "SELECT count(*) FROM ir_model_data WHERE module='a2z' AND model='account.account'"),
             'note': "227 imported; Odoo's own chart adds 168 more on top"},
            {'source': 'glheader', 'rows': source_count('glheader'),
             'landed': 'account.move', 'odoo': one(client,
                "SELECT count(*) FROM ir_model_data WHERE module='a2z' AND model='account.move'"),
             'note': 'invoices and payments created on top are counted separately'},
            {'source': 'gldetail', 'rows': source_count('gldetail'),
             'landed': 'account.move.line', 'odoo': one(client,
                "SELECT count(*) FROM account_move_line l JOIN ir_model_data d "
                "ON d.model='account.move' AND d.module='a2z' AND d.res_id=l.move_id"),
             'note': ''},
            {'source': 'agsalary', 'rows': source_count('agsalary'),
             'landed': 'NOT IMPORTED', 'odoo': 0,
             'note': 'agentcommission aggregated per agent per period, and the '
                     'row counts prove it: one agent\'s 28,622 commission rows '
                     'become 67 salary rows. 147 of the 425 agents in both have '
                     'identical totals. Where they differ, agsalary is always '
                     'LOWER (105,496,630 net) because it only counts periods '
                     'already rolled up. Odoo holds the 570,480 detail rows, '
                     'which is the richer of the two.'},
            {'source': 'salestarget', 'rows': 5255,
             'landed': 'NOT IMPORTED', 'odoo': 0,
             'note': "not A2Z's, and A2Z's own row is empty: 5,253 rows carry "
                     "bizid 1, and the single A2Z row is a placeholder for "
                     "\u201cCompany Account\u201d with all 96 of its target and "
                     "achieved columns at zero"},
        ]

        # Agents paid more than their records account for — a property of the
        # source, surfaced rather than smoothed over.
        data['agent_balance'] = q(client, """
            WITH per_agent AS (
                SELECT e.id,
                       coalesce(r.earned, 0) AS earned,
                       coalesce(w.paid, 0)   AS paid
                  FROM hr_employee e
                  LEFT JOIN (SELECT employee_id, sum(net_amount) AS earned
                               FROM commission_record WHERE state <> 'cancelled'
                              GROUP BY 1) r ON r.employee_id = e.id
                  LEFT JOIN (SELECT employee_id, sum(withdrawal_amount) AS paid
                               FROM commission_withdrawal WHERE state = 'paid'
                              GROUP BY 1) w ON w.employee_id = e.id)
            SELECT count(*) FILTER (WHERE paid > earned + 1)              AS overpaid_agents,
                   round(sum(paid - earned) FILTER (WHERE paid > earned + 1)::numeric, 0) AS overpaid_amount,
                   round(sum(earned - paid) FILTER (WHERE paid <= earned + 1)::numeric, 0) AS owed_amount
              FROM per_agent""")

        data['source_totals'] = {
            'commission_amount': source_sum('agentcommission', 'xcommission'),
            'payment_amount': source_sum('payment', 'xamount'),
            'collection_amount': source_sum('installmentcoll', 'xamount'),
            'sales_value': source_sum('salesdt', 'xtotalamt'),
        }
    finally:
        client.close()

    json.dump(data, sys.stdout, indent=1, default=str)


if __name__ == '__main__':
    main()
