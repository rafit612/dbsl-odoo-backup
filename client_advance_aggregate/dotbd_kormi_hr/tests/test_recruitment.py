# -*- coding: utf-8 -*-
"""Recruitment for internal users: what they see, move, open and note.

Skipped where hr_recruitment is not installed. On Odoo 18 the person and the
CV live on hr.candidate; the endpoints must still return the name and the CV.
"""
import base64
import json
import unittest

from odoo.tests.common import HttpCase, tagged

from odoo.addons.dotbd_kormi_hr.controllers.recruitment import recruitment_access

PW = 'KormiRecruit#2026'
CV = b'%PDF-1.4 kormi recruitment test'


@tagged('post_install', '-at_install')
class TestRecruitment(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if 'hr.applicant' not in cls.env:
            raise unittest.SkipTest('hr_recruitment is not installed')
        gf = 'group_ids' if 'group_ids' in cls.env['res.users']._fields else 'groups_id'
        Users = cls.env['res.users'].with_context(no_reset_password=True)

        def user(login, *xmlids):
            groups = [cls.env.ref('base.group_user').id] + [cls.env.ref(x).id for x in xmlids]
            # Real recruiters have an e-mail: Odoo 18 refuses to post a note
            # for a user without one.
            return Users.create({'name': login, 'login': login, 'email': login,
                                 'password': PW, gf: [(6, 0, groups)]})

        cls.officer = user('kormi.rec.officer@example.com',
                           'hr_recruitment.group_hr_recruitment_user')
        cls.plain = user('kormi.rec.plain@example.com')
        cls.portal = Users.create({'name': 'Rec Portal', 'login': 'kormi.rec.portal@example.com',
                                   'password': PW,
                                   gf: [(6, 0, [cls.env.ref('base.group_portal').id])]})
        cls.job = cls.env['hr.job'].create({'name': 'Kormi Test Role'})
        vals = {'job_id': cls.job.id}
        Applicant = cls.env['hr.applicant']
        if 'candidate_id' in Applicant._fields:          # Odoo 18
            cls.candidate = cls.env['hr.candidate'].create({
                'partner_name': 'Ayesha Rahman', 'email_from': 'ayesha@example.com'})
            vals['candidate_id'] = cls.candidate.id
        else:                                            # 19 / 19.5
            cls.candidate = None
            vals.update(partner_name='Ayesha Rahman', email_from='ayesha@example.com')
        cls.applicant = Applicant.create(vals)
        holder = cls.candidate or cls.applicant
        cls.cv = cls.env['ir.attachment'].create({
            'name': 'ayesha_cv.pdf', 'res_model': holder._name, 'res_id': holder.id,
            'raw': CV, 'mimetype': 'application/pdf'})

    def new_applicant(self, name, job=None):
        vals = {'job_id': (job or self.job).id}
        if self.candidate is not None:                   # Odoo 18
            vals['candidate_id'] = self.env['hr.candidate'].create({'partner_name': name}).id
        else:
            vals['partner_name'] = name
        return self.env['hr.applicant'].create(vals)

    def call(self, user, route, **params):
        self.authenticate(user.login, PW)
        response = self.url_open(
            route if route.startswith('/') else '/kormi/api/v1/recruitment/' + route,
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': params}),
            headers={'Content-Type': 'application/json'})
        payload = response.json()
        self.assertIn('result', payload, 'server error on %s: %s' % (route, payload.get('error') or response.text[:500]))
        return payload['result']

    def test_flags_follow_recruitment_groups(self):
        self.assertTrue(recruitment_access(self.officer)['can_view_recruitment'])
        self.assertTrue(recruitment_access(self.officer)['can_manage_recruitment'])
        self.assertFalse(recruitment_access(self.plain)['can_view_recruitment'])
        self.assertFalse(recruitment_access(self.portal)['can_view_recruitment'])

    def test_officer_sees_job_application_and_stages(self):
        jobs = self.call(self.officer, 'jobs')
        self.assertTrue(jobs['success'], jobs)
        self.assertIn(self.job.id, [j['id'] for j in jobs['data']['records']])

        result = self.call(self.officer, 'applications', job_id=self.job.id)
        self.assertTrue(result['success'], result)
        rows = result['data']['records']
        self.assertEqual([r['name'] for r in rows], ['Ayesha Rahman'])
        self.assertEqual(rows[0]['email'], 'ayesha@example.com')
        self.assertEqual(rows[0]['attachments'], 1)
        self.assertTrue(result['data']['stages'])
        self.assertEqual(sum(s['count'] for s in result['data']['stages']), 1)

    def test_detail_lists_cv_and_downloads_it(self):
        detail = self.call(self.officer, 'applicant', applicant_id=self.applicant.id)
        self.assertTrue(detail['success'], detail)
        files = detail['data']['attachments_list']
        self.assertEqual([f['name'] for f in files], ['ayesha_cv.pdf'])
        got = self.call(self.officer, 'attachment', attachment_id=files[0]['id'])
        self.assertTrue(got['success'], got)
        self.assertEqual(base64.b64decode(got['data']['content']), CV)

    def test_move_stars_and_note(self):
        detail = self.call(self.officer, 'applicant', applicant_id=self.applicant.id)['data']
        other = next(s for s in detail['stages'] if s['id'] != detail['stage']['id'])
        moved = self.call(self.officer, 'move', applicant_id=self.applicant.id, stage_id=other['id'])
        self.assertTrue(moved['success'], moved)
        self.assertEqual(self.applicant.stage_id.id, other['id'])

        starred = self.call(self.officer, 'priority', applicant_id=self.applicant.id, priority=2)
        self.assertTrue(starred['success'], starred)
        self.assertEqual(self.applicant.priority, '2')

        noted = self.call(self.officer, 'note', applicant_id=self.applicant.id, body='Strong Odoo skills')
        self.assertTrue(noted['success'], noted)
        self.assertIn('Strong Odoo skills',
                      ' '.join(m.body or '' for m in self.applicant.message_ids))

    def test_plain_internal_and_portal_are_refused(self):
        plain = self.call(self.plain, 'applications', job_id=self.job.id)
        self.assertFalse(plain['success'])
        self.assertEqual(plain['error'], 'access_denied')
        portal = self.call(self.portal, 'jobs')
        self.assertFalse(portal['success'])
        self.assertEqual(portal['error'], 'internal_only')
        files = self.call(self.plain, 'attachment', attachment_id=self.cv.id)
        self.assertFalse(files['success'])

    def test_many_new_applications_make_one_notification(self):
        Rows = self.env['kormi.notification'].sudo()
        FEED = '/kormi/api/v1/notifications/feed'

        def shown():
            return Rows.search([('user_id', '=', self.officer.id),
                                ('kind', '=', 'new_applicants'), ('applicant_count', '>', 0)])

        # First look sets the starting point: existing applications are old news.
        first = self.call(self.officer, FEED)
        self.assertEqual([n for n in first['data']['notifications'] if n['kind'] == 'new_applicants'], [])
        other = self.env['hr.job'].create({'name': 'Kormi Second Role'})
        for i in range(8):
            self.new_applicant('Applicant %d' % i)
        for i in range(4):
            self.new_applicant('Other %d' % i, job=other)

        feed = self.call(self.officer, FEED)['data']
        grouped = [n for n in feed['notifications'] if n['kind'] == 'new_applicants']
        self.assertEqual(len(grouped), 1, grouped)
        self.assertEqual(grouped[0]['count'], 12)
        self.assertEqual(grouped[0]['title'], '12 people applied')
        self.assertEqual(grouped[0]['body'], 'Kormi Test Role: 8 · Kormi Second Role: 4')
        self.assertTrue(grouped[0]['popup'])

        # More before it is read: the same notification grows.
        for i in range(3):
            self.new_applicant('Late %d' % i)
        Rows._sync_applicants(self.officer)
        self.assertEqual(len(shown()), 1)
        self.assertEqual(shown().applicant_count, 15)
        self.assertEqual(shown().id, grouped[0]['id'])

        # Once read, the next application starts a new one.
        shown().read_at = '2026-01-01 00:00:00'
        self.new_applicant('Sadia Rahman')
        Rows._sync_applicants(self.officer)
        newest = shown()[0]
        self.assertEqual(newest.applicant_count, 1)
        self.assertEqual(newest.title, 'New application: Sadia Rahman')
        self.assertEqual(newest.body, 'Applied for Kormi Test Role')

    def test_new_application_notice_needs_access_and_switch(self):
        Rows = self.env['kormi.notification'].sudo()
        for user in (self.plain, self.portal):
            Rows._sync_applicants(user)
        self.new_applicant('Nobody Hears')
        for user in (self.plain, self.portal):
            Rows._sync_applicants(user)
        self.assertFalse(Rows.search([('user_id', 'in', (self.plain | self.portal).ids),
                                      ('kind', '=', 'new_applicants')]))

        self.env['kormi.config'].get_singleton().notify_new_applicants = False
        Rows._sync_applicants(self.officer)
        self.assertFalse(Rows.search([('user_id', '=', self.officer.id),
                                      ('kind', '=', 'new_applicants')]))
