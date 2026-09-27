# -*- coding: utf-8 -*-
"""Shared setup for the accounting tests.

These tests need a chart of accounts: `account.tax.tax_group_id` is NOT NULL
and defaults from the chart, and the invoice/payment workflow needs journals
and accounts. A freshly created database (CI, a new dev machine) has none,
where the tests used to fail as `NotNullViolation on tax_group_id` and
`payment_state False != 'paid'` — failures that point at the tax and the
workflow rather than at the missing chart.

Loading the generic chart here keeps the tests self-sufficient wherever they
run, and is a no-op on a database that already has one.
"""
from odoo.tests.common import TransactionCase


class WooAccountingCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._ensure_chart_of_accounts()

    @classmethod
    def _ensure_chart_of_accounts(cls):
        company = cls.env.company
        if company.chart_template:
            return
        cls.env['account.chart.template'].try_loading(
            'generic_coa', company=company, install_demo=False)
