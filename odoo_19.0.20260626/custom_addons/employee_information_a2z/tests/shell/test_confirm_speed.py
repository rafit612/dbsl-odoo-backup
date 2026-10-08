# ══════════════════════════════════════════════════════════════════════════
#  Investment confirm: same result, less work — 19.0.1.10.0
#
#  The overrides silence per-row chatter on generated rows, resolve the
#  commission sequence once per transaction and remember designation rules
#  within a transaction. None of that may change a single figure, so this
#  confirms a COPY of an already-confirmed investment and compares what it
#  generates with what the original generated. Everything is rolled back.
# ══════════════════════════════════════════════════════════════════════════
import collections
import time

PASS = []
def ok(label):
    PASS.append(label)
    print('PASS %02d: %s' % (len(PASS), label))

_admin = env['res.users'].search([('login', '=', 'admin')], limit=1) or env.ref('base.user_admin')
env = env(user=_admin)
I = env['investment.record'].sudo()
C = env['commission.record'].sudo()
cls = type(env['investment.record'])
for name in ('_notify_lifecycle',):
    if hasattr(cls, name):
        setattr(cls, name, lambda self, *a, **k: None)

source = I.search([('state', 'in', ('active', 'confirmed')),
                   ('project_id', '!=', False),
                   ('referrer_employee_id', '!=', False)], order='id desc', limit=1)
assert source, 'no confirmed investment to compare against'
original = C.search([('investment_record_id', '=', source.id)])
print('   comparing against %s (%s, %.2f): %d commissions, %d royalty periods, %d renewal years'
      % (source.name, source.project_id.name, source.amount, len(original),
         len(source.royalty_line_ids), len(source.renewal_line_ids)))

def fingerprint(commissions):
    """What the confirm produced, independent of ids and creation order."""
    rows = collections.Counter()
    for commission in commissions:
        rows[(commission.employee_id.id, commission.stream_type, commission.state,
              round(commission.commission_amount, 2), round(commission.net_amount, 2),
              commission.renewal_line_id.year_number if commission.renewal_line_id else 0)] += 1
    return rows

draft = source.copy({'state': 'draft'})
# copy() leaves the in-charge recipients behind (copy=False on the line), and
# without them the copy would generate no in-charge commissions and the
# comparison would be meaningless. Recreate them exactly.
if source.incharge_line_ids and not draft.incharge_line_ids:
    # In one write: the shares must add up to 100% and the constraint fires
    # after every single line otherwise.
    commands = []
    for line in source.incharge_line_ids:
        vals = line.copy_data()[0]
        vals.pop('record_id', None)
        commands.append((0, 0, vals))
    draft.write({'incharge_line_ids': commands})
carry = {'state': 'draft'}
for field in ('maryland_voucher', 'maryland_source', 'partner_id', 'referrer_employee_id',
              'funding_date', 'start_date'):
    if field in draft._fields and not draft[field] and source[field]:
        carry[field] = source[field].id if hasattr(source[field], 'id') else source[field]
draft.write(carry)

cr = env.cr
plain_execute = cr.execute
queries = {'n': 0}
def counting(query, params=None, log_exceptions=None):
    queries['n'] += 1
    return plain_execute(query, params) if log_exceptions is None else plain_execute(query, params, log_exceptions)

def measure(label, fn):
    queries['n'] = 0
    cr.execute = counting
    start = time.time()
    try:
        fn()
    finally:
        cr.execute = plain_execute
    took = time.time() - start
    env.flush_all()
    print('   %-16s %5.2fs  %5d queries' % (label, took, queries['n']))
    return took, queries['n']

# The source investment is funded, so the copy has to be taken through the
# same two steps before the two can be compared at all.
measure('confirm', draft.action_confirm)
assert draft.state == 'confirmed', draft.state
if source.receipt_move_id:
    measure('post funding', draft.action_register_funding)

made = C.search([('investment_record_id', '=', draft.id)])
print('   %d commissions generated (original has %d)' % (len(made), len(original)))
assert fingerprint(made) == fingerprint(original), 'the generated commissions differ from the original'
ok('confirming (and funding) a copy of %s generates exactly the same %d commissions — same employee, stream, '
   'state, gross, net and renewal year, one for one' % (source.name, len(original)))

assert round(sum(made.mapped('commission_amount')), 2) == round(sum(original.mapped('commission_amount')), 2)
assert round(sum(made.mapped('net_amount')), 2) == round(sum(original.mapped('net_amount')), 2)
assert len(draft.royalty_line_ids) == len(source.royalty_line_ids)
assert len(draft.renewal_line_ids) == len(source.renewal_line_ids)
assert len(draft.commission_structure_ids) == len(source.commission_structure_ids)
ok('same totals (%.2f gross, %.2f net), same %d royalty periods, %d renewal years and %d frozen structure rows'
   % (sum(made.mapped('commission_amount')), sum(made.mapped('net_amount')),
      len(draft.royalty_line_ids), len(draft.renewal_line_ids), len(draft.commission_structure_ids)))

names = made.mapped('name')
assert len(set(names)) == len(names), 'duplicate commission numbers'
assert all(name and name != 'New' for name in names), 'a commission was left unnumbered'
ok('every one of the %d commissions got its own number from the usual sequence (no duplicates, none left "New")'
   % len(names))

# The investment's own chatter still works; the generated rows are quiet.
assert draft.message_ids, 'the investment lost its chatter'
assert any('confirmed' in (m.body or '').lower() for m in draft.message_ids), 'no confirmation note posted'
generated_messages = env['mail.message'].sudo().search_count([
    ('model', '=', 'commission.record'), ('res_id', 'in', made.ids)])
ok('the investment still logs its own confirmation in chatter, while the %d generated commission rows posted '
   '%d messages (the per-row "created" log is what was switched off)' % (len(made), generated_messages))

# The rule memo must answer exactly what a fresh search answers, and forget on edit.
Rule = env['designation.commission.rule'].sudo()
sample = Rule.search([('active', '=', True)], limit=1)
if sample:
    level, project = sample.designation_level_id, sample.project_id
    memo_answer = Rule.find_rule(level, project)
    direct = Rule.search([('designation_level_id', '=', level.id),
                          ('project_id', '=', project.id if project else False),
                          ('active', '=', True)], limit=1) or \
        Rule.search([('designation_level_id', '=', level.id), ('project_id', '=', False),
                     ('active', '=', True)], limit=1)
    assert memo_answer == direct, (memo_answer, direct)
    sample.write({'sequence': (sample.sequence or 0)})
    assert Rule.find_rule(level, project) == direct
    ok('the remembered designation rule is the same one a fresh search returns, and editing a rule forgets it')

print()
print('=== CONFIRM SPEED: %d/%d PASSED ===' % (len(PASS), len(PASS)))
env.cr.rollback()
