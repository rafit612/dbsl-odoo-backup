# -*- coding: utf-8 -*-
"""End-to-end test against a real Asterisk (SIP over WebSocket + WebRTC).

Skipped unless these are set:
  DOTBD_VOIP_LIVE_WS   WebSocket URL, e.g. ws://127.0.0.1:8088/ws
  DOTBD_VOIP_LIVE_CLI  command that runs the Asterisk CLI, e.g. "asterisk"
The PBX needs extension 1001 (password test-1001, webrtc=yes), echo test
numbers 600/601, 700 calling 1001 back, and queue codes *45/*46: see
pbx/asterisk/test/ for the configuration this test was written against.
"""
import os
import shlex
import subprocess
import time
from urllib.parse import urlparse

from odoo.tests import HttpCase, tagged

LIVE_WS = os.environ.get('DOTBD_VOIP_LIVE_WS')
LIVE_CLI = os.environ.get('DOTBD_VOIP_LIVE_CLI')


@tagged('post_install', '-at_install', 'dotbd_voip_live')
class TestLivePbx(HttpCase):

    def _cli(self, command):
        result = subprocess.run(shlex.split(LIVE_CLI) + ['-rx', command],
                                capture_output=True, text=True, timeout=20)
        return result.stdout

    def setUp(self):
        super().setUp()
        if not (LIVE_WS and LIVE_CLI):
            self.skipTest('No live PBX configured (DOTBD_VOIP_LIVE_WS / DOTBD_VOIP_LIVE_CLI).')
        if self.env['ir.module.module']._get('voip').state == 'installed':
            self.skipTest('Enterprise Phone is installed: the bridge replaces this softphone.')
        self._cli('queue remove member PJSIP/1001 from support')

    def test_real_calls(self):
        provider = self.env['dotbd.voip.provider'].create({
            'name': 'Live Asterisk', 'mode': 'prod', 'sequence': 1,
            'ws_server': LIVE_WS, 'pbx_domain': urlparse(LIVE_WS).hostname,
            'recording_policy': 'user', 'queue_login_code': '*45', 'queue_logout_code': '*46',
        })
        admin = self.env.ref('base.user_admin')
        admin.write({
            'dotbd_voip_provider_id': provider.id, 'dotbd_voip_username': '1001',
            'dotbd_voip_secret': 'test-1001', 'dotbd_voip_call_method': 'softphone',
            'dotbd_voip_in_queue': False, 'dotbd_voip_dnd': False,
        })
        Call = self.env['dotbd.voip.call']
        # Only the calls of this run count (a database may hold older real calls).
        before = Call.search([], order='id desc', limit=1).id or 0
        self.start_tour('/odoo', 'dotbd_voip_live_pbx', login='admin', timeout=300)

        new = [('id', '>', before)]
        first = Call.search(new + [('phone_number', '=', '600'), ('user_id', '=', admin.id)], order='id', limit=1)
        self.assertEqual(first.state, 'terminated')
        self.assertGreater(first.duration, 0)
        # The recording is uploaded right after the hang-up.
        for _ in range(20):
            if first.recording_attachment_id:
                break
            time.sleep(0.5)
            first.invalidate_recordset()
        self.assertTrue(first.recording_attachment_id, 'the recording was uploaded')
        self.assertGreater(first.recording_attachment_id.file_size, 1000)
        self.assertEqual(Call.search_count(new + [('phone_number', '=', '600'), ('state', '=', 'terminated')]), 4)
        incoming = Call.search(new + [('direction', '=', 'incoming'), ('user_id', '=', admin.id)], limit=1)
        self.assertEqual(incoming.state, 'terminated')
        self.assertIn('1001', self._cli('queue show support'), 'the agent is really in the Asterisk queue')
        self.assertTrue(admin.dotbd_voip_in_queue)
