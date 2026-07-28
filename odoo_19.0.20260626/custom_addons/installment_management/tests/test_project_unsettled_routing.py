# -*- coding: utf-8 -*-

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestProjectUnsettledRouting(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.investor = cls.env['res.partner'].create({
            'name': 'Routing Test Investor',
        })
        cls.agency = cls.env['res.partner'].create({
            'name': 'Routing Test Agency',
            'is_company': True,
        })
        cls.ICP = cls.env['ir.config_parameter'].sudo()

    def _set_global_route(self, destination='company', partner=False):
        self.ICP.set_param(
            'installment_management.unsettled_amount_destination', destination
        )
        self.ICP.set_param(
            'installment_management.unsettled_agency_partner_id',
            partner.id if partner else False,
        )

    def _create_project(self, name, **extra):
        values = {
            'name': name,
            'is_real_estate': True,
        }
        values.update(extra)
        return self.env['project.project'].create(values)

    def _create_investment(self, project):
        return self.env['investment.record'].create({
            'partner_id': self.investor.id,
            'project_id': project.id,
            'amount': 100000.0,
            'start_date': fields.Date.today(),
            'duration_years': 3,
        })

    def test_global_setting_is_only_a_new_project_default(self):
        self._set_global_route('agency', self.agency)
        agency_project = self._create_project('Agency Route Project')
        self.assertEqual(agency_project.unsettled_amount_destination, 'agency')
        self.assertEqual(agency_project.unsettled_agency_partner_id, self.agency)

        self._set_global_route('company')
        company_project = self._create_project('Company Route Project')
        self.assertEqual(company_project.unsettled_amount_destination, 'company')
        self.assertFalse(company_project.unsettled_agency_partner_id)

        # Existing project is independent from later global changes.
        self.assertEqual(agency_project.unsettled_amount_destination, 'agency')
        self.assertEqual(agency_project.unsettled_agency_partner_id, self.agency)

    def test_agency_project_requires_partner(self):
        self._set_global_route('company')
        with self.assertRaises(ValidationError):
            self._create_project(
                'Invalid Agency Project',
                unsettled_amount_destination='agency',
                unsettled_agency_partner_id=False,
            )

    def test_investment_route_is_project_controlled_and_frozen(self):
        self._set_global_route('company')
        project = self._create_project(
            'Frozen Route Project',
            unsettled_amount_destination='agency',
            unsettled_agency_partner_id=self.agency.id,
        )
        investment = self._create_investment(project)
        self.assertEqual(investment.unsettled_amount_destination, 'agency')
        self.assertEqual(investment.unsettled_agency_partner_id, self.agency)

        # Direct investment edits are ignored; the project remains authoritative.
        investment.write({
            'unsettled_amount_destination': 'company',
            'unsettled_agency_partner_id': False,
        })
        self.assertEqual(investment.unsettled_amount_destination, 'agency')
        self.assertEqual(investment.unsettled_agency_partner_id, self.agency)

        investment._freeze_unsettled_routing()
        investment.with_context(skip_investment_sync=True).write({'state': 'confirmed'})
        project.write({
            'unsettled_amount_destination': 'company',
            'unsettled_agency_partner_id': False,
        })

        # A confirmed investment keeps its snapshot after the project changes.
        self.assertEqual(investment.unsettled_amount_destination, 'agency')
        self.assertEqual(investment.unsettled_agency_partner_id, self.agency)

    def test_project_commission_remainder_uses_decimal_accuracy(self):
        precision = self.env['decimal.precision'].search([
            ('name', '=', 'Commission Rate'),
        ], limit=1)
        self.assertTrue(precision)
        precision.digits = 4

        project = self._create_project(
            'Four Decimal Split Project',
            split_company_percent=82.1234,
            split_agency_percent=6.0,
            incharge_type='percent',
            incharge_percent=1.0,
        )
        self.assertAlmostEqual(project.split_commission_percent, 10.8766, places=4)
