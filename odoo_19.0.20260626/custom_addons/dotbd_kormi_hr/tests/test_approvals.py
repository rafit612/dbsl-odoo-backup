# -*- coding: utf-8 -*-
"""Odoo Approvals (Enterprise) from the app: request, submit, approve, refuse.

Skipped where the `approvals` app is not installed (every Community Odoo).
"""
import base64
import json
import unittest

from odoo import release
from odoo.tests.common import HttpCase, tagged

from odoo.addons.dotbd_kormi_hr.controllers.approvals import approvals_access

PW = 'KormiApproval#2026'
DOC = base64.b64encode(b'%PDF-1.4 kormi approval').decode()


@tagged('post_install', '-at_install')
class TestApprovals(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if 'approval.request' not in cls.env:
            raise unittest.SkipTest('approvals (Enterprise) is not installed')
        gf = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)

        def user(login, *xmlids):
            groups = [cls.env.ref('base.group_user').id] + [cls.env.ref(x).id for x in xmlids]
            return Users.create({'name': login, 'login': login, 'email': login,
                                 'password': PW, gf: [(6, 0, groups)]})

        cls.staff = user('kormi.appr.staff@example.com')
        cls.boss = user('kormi.appr.boss@example.com')
        cls.stranger = user('kormi.appr.stranger@example.com')
        cls.officer = user('kormi.appr.officer@example.com', 'approvals.group_approval_user')
        cls.portal = Users.create({'name': 'Appr Portal', 'login': 'kormi.appr.portal@example.com',
                                   'password': PW,
                                   gf: [(6, 0, [cls.env.ref('base.group_portal').id])]})
        cls.category = cls.env['approval.category'].create({
            'name': 'Kormi Trip', 'has_amount': 'required', 'has_period': 'optional',
            'approval_minimum': 1, 'requirer_document': 'optional',
            'approver_ids': [(0, 0, {'user_id': cls.boss.id})],
        })
        cls.doc_category = cls.env['approval.category'].create({
            'name': 'Kormi Contract', 'requirer_document': 'required', 'approval_minimum': 1,
            'approver_ids': [(0, 0, {'user_id': cls.boss.id})],
        })

    def call(self, user, route, **params):
        self.authenticate(user.login, PW)
        response = self.url_open(
            '/kormi/api/v1/approvals/' + route,
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': params}),
            headers={'Content-Type': 'application/json'})
        payload = response.json()
        self.assertIn('result', payload, 'server error on %s: %s' % (route, payload.get('error') or response.text[:500]))
        return payload['result']

    def new(self, submit=False, **data):
        values = {'category_id': self.category.id, 'name': 'Dhaka trip', 'amount': 5000,
                  'date_start': '2026-10-01T03:00:00Z', 'date_end': '2026-10-03T12:00:00Z',
                  'description': 'Client visit'}
        values.update(data)
        result = self.call(self.staff, 'save', data=values, submit=submit)
        self.assertTrue(result['success'], result)
        return result['data']

    def test_access(self):
        self.assertTrue(approvals_access(self.staff)['can_use_approvals'])
        self.assertFalse(approvals_access(self.staff)['is_approval_officer'])
        self.assertTrue(approvals_access(self.officer)['is_approval_officer'])
        self.assertFalse(approvals_access(self.portal)['can_use_approvals'])
        self.assertEqual(self.call(self.portal, 'meta').get('error'), 'internal_only')

    def test_meta_lists_categories(self):
        data = self.call(self.staff, 'meta')['data']
        trip = next(c for c in data['categories'] if c['name'] == 'Kormi Trip')
        self.assertEqual(trip['fields']['amount'], 'required')
        self.assertTrue(trip['app_supported'])

    def test_request_submit_approve(self):
        row = self.new()
        self.assertEqual(row['status'], 'new')
        self.assertEqual([a['user']['id'] for a in row['approvers']], [self.boss.id])
        submitted = self.call(self.staff, 'act', request_id=row['id'], action='submit')
        self.assertTrue(submitted['success'], submitted)
        self.assertEqual(submitted['data']['status'], 'pending')
        queue = self.call(self.boss, 'list', scope='to_review')['data']['requests']
        self.assertIn(row['id'], [r['id'] for r in queue])
        self.assertFalse(self.call(self.stranger, 'get', request_id=row['id'])['success'])
        approved = self.call(self.boss, 'act', request_id=row['id'], action='approve')
        self.assertTrue(approved['success'], approved)
        self.assertEqual(approved['data']['status'], 'approved')
        summary = self.call(self.staff, 'summary')['data']
        self.assertGreaterEqual(summary['mine']['approved'], 1)

    def test_refuse_with_reason_and_withdraw(self):
        row = self.new(submit=True)
        self.assertEqual(row['status'], 'pending')
        refused = self.call(self.boss, 'act', request_id=row['id'], action='refuse',
                            reason='Budget is closed')
        self.assertEqual(refused['data']['status'], 'refused')
        withdrawn = self.call(self.boss, 'act', request_id=row['id'], action='withdraw')
        self.assertTrue(withdrawn['success'], withdrawn)
        self.assertEqual(withdrawn['data']['status'], 'pending')

    def test_required_field_and_document(self):
        result = self.call(self.staff, 'save', submit=True, data={
            'category_id': self.category.id, 'name': 'No amount'})
        self.assertEqual(result.get('error'), 'missing_fields')
        doc = self.call(self.staff, 'save', submit=True,
                        data={'category_id': self.doc_category.id, 'name': 'Contract'})
        self.assertEqual(doc.get('error'), 'refused')            # Odoo wants a document
        ok_ = self.call(self.staff, 'save', submit=True,
                        data={'category_id': self.doc_category.id, 'name': 'Contract'},
                        files=[{'name': 'c.pdf', 'data': DOC, 'mimetype': 'application/pdf'}])
        self.assertTrue(ok_['success'], ok_)
        self.assertEqual(ok_['data']['status'], 'pending')

    def test_cancel_draft_delete(self):
        row = self.new(submit=True)
        cancelled = self.call(self.staff, 'act', request_id=row['id'], action='cancel')
        if release.version_info[0] < 19 and not cancelled['success']:
            # Odoo 18 writes the approver lines without sudo: an owner who is
            # not an approver is refused there, in Odoo web as in the app.
            self.assertEqual(cancelled['error'], 'refused')
            return
        self.assertEqual(cancelled['data']['status'], 'cancel')
        # Odoo lets an approver (not the owner) put it back to draft.
        self.assertEqual(self.call(self.staff, 'act', request_id=row['id'], action='draft')
                         .get('error'), 'not_allowed')
        drafted = self.call(self.boss, 'act', request_id=row['id'], action='draft')
        self.assertTrue(drafted['success'], drafted)
        self.assertEqual(drafted['data']['status'], 'new')
        self.assertTrue(self.call(self.staff, 'act', request_id=row['id'], action='delete')['success'])

    def test_search_filters_and_group_by(self):
        trip = self.new(name='Chittagong trip', submit=True)
        self.new(name='Sylhet visit')
        meta = self.call(self.staff, 'meta')['data']['search']
        self.assertIn('approved', [f['key'] for f in meta['filters']])
        found = self.call(self.staff, 'list', search='chittagong')['data']['requests']
        self.assertEqual([r['id'] for r in found], [trip['id']])
        pending = self.call(self.staff, 'list', filters=['submitted'])['data']['requests']
        self.assertEqual([r['id'] for r in pending], [trip['id']])
        groups = self.call(self.officer, 'list', scope='all', group_by='category')['data']['groups']
        mine = next(g for g in groups if g['label'] == 'Kormi Trip')
        self.assertGreaterEqual(mine['count'], 2)
        rows = self.call(self.officer, 'list', scope='all', group_by='category',
                         group_value=mine['value'])['data']
        self.assertEqual(rows['count'], mine['count'])
        by_owner = self.call(self.officer, 'list', scope='all', search='Kormi Trip',
                             search_in='category', filters=['my_requests'])['data']
        self.assertEqual(by_owner['count'], 0)            # the officer asked for none

    def test_officer_sees_all(self):
        self.new()
        self.assertEqual(self.call(self.staff, 'list', scope='all').get('error'), 'access_denied')
        rows = self.call(self.officer, 'list', scope='all')['data']['requests']
        self.assertTrue(rows)
