#!/usr/bin/env python3
"""Where has the migration got to? Read straight from the target database.

    tools/progress.py            once
    tools/progress.py --watch    every 30s until interrupted

Safe to run while a step is mid-flight — it only reads.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conn as C

SQL = """
SELECT 'customers'            AS what, count(*)::text AS n FROM res_partner WHERE maryland_customer_id IS NOT NULL
UNION ALL SELECT 'employees',          count(*)::text FROM hr_employee
UNION ALL SELECT 'products',           count(*)::text FROM product_template WHERE default_code LIKE 'PN-%' OR default_code LIKE 'FN-%'
UNION ALL SELECT 'plans',              count(*)::text FROM installment_plan
UNION ALL SELECT '  in progress',      count(*)::text FROM installment_plan WHERE state = 'in_progress'
UNION ALL SELECT '  completed',        count(*)::text FROM installment_plan WHERE state = 'completed'
UNION ALL SELECT '  still draft',      count(*)::text FROM installment_plan WHERE state = 'draft'
UNION ALL SELECT 'schedule lines',     count(*)::text FROM installment_schedule
UNION ALL SELECT '  carrying money',   count(*)::text FROM installment_schedule WHERE paid_amount > 0
UNION ALL SELECT '  awaiting invoice', count(*)::text FROM installment_schedule WHERE paid_amount > 0 AND invoice_id IS NULL
UNION ALL SELECT 'invoices',           count(*)::text FROM account_move WHERE move_type = 'out_invoice'
UNION ALL SELECT '  fully paid',       count(*)::text FROM account_move WHERE move_type = 'out_invoice' AND payment_state = 'paid'
UNION ALL SELECT '  residual left',    to_char(coalesce(sum(amount_residual),0),'FM999,999,999,999') FROM account_move WHERE move_type = 'out_invoice'
UNION ALL SELECT 'payments',           count(*)::text FROM account_payment
UNION ALL SELECT '  unmatched',        count(*)::text FROM account_payment WHERE is_matched = false
UNION ALL SELECT 'legacy entries',     count(*)::text FROM account_move WHERE move_type = 'entry'
UNION ALL SELECT '  posted',           count(*)::text FROM account_move WHERE move_type = 'entry' AND state = 'posted'
UNION ALL SELECT 'commission records', count(*)::text FROM commission_record
UNION ALL SELECT '  linked to a plan', count(*)::text FROM commission_record WHERE installment_plan_id IS NOT NULL
UNION ALL SELECT 'withdrawals',        count(*)::text FROM commission_withdrawal
UNION ALL SELECT 'investments',        count(*)::text FROM investment_record
UNION ALL SELECT 'projects',           count(*)::text FROM project_project WHERE is_real_estate = true
"""

watch = '--watch' in sys.argv
client = C.connect()
try:
    while True:
        rc, out, err = C.run_sql(client, SQL)
        print(time.strftime('=== %H:%M:%S ==='))
        print((out or err).strip())
        if not watch:
            break
        time.sleep(30)
finally:
    client.close()
