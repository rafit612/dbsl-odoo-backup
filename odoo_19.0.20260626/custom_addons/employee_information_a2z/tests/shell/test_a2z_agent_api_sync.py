# ══════════════════════════════════════════════════════════════════════════
#  A2Z live agent sync (getAgents.php) — v19.0.1.3.0
#
#  Runs against a real database with a real snapshot of the endpoint's
#  payload, served through a stubbed `requests` so failures can be forced.
#  Expected counts are derived from the database, never hard-coded, so the
#  same script is valid on the test copy and on production data.
#
#    odoo-bin shell -c <conf> -d <db> --no-http < test_a2z_agent_api_sync.py
#  with the payload at A2Z_AGENTS_JSON (default /tmp/a2z_agents_payload.json).
#  Everything is rolled back at the end.
# ══════════════════════════════════════════════════════════════════════════
import json
import os
import types

import requests as real_requests

import odoo
from odoo import api
from odoo.exceptions import AccessError
from odoo.addons.employee_information_a2z.models import a2z_agent_sync as sync_mod

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

PAYLOAD_PATH = os.environ.get('A2Z_AGENTS_JSON', '/tmp/a2z_agents_payload.json')
PAYLOAD = json.load(open(PAYLOAD_PATH))
assert PAYLOAD.get('success') is True and PAYLOAD['data'], 'bad fixture'

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1) or env.ref('base.user_admin')
env = env(user=_admin)
Log = env['a2z.agent.sync.log']
Emp = env['hr.employee'].with_context(active_test=False)

# ── stubbed transport ───────────────────────────────────────────────────
class FakeResponse:
    def __init__(self, status=200, payload=None, not_json=False):
        self.status_code = status
        self._payload = payload
        self._not_json = not_json
    def json(self):
        if self._not_json:
            raise ValueError('not json')
        return self._payload

CALLS = []
MODE = {'fn': lambda: FakeResponse(payload=PAYLOAD)}
def fake_get(url, **kwargs):
    CALLS.append((url, kwargs))
    return MODE['fn']()
sync_mod.requests = types.SimpleNamespace(get=fake_get, exceptions=real_requests.exceptions)

def serve(fn):
    MODE['fn'] = fn

# ── what the payload says should happen, computed from the DB ───────────
rows100 = [r for r in PAYLOAD['data'] if str(r.get('bizid')) == '100']
by_code = {r['xagent']: r for r in rows100}
sl_to_code = {str(r['xagsl']): r['xagent'] for r in rows100}
existing_codes = set(Emp.search([('legacy_agent_code', '!=', False)]).mapped('legacy_agent_code'))
expected_new = sorted((c for c in by_code if c not in existing_codes),
                      key=lambda c: int(by_code[c]['xagsl']))
if not expected_new:
    # The real 12-hour sync already brought this DB up to date. Re-create the
    # "new agents" situation inside this (rolled-back) transaction by removing
    # the employees that sync created — they carry no sales or commissions yet.
    recent = Log.search([('state', '=', 'success'), ('count_created', '>', 0),
                         ('trigger', '!=', 'wizard')], limit=1)
    victims_new = recent.created_employee_ids.with_context(active_test=False)
    assert victims_new, 'nothing new and no earlier sync to replay'
    env['commission.record'].search_count([('employee_id', 'in', victims_new.ids)]) == 0 or \
        (_ for _ in ()).throw(AssertionError('sync-created agents already have commissions'))
    victims_new.unlink()
    existing_codes = set(Emp.search([('legacy_agent_code', '!=', False)]).mapped('legacy_agent_code'))
    expected_new = sorted((c for c in by_code if c not in existing_codes),
                          key=lambda c: int(by_code[c]['xagsl']))
    print('   fixture: DB was already synced; replaying the last sync (%d agents removed in-transaction)'
          % len(expected_new))
before_total = Emp.search_count([('legacy_agent_code', '!=', False)])
print('   fixture: %d agents in company 100, %d already in this DB, %d new expected'
      % (len(by_code), len(by_code) - len(expected_new), len(expected_new)))
assert expected_new, 'nothing new to sync — the fixture proves nothing on this DB'

