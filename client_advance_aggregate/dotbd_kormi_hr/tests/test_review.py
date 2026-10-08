# -*- coding: utf-8 -*-
"""Attendance review through Kormi: grant flags, scope, suite actions, audit.
Skipped on databases without a ZKTeco / Hikvision suite."""
import json
from datetime import timedelta

from odoo import fields
from odoo.tests.common import HttpCase, tagged

from odoo.addons.dotbd_kormi_hr.controllers.auth import SUITE_PREFIXES

PASSWORD = 'KormiReview#2026'


@tagged('post_install', '-at_install')
class TestReview(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.available = 'dotbd_review_state' in cls.env['hr.attendance']._fields
        if not cls.available:
            return
        ICP = cls.env['ir.config_parameter'].sudo()
        for prefix in SUITE_PREFIXES:
            ICP.set_param('%s.enable_hr_review' % prefix, 'True')
        field = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        cls.portal = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Kormi Review Portal', 'login': 'kormi.review@example.com',
            'password': PASSWORD, field: [(6, 0, [cls.env.ref('base.group_portal').id])]})
        Emp = cls.env['hr.employee']
        cls.boss = Emp.create({'name': 'Kormi Review Boss'})
        cls.report = Emp.create({'name': 'Kormi Review Report', 'parent_id': cls.boss.id})
        cls.stranger = Emp.create({'name': 'Kormi Review Stranger'})
        start = fields.Datetime.now() - timedelta(days=2)
        cls.flagged = {}
        for emp in (cls.report, cls.stranger):
            rec = cls.env['hr.attendance'].create({'employee_id': emp.id, 'check_in': start,
                                                   'check_out': start + timedelta(hours=9)})
            rec.with_context(dotbd_reviewing=True).write({
                'dotbd_needs_review': True, 'dotbd_review_state': 'pending',
                'dotbd_flag_reason': 'auto_closed'})
            cls.flagged[emp.id] = rec
        cls.grant = cls.env['kormi.access.grant'].create({
            'user_id': cls.portal.id, 'employee_id': cls.boss.id,
            'scope_type': 'team', 'can_view_team': True})

    def setUp(self):
        super().setUp()
        if not self.available:
            self.skipTest('no attendance suite installed')

    def _call(self, path, params):
        self.authenticate(self.portal.login, PASSWORD)
        body = self.url_open(path, data=json.dumps(
            {'jsonrpc': '2.0', 'method': 'call', 'params': params}),
            headers={'Content-Type': 'application/json'}).json()
        return body.get('result') or body

    def test_needs_a_grant_flag(self):
        self.assertEqual(self._call('/kormi/api/v1/review/list', {})['error'], 'no_grant')

    def test_list_is_scoped(self):
        self.grant.can_view_review = True
        ids = {r['id'] for r in self._call('/kormi/api/v1/review/list', {})['data']['records']}
        self.assertIn(self.flagged[self.report.id].id, ids)
        self.assertNotIn(self.flagged[self.stranger.id].id, ids)

    def test_view_only_cannot_act(self):
        self.grant.can_view_review = True
        result = self._call('/kormi/api/v1/review/act', {
            'attendance_id': self.flagged[self.report.id].id, 'action': 'approve'})
        self.assertEqual(result['error'], 'access_denied')

    def test_fix_approves_with_real_reviewer_and_audit(self):
        self.grant.can_fix_review = True
        rec = self.flagged[self.report.id]
        result = self._call('/kormi/api/v1/review/act', {'attendance_id': rec.id, 'action': 'approve'})
        self.assertTrue(result.get('success'), result)
        rec.invalidate_recordset()
        self.assertEqual(rec.dotbd_review_state, 'approved')
        self.assertEqual(rec.dotbd_reviewed_by, self.portal)
        self.assertTrue(self.env['kormi.audit.log'].sudo().search_count(
            [('action', '=', 'review.approve'), ('res_id', '=', rec.id)]))

    def test_correct_marks_corrected(self):
        self.grant.can_fix_review = True
        rec = self.flagged[self.report.id]
        new_out = fields.Datetime.to_string(rec.check_in + timedelta(hours=8))
        result = self._call('/kormi/api/v1/review/act', {
            'attendance_id': rec.id, 'action': 'correct', 'check_out': new_out})
        self.assertTrue(result.get('success'), result)
        rec.invalidate_recordset()
        self.assertEqual(rec.dotbd_review_state, 'corrected')

    def test_out_of_scope_refused(self):
        self.grant.can_fix_review = True
        result = self._call('/kormi/api/v1/review/act', {
            'attendance_id': self.flagged[self.stranger.id].id, 'action': 'approve'})
        self.assertEqual(result['error'], 'out_of_scope')
