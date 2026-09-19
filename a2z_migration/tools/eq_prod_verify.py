#!/usr/bin/env python3
"""Read-only production checks for employee_information_a2z (maryland_live).

    tools/eq_prod_verify.py

Nothing is created or changed: no users, no withdrawals, no commits.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conn as C  # noqa: E402

CHECKS = r'''
import time
from lxml import etree
admin = env['res.users'].search([('login', '=', 'rafiurrahmanrafit@gmail.com')], limit=1)
Q = env['a2z.employee.query'].with_user(admin)
print('module:', env['ir.module.module'].search([('name', '=', 'employee_information_a2z')]).latest_version)
print('can_query:', Q.can_query(), '| search "198" first ->', Q.search_employees('198')[0]['agent_code'])

for code in ('AG-000198', 'AG-000037'):
    emp = env['hr.employee'].search([('legacy_agent_code', '=', code)], limit=1)
    t = time.time(); s = Q.get_employee_summary(emp.id); dt = time.time() - t
    b, w = s['balance'], s['withdraw']
    print('%s %.2fs | balance %s (form %s) | unwithdrawn %s + credits %s - loans %s (diff %s) | drafts %s | '
          'under reference: inv %s (direct %s) plans %s cust %s'
          % (code, dt, b['available'], emp.commission_balance, b['approved_unwithdrawn'], b['credit_open'],
             b['loan_open'], b['reconcile_difference'], b['draft_count'], s['sales']['investment_count'],
             s['sales']['investment_direct_count'], s['sales']['plan_count'], s['sales']['customer_count']))
    print('   withdraw panel: can_create %s can_confirm %s can_discard %s | %d journals, default %s'
          % (w['can_create'], w['can_confirm'], w['can_discard'], len(w['journals']),
             next((j['name'] for j in w['journals'] if j['id'] == w['default_journal_id']), None)))
    st = Q.get_statement(emp.id, limit=3)
    print('   statement: %d entries, running %s, difference %s' % (st['total'], st['final_balance'], st['difference']))

W = env['commission.withdrawal'].with_user(admin)
print('state label paid ->', dict(W._fields['state']._description_selection(env))['paid'])
hdr = etree.fromstring(W.get_views([(False, 'form')])['views']['form']['arch']).find('.//header')
print('visible header buttons:', [b.get('string') or b.get('name') for b in hdr.findall('.//button')
                                  if b.get('invisible') not in ('1', 'True', 'true')],
      '| statusbar:', hdr.find(".//field[@name='state']").get('statusbar_visible'))
print('withdrawal list context:', env.ref('installment_management.action_commission_withdrawal').context)
for login in ('rafiurrahmanrafit@gmail.com', 'sajidhossain952@gmail.com', 'bhuiyanashim354@gmail.com', 'ashimkumardas358@gmail.com'):
    u = env['res.users'].search([('login', '=', login)], limit=1)
    print('  %-30s can_query=%-5s can_confirm=%s' % (login, env['a2z.employee.query'].with_user(u).can_query(),
                                                     env['a2z.employee.query'].with_user(u)._can_confirm_withdrawals()))
for bundle in ('web.assets_web', 'web.assets_web_dark'):
    t = time.time(); b = env['ir.qweb']._get_asset_bundle(bundle); css, js = b.css(), b.js()
    print('bundle %-20s %.1fs css %s js %s' % (bundle, time.time() - t, bool(css), bool(js)))
env.cr.rollback()
'''


def main():
    client = C.connect()
    C.put_text(client, CHECKS, '/tmp/eq_prod_verify.py')
    rc, out, err = C.run(client,
        "sudo -u odoo19 /opt/odoo19/venv/bin/python3 /opt/odoo-src/odoo-bin shell -c /etc/odoo19.conf -d maryland_live "
        "--no-http --log-level=warn < /tmp/eq_prod_verify.py 2>&1 | grep -vE 'custom_home_menu|_sql_constraints|overrides existing selection|same label|translation language' | tail -30",
        use_sudo=True, timeout=1200)
    print(out or err)
    C.run(client, 'rm -f /tmp/eq_prod_verify.py', use_sudo=True)
    print('service errors (10 min):', C.run(client, 'journalctl -u odoo19 --since "10 min ago" | grep -icE "traceback" || true', use_sudo=True)[1].strip())
    print('public http:', C.run(client, 'curl -s -o /dev/null -w "%{http_code}" -m 30 https://admin.a2zbusinesssolution.org/web/login', use_sudo=True)[1].strip())


if __name__ == '__main__':
    main()
