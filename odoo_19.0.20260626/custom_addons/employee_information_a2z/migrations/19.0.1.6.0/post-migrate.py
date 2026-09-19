# -*- coding: utf-8 -*-
"""Label withdrawals made before purposes existed.

post_init_hook only runs on a fresh install; an existing database reaches
1.6.0 through an upgrade, and without this every old withdrawal would sit
under "Purpose not set" on the Employee Query page and in the history PDF.
They were all plain commission payouts — nothing else was possible — so they
are labelled as such. Only NULLs are touched, so re-running is harmless and
nothing an accountant has already classified is overwritten.
"""


def migrate(cr, version):
    cr.execute("""
        SELECT res_id FROM ir_model_data
         WHERE module = 'employee_information_a2z'
           AND name = 'withdrawal_purpose_commission'
    """)
    row = cr.fetchone()
    if not row:
        return
    cr.execute("""
        UPDATE commission_withdrawal
           SET withdrawal_purpose_id = %s
         WHERE withdrawal_purpose_id IS NULL
    """, (row[0],))
