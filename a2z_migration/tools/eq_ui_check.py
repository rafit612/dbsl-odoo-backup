#!/usr/bin/env python3
"""Real-browser walkthrough of Employee Query on the TEST server.

    tools/eq_ui_check.py AG-000233 [--script eq_ui_walk.cjs] [--out DIR]

Creates a throwaway internal user with a random password, runs the Playwright
script as that user, and always deletes the user afterwards. Test server only.
"""
import argparse
import glob
import os
import secrets
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import conn as C  # noqa: E402

SHELL = ("sudo -u odoo192 /opt/odoo192/venv/bin/python3 /opt/odoo-src/odoo-bin shell -c /etc/odoo192.conf "
         "-d odoo192_db --no-http --log-level=error < %s 2>&1 | tail -4")
LOGIN = 'eq_ui_check'


def playwright_node_path():
    hits = sorted(glob.glob(os.path.expanduser('~/.npm/_npx/*/node_modules/playwright')), key=os.path.getmtime)
    if not hits:
        sys.exit('Playwright not found under ~/.npm/_npx — run `npx playwright --version` once.')
    return os.path.dirname(hits[-1])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('agent')
    ap.add_argument('--script', default=os.path.join(HERE, 'eq_ui_walk.cjs'))
    ap.add_argument('--out', default=os.environ.get('EQ_UI_OUT', '/tmp/eq_ui_out'))
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    client = C.connect()
    password = secrets.token_urlsafe(18)
    C.put_text(client, r'''
U = env['res.users'].with_context(no_reset_password=True, active_test=False)
U.search([('login', '=', '%s')]).unlink()
groups = [env.ref(x).id for x in ('base.group_user', 'hr.group_hr_user', 'account.group_account_invoice',
          'installment_management.group_investment_admin', 'installment_management.group_installment_admin')]
u = U.create({'name': 'EQ UI Check', 'login': '%s', 'password': '%s', 'group_ids': [(6, 0, groups)]})
env.cr.commit(); print('ui user', u.id)
''' % (LOGIN, LOGIN, password), '/tmp/eq_ui_user.py')
    print(C.run(client, SHELL % '/tmp/eq_ui_user.py', use_sudo=True, timeout=900)[1].strip())
    C.run(client, 'rm -f /tmp/eq_ui_user.py', use_sudo=True)
    rc = 1
    try:
        env = dict(os.environ, BASE='http://161.248.189.66:8071', UI_LOGIN=LOGIN, UI_PASS=password,
                   OUT=args.out, AGENT=args.agent, NODE_PATH=playwright_node_path())
        r = subprocess.run(['node', args.script], env=env, capture_output=True, text=True, timeout=1500)
        rc = r.returncode
        print('--- browser (rc=%s) ---\n%s\n%s' % (r.returncode, r.stdout[-9000:], r.stderr[-2500:]))
    finally:
        C.put_text(client, "env['res.users'].with_context(active_test=False).search([('login','=','%s')]).unlink(); "
                           "env.cr.commit(); print('ui user removed')" % LOGIN, '/tmp/eq_ui_user_rm.py')
        print(C.run(client, SHELL % '/tmp/eq_ui_user_rm.py', use_sudo=True, timeout=900)[1].strip())
        C.run(client, 'rm -f /tmp/eq_ui_user_rm.py', use_sudo=True)
    sys.exit(rc)


if __name__ == '__main__':
    main()