# a correction made in Odoo that no sync may undo
victim = Emp.search([('legacy_agent_code', 'in', sorted(existing_codes & set(by_code)))], limit=1)
other_upline = Emp.search([('legacy_agent_code', '!=', False), ('id', '!=', victim.id),
                           ('id', 'not in', victim.child_ids.ids)], limit=1)
victim.write({'name': 'CORRECTED IN ODOO', 'mobile_phone': '01999999999',
              'parent_id': other_upline.id})
ok('fixture: manual correction on %s (name, mobile, upline moved to %s)'
   % (victim.legacy_agent_code, other_upline.legacy_agent_code))

# ══════ 1. cron path ══════
cron = env.ref('employee_information_a2z.ir_cron_a2z_agent_sync')
assert cron.active and cron.interval_number == 12 and cron.interval_type == 'hours', \
    (cron.active, cron.interval_number, cron.interval_type)
assert cron.code.strip() == 'model._cron_sync_agents()'
ok('scheduled action "%s" is active and runs every 12 hours' % cron.name)

n_logs = Log.search_count([])
Log._cron_sync_agents()
log = Log.search([], limit=1)
assert Log.search_count([]) == n_logs + 1
assert log.trigger == 'cron' and log.state == 'success', (log.trigger, log.state, log.message)
assert CALLS and CALLS[-1][0] == 'https://a2zbusinesssolution.org/api/getAgents.php', CALLS[-1:]
ok('the cron fetched the configured endpoint and logged a successful run')

assert log.count_created == len(expected_new), (log.count_created, len(expected_new))
assert sorted(log.created_employee_ids.mapped('legacy_agent_code'),
              key=lambda c: int(by_code[c]['xagsl'])) == expected_new
assert Emp.search_count([('legacy_agent_code', '!=', False)]) == before_total + len(expected_new)
ok('created exactly the %d missing agents (%s … %s) and the log names every one'
   % (len(expected_new), expected_new[0], expected_new[-1]))

assert log.count_fetched == len(rows100), (log.count_fetched, len(rows100))
other_codes = {r['xagent'] for r in PAYLOAD['data'] if str(r.get('bizid')) != '100'}
assert not (set(log.created_employee_ids.mapped('legacy_agent_code')) - set(by_code))
ok('only company 100 was read (%d rows); the other companies\' %d reused codes never entered'
   % (log.count_fetched, len(other_codes)))

# ══════ 2. the MLM tree ══════
wrong, orphan, new_under_new = [], [], 0
for e in log.created_employee_ids:
    ref = str(by_code[e.legacy_agent_code].get('xrefid') or '')
    want = sl_to_code.get(ref) if ref not in ('', '0') else None
    if not want:
        continue
    if not e.parent_id:
        orphan.append(e.legacy_agent_code)
    elif e.parent_id.legacy_agent_code != want:
        wrong.append((e.legacy_agent_code, e.parent_id.legacy_agent_code, want))
    if want in expected_new:
        new_under_new += 1
assert not wrong, wrong[:5]
assert not orphan, orphan[:5]
ok('every new agent hangs under the upline A2Z names (serial→code translated), '
   'including %d referred by another agent created in the same run' % new_under_new)

no_job = log.created_employee_ids.filtered(lambda e: not e.job_id)
assert not no_job, no_job.mapped('legacy_agent_code')
bad_job = [(e.legacy_agent_code, e.job_id.name, by_code[e.legacy_agent_code]['xdoctype'])
           for e in log.created_employee_ids if e.job_id.name != by_code[e.legacy_agent_code]['xdoctype']]
assert not bad_job, bad_job[:5]
ok('every new agent carries the designation (job) A2Z gives them')

deleted = [c for c in expected_new if by_code[c].get('xrecflag') == 'Deleted']
assert all(not Emp.search([('legacy_agent_code', '=', c)]).active for c in deleted)
live = [c for c in expected_new if by_code[c].get('xrecflag') != 'Deleted']
assert all(Emp.search([('legacy_agent_code', '=', c)]).active for c in live)
sample = Emp.search([('legacy_agent_code', '=', live[-1])])
assert sample.mobile_phone == (by_code[live[-1]].get('xmobile') or False), (sample.mobile_phone,)
ok('active/archived follows A2Z (%d deleted→archived), and details came across '
   '(%s → %s, %s)' % (len(deleted), sample.legacy_agent_code, sample.name, sample.mobile_phone))

