# -*- coding: utf-8 -*-
"""
Step 105 — delete the chatter belonging to the invoice layer we invented

Step 18 built 51,748 invoices and payments out of the schedule. No source
table ever held them — there is no invoice, receipt or bill table anywhere in
the 280 MB dump — and step 103 cancelled every one of them.

Each of those documents still carries its full chatter: a message for the
create, one for the post, one for the cancel, plus a tracking value for every
field that changed on the way. On `account.move` that is 90,632 messages and
111,400 tracking values, of which 70,748 messages belong to documents that are
BOTH cancelled AND outside every A2Z journal.

That chatter records nothing about A2Z's business. It records what this
migration did to records that A2Z never had. It is loaded every time one of
those forms is opened.

DELETION IS PERMANENT. It is scoped as narrowly as it can be:

  * `model = 'account.move'` only,
  * the move must be `state = 'cancel'`,
  * the move's journal must NOT be one of the A2Z journals.

The last condition is the real guard: even if the first two were wrong, no
message attached to a legacy A2Z entry can be reached. Every FK into
`mail_message` is ON DELETE CASCADE (checked), so notifications, tracking
values, reactions and attachment links go with their message and leave no
orphans.

Take a pg_dump first. `A2Z_COMMIT=YES` to keep the work.
"""
import os

DRY = os.environ.get('A2Z_COMMIT') != 'YES'
print('MODE: %s' % ('DRY RUN (rollback)' if DRY else '*** COMMITTING ***'))

env.cr.execute("""
    CREATE TEMP TABLE a2z_doomed_messages AS
    SELECT ms.id
      FROM mail_message ms
      JOIN account_move m ON m.id = ms.res_id
      JOIN account_journal j ON j.id = m.journal_id
     WHERE ms.model = 'account.move'
       AND m.state = 'cancel'
       AND j.code NOT LIKE 'A2Z%'
""")
env.cr.execute("SELECT count(*) FROM a2z_doomed_messages")
doomed = env.cr.fetchone()[0]

env.cr.execute("SELECT count(*) FROM mail_message")
msg_before = env.cr.fetchone()[0]
env.cr.execute("SELECT count(*) FROM mail_tracking_value")
trk_before = env.cr.fetchone()[0]

# Prove the guard: nothing selected may belong to an A2Z entry.
env.cr.execute("""
    SELECT count(*)
      FROM a2z_doomed_messages d
      JOIN mail_message ms ON ms.id = d.id
      JOIN account_move m ON m.id = ms.res_id
      JOIN account_journal j ON j.id = m.journal_id
     WHERE j.code LIKE 'A2Z%' OR m.state <> 'cancel'
""")
leak = env.cr.fetchone()[0]
print('messages selected for deletion : %s' % '{:,}'.format(doomed))
print('of those on an A2Z entry       : %s   (must be 0)' % '{:,}'.format(leak))
if leak:
    raise SystemExit('GUARD FAILED — refusing to delete anything')

env.cr.execute("""
    SELECT count(*) FROM mail_tracking_value t
     WHERE t.mail_message_id IN (SELECT id FROM a2z_doomed_messages)""")
print('tracking values that cascade   : %s' % '{:,}'.format(env.cr.fetchone()[0]))

env.cr.execute("DELETE FROM mail_message WHERE id IN (SELECT id FROM a2z_doomed_messages)")
print('deleted                        : %s rows' % '{:,}'.format(env.cr.rowcount))

env.cr.execute("SELECT count(*) FROM mail_message")
msg_after = env.cr.fetchone()[0]
env.cr.execute("SELECT count(*) FROM mail_tracking_value")
trk_after = env.cr.fetchone()[0]
print('')
print('mail_message        %s -> %s' % ('{:,}'.format(msg_before), '{:,}'.format(msg_after)))
print('mail_tracking_value %s -> %s' % ('{:,}'.format(trk_before), '{:,}'.format(trk_after)))

# Nothing that matters may have moved.
env.cr.execute("""
    SELECT count(*) FROM mail_message ms
      JOIN account_move m ON m.id = ms.res_id
      JOIN account_journal j ON j.id = m.journal_id
     WHERE ms.model = 'account.move' AND j.code LIKE 'A2Z%'""")
print('chatter still on A2Z entries: %s' % '{:,}'.format(env.cr.fetchone()[0]))
env.cr.execute("""
    SELECT count(*) FROM account_move m
      JOIN account_journal j ON j.id = m.journal_id
     WHERE m.state = 'posted' AND j.code LIKE 'A2Z%'""")
print('A2Z entries still posted    : %s' % '{:,}'.format(env.cr.fetchone()[0]))
env.cr.execute("""
    SELECT round((sum(l.debit) - sum(l.credit))::numeric, 2)
      FROM account_move_line l JOIN account_move m ON m.id = l.move_id
     WHERE m.state = 'posted'""")
print('trial balance debit - credit: %s' % (env.cr.fetchone()[0] or 0))

if DRY:
    env.cr.rollback()
    print('DRY RUN — rolled back')
else:
    env.cr.commit()
    print('committed')
