import re

from odoo.exceptions import UserError
from odoo.tests import tagged

from .test_lc_costing import LcCostingCase


@tagged('post_install', '-at_install')
class TestLcAccounting(LcCostingCase):
    """Optional journal entries for LC charges (AD-23): off by default, then booked once switched on."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Account = cls.env['account.account']
        cls.clearing = Account.create({'name': 'LC Charges Clearing', 'code': 'MT1901', 'account_type': 'asset_current'})
        cls.deposit = Account.create({'name': 'LC Margin Deposit', 'code': 'MT1902', 'account_type': 'asset_current'})
        cls.bank = Account.create({'name': 'LC Bank', 'code': 'MT1903', 'account_type': 'asset_cash'})
        cls.journal = cls.env['account.journal'].create({'name': 'LC Entries', 'code': 'MTLC', 'type': 'general'})
        cls.margin.account_id = cls.deposit

    def _switch_on(self):
        self.company.write({'mt_lc_post_entries': True, 'mt_lc_journal_id': self.journal.id,
                            'mt_lc_clearing_account_id': self.clearing.id, 'mt_lc_bank_account_id': self.bank.id})

    def _balance(self, account):
        lines = self.env['account.move.line'].search([('account_id', '=', account.id), ('parent_state', '=', 'posted')])
        return sum(lines.mapped('balance'))

    def test_off_by_default_books_nothing(self):
        self.assertFalse(self.company.mt_lc_post_entries)
        shipment = self._shipment_with_goods([(self.mother, 1000.0, 300.0)])
        line = self._charge(shipment, self.duty, 30000.0)
        self.assertFalse(line.move_id)

    def test_charge_waits_on_clearing_then_moves_into_stock(self):
        self._switch_on()
        shipment = self._shipment_with_goods([(self.mother, 1000.0, 300.0)])
        line = self._charge(shipment, self.duty, 30000.0)
        self.assertEqual(line.move_id.state, 'posted')
        self.assertEqual(line.credit_account_id, self.bank)
        self.assertAlmostEqual(self._balance(self.clearing), 30000.0, places=2)
        self.assertAlmostEqual(self._balance(self.bank), -30000.0, places=2)
        cost = self._landed(shipment)
        self.assertEqual(cost.cost_lines.account_id, self.clearing,
                         'the landed cost takes the charge off the clearing account')

    def test_deposit_is_collateral_released_back_to_the_bank(self):
        """The client's accountant (2026-09-24): margin is an asset, released to the main bank account."""
        self._switch_on()
        self._charge(self._shipment_with_goods([(self.mother, 1000.0, 300.0)]), self.margin, 100000.0)
        self.assertAlmostEqual(self._balance(self.deposit), 100000.0, places=2)
        self.assertAlmostEqual(self._balance(self.bank), -100000.0, places=2)
        self.lc.margin_settled = 90000.0
        self.lc.action_mt_book_settlement()
        self.assertAlmostEqual(self._balance(self.deposit), 10000.0, places=2)
        self.assertAlmostEqual(self._balance(self.bank), -10000.0, places=2, msg='released back to the main bank')
        payable = self.vendor.property_account_payable_id
        self.assertFalse(self.env['account.move.line'].search([
            ('account_id', '=', payable.id), ('move_id', 'in', self.lc.mt_move_ids.ids)]),
            'the supplier is paid by its own bill, never from the margin')
        with self.assertRaises(UserError):
            self.lc.action_mt_book_settlement()  # nothing new to book
        self.lc.refund_received = 10000.0
        self.lc.action_mt_book_refund()
        self.assertAlmostEqual(self._balance(self.deposit), 0.0, places=2)

    def test_missing_accounts_are_named(self):
        self._switch_on()
        self.vat.account_id = False
        shipment = self._shipment_with_goods([(self.mother, 1000.0, 300.0)])
        with self.assertRaisesRegex(UserError, re.escape(self.vat.name)):
            self._charge(shipment, self.vat, 45000.0)

    def test_cancelling_reverses_the_entry(self):
        self._switch_on()
        line = self._charge(self._shipment_with_goods([(self.mother, 1000.0, 300.0)]), self.duty, 30000.0)
        line.action_cancel()
        self.assertFalse(line.move_id)
        self.assertAlmostEqual(self._balance(self.clearing), 0.0, places=2)