victim.invalidate_recordset()
assert victim.name == 'CORRECTED IN ODOO' and victim.mobile_phone == '01999999999'
assert victim.parent_id == other_upline
ok('the Odoo correction on %s survived: name, mobile and moved upline untouched'
   % victim.legacy_agent_code)

# ══════ 3. re-running ══════
Log._cron_sync_agents()
log2 = Log.search([], limit=1)
assert log2.state == 'success' and log2.count_created == 0, (log2.state, log2.count_created)
assert log2.count_untouched == len(rows100) - log2.count_invalid
assert Emp.search_count([('legacy_agent_code', '!=', False)]) == before_total + len(expected_new)
ok('second run: 0 created, %d left untouched — no duplicates' % log2.count_untouched)

# ══════ 4. A2Z-side failures never create, never raise, always log ══════
def conn_error():
    raise real_requests.exceptions.ConnectionError('Name or service not known')
def timeout():
    raise real_requests.exceptions.ReadTimeout('read timed out')
failures = [
    ('HTTP 500', lambda: FakeResponse(status=500)),
    ('non-JSON body', lambda: FakeResponse(not_json=True)),
    ('success=false', lambda: FakeResponse(payload={'success': False, 'message': 'DB down'})),
    ('empty data', lambda: FakeResponse(payload={'success': True, 'data': []})),
    ('missing columns', lambda: FakeResponse(payload={'success': True, 'data': [{'foo': 1}]})),
    ('connection error', conn_error),
    ('timeout', timeout),
]
total = Emp.search_count([])
for label, fn in failures:
    serve(fn)
    Log._cron_sync_agents()
    fl = Log.search([], limit=1)
    assert fl.state == 'failed' and fl.message and fl.count_created == 0, (label, fl.state, fl.message)
    assert Emp.search_count([]) == total, label
    print('      %-16s → failed: %s' % (label, fl.message.splitlines()[0][:90]))
ok('all %d failure modes (HTTP error, bad JSON, error flag, EMPTY list, bad shape, '
   'network, timeout) log a failure, create nothing and do not raise' % len(failures))
serve(lambda: FakeResponse(payload=PAYLOAD))

# ══════ 5. concurrency ══════
# pg_try_advisory_xact_lock is held until the TRANSACTION ends. Every sync above
# ran inside this test's single transaction, so this session is holding the
# lock right now — exactly the situation of a cron run still in progress. A
# sync started from a separate session (a second worker, a salesperson's click)
# must come back "skipped" at once, not block and not import in parallel.
# (A blocking pg_advisory_lock from another session would wait for this
# transaction forever; the server's 10-minute idle-in-transaction timeout then
# kills this session — which is what an earlier version of this test did.)
env.cr.execute('SELECT pg_try_advisory_xact_lock(%s)', (sync_mod.SYNC_LOCK_KEY,))
assert env.cr.fetchone()[0], 'this session should already hold the sync lock'
cr2 = env.registry.cursor()
try:
    env2 = api.Environment(cr2, _admin.id, {})
    sk = env2['a2z.agent.sync.log']._run_sync('cron')
    sk_state, sk_msg, sk_created = sk.state, sk.message, sk.count_created
finally:
    cr2.rollback()
    cr2.close()
assert sk_state == 'skipped' and sk_created == 0, (sk_state, sk_created)
ok('a second sync from another session while one is running is SKIPPED at once '
   '("%s"), never run in parallel' % sk_msg.split('.')[0])

# ══════ 6. who may press the form button ══════
Users = env['res.users'].with_context(no_reset_password=True)
base_user = env.ref('base.group_user')
nobody = Users.create({'name': 'A2Z no rights', 'login': 'a2z_nobody_test',
                       'group_ids': [(6, 0, [base_user.id])]})
seller = Users.create({'name': 'A2Z seller', 'login': 'a2z_seller_test',
                       'group_ids': [(6, 0, [base_user.id, env.ref(
                           'installment_management.group_feature_investment_create').id])]})
assert not seller.has_group('hr.group_hr_user')
try:
    Log.with_user(nobody).action_sync_from_form('investment.record')
    raise AssertionError('user without rights could sync')
except AccessError:
    pass
res = Log.with_user(seller).action_sync_from_form('investment.record')
assert res['type'] == 'info' and 'up to date' in res['title'].lower(), res
assert Log.search([], limit=1).trigger == 'investment'
res_i = Log.with_user(seller).action_sync_from_form('installment.plan')
assert Log.search([], limit=1).trigger == 'installment'
ok('no-rights user is refused; an investment creator WITHOUT any HR group can fetch '
   '("%s") — the sync runs with elevated rights behind the check' % res['title'])

# ══════ 7. the widget is on both forms, for the right people ══════
def form_arch(model, user):
    return env[model].with_user(user).get_views([(False, 'form')])['views']['form']['arch']
def mk_user(login, *xmlids):
    return Users.create({'name': login, 'login': login, 'group_ids': [(6, 0,
        [base_user.id] + [env.ref(x).id for x in xmlids])]})

# who can SET the employee on a draft gets the control ...
inv_editor = mk_user('a2z_inv_editor_test', 'installment_management.group_feature_investment_edit')
ins_editor = mk_user('a2z_ins_editor_test', 'installment_management.group_feature_installment_edit')
# ... someone who can only OPEN the form does not
inv_viewer = mk_user('a2z_inv_viewer_test', 'installment_management.group_investment_user')
ins_viewer = mk_user('a2z_ins_viewer_test', 'installment_management.group_installment_user')
for u in (inv_editor, ins_editor, inv_viewer, ins_viewer):
    assert not u.has_group('hr.group_hr_user')

assert 'a2z_fetch_agents' in form_arch('investment.record', _admin)
assert 'a2z_fetch_agents' in form_arch('installment.plan', _admin)
assert 'a2z_fetch_agents' in form_arch('investment.record', seller)
assert 'a2z_fetch_agents' in form_arch('investment.record', inv_editor)
assert 'a2z_fetch_agents' in form_arch('installment.plan', ins_editor)
assert 'a2z_fetch_agents' not in form_arch('investment.record', inv_viewer)
assert 'a2z_fetch_agents' not in form_arch('installment.plan', ins_viewer)
ok('the control is shown to users who can set the employee (creator, editor — no HR '
   'group needed) and hidden from users who can only view the form')

assert Log.with_user(ins_editor).action_sync_from_form('installment.plan')['type'] in ('info', 'success')
for viewer in (inv_viewer, ins_viewer):
    try:
        Log.with_user(viewer).action_sync_from_form('investment.record')
        raise AssertionError('view-only user could sync: %s' % viewer.login)
    except AccessError:
        pass
ok('the server check matches the view: an installment editor may sync, a view-only '
   'user is refused even when calling the method directly')

inv_arch = form_arch('investment.record', _admin)
i = inv_arch.index('name="referrer_employee_id"'); j = inv_arch.index('a2z_fetch_agents')
ins_arch = form_arch('installment.plan', _admin)
k = ins_arch.index('name="employee_id"'); m = ins_arch.index('a2z_fetch_agents')
assert 0 < j - i < 400 and 0 < m - k < 400, (i, j, k, m)
ok('it sits directly after Referred By (investment) and Sales Representative (installment)')

# ══════ 8. the Employees-app wizard (preview, then import) ══════
added = dict(rows100[-1]); added.update(xagsl='999999', xagent='AG-999999',
                                        xshort='Registered After Preview', xrefid=rows100[-1]['xagsl'])
Wiz = env['a2z.agent.import.wizard']
w = Wiz.with_context(default_source='api').create({})
assert w.source == 'api'
Emp.search([('legacy_agent_code', 'in', expected_new[-2:])]).with_context(active_test=False).unlink()
w.action_preview()
assert w.count_new == 2, w.count_new
assert 'zpassword' not in (w.api_payload or '') and 'zemail' not in (w.api_payload or '')
serve(lambda: FakeResponse(payload=dict(PAYLOAD, data=PAYLOAD['data'] + [added])))
w.action_import()
assert w.count_created == 2, w.count_created
assert not Emp.search_count([('legacy_agent_code', '=', 'AG-999999')])
wl = Log.search([], limit=1)
assert wl.trigger == 'wizard' and wl.count_created == 2
ok('wizard imports exactly what it PREVIEWED (an agent registered in between is not '
   'slipped in), strips password hashes, and logs the run as "wizard"')

serve(lambda: FakeResponse(payload=PAYLOAD))
print()
print('=== A2Z AGENT API SYNC: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
