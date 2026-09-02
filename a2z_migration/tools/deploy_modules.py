#!/usr/bin/env python3
"""Upload local custom addons to the target and install them.

    tools/deploy_modules.py employee_information_a2z dotbd_org_chart_pdf
    tools/deploy_modules.py --update installment_management   upgrade one already installed
    tools/deploy_modules.py --list           what is on the server, and its state

`-i` is a no-op on a module Odoo already has installed, so an already-installed
module needs `--update` (`-u`) or the new code ships but the schema, views and
data never move.

Odoo is stopped for the install and started again: a one-off `odoo-bin -i`
alongside the running service fights it for the registry and the module lock.
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conn as C

LOCAL_ADDONS = '/home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626/custom_addons'
REMOTE_ADDONS = '/opt/odoo192/custom_addons'

args = [a for a in sys.argv[1:] if not a.startswith('-')]
list_only = '--list' in sys.argv
update = '--update' in sys.argv or '-u' in sys.argv

client = C.connect()
cfg = client.a2z_cfg
try:
    if list_only or not args:
        rc, out, err = C.run(client, 'ls %s' % REMOTE_ADDONS, use_sudo=True)
        print('on the server:\n' + (out or err))
        rc, out, err = C.run_sql(
            client, "SELECT name, state FROM ir_module_module "
                    "WHERE name NOT LIKE 'l10n%' AND state != 'uninstallable' "
                    "AND name IN (SELECT name FROM ir_module_module) "
                    "AND state = 'uninstalled' ORDER BY name LIMIT 40")
        print(out or err)
        sys.exit(0)

    for name in args:
        local = os.path.join(LOCAL_ADDONS, name)
        if not os.path.isdir(local):
            print('!! %s not found locally, skipping' % name)
            continue
        tar = '/tmp/%s.tgz' % name
        subprocess.run(['tar', 'czf', tar,
                        '--exclude=__pycache__', '--exclude=.git',
                        '-C', LOCAL_ADDONS, name], check=True)
        C.put(client, tar, tar)
        rc, out, err = C.run(
            client, 'tar xzf %s -C %s && chown -R %s:%s %s/%s'
            % (tar, REMOTE_ADDONS, cfg['ODOO_SERVICE'], cfg['ODOO_SERVICE'],
               REMOTE_ADDONS, name), use_sudo=True)
        print('uploaded %-40s rc=%s %s' % (name, rc, (out or err)[:80]))
        os.remove(tar)

    print('%s: %s' % ('upgrading' if update else 'installing', ', '.join(args)))
    print('stopping %s ...' % cfg['ODOO_SERVICE'])
    C.run(client, 'systemctl stop %s' % cfg['ODOO_SERVICE'], use_sudo=True, timeout=300)

    started = time.time()
    cmd = ("sudo -u %s %s /opt/odoo-src/odoo-bin -c %s -d %s -%s %s "
           "--stop-after-init --no-http --log-level=warn 2>&1 | tail -40"
           % (cfg['ODOO_SERVICE'], cfg['ODOO_VENV'], cfg['ODOO_CONF'],
              cfg['ODOO_DB'], 'u' if update else 'i', ','.join(args)))
    rc, out, err = C.run(client, cmd, use_sudo=True, timeout=3600)
    print('--- install output (%.0fs) ---' % (time.time() - started))
    print(((out or err).strip() or '(no warnings)')[-2500:])

    C.run(client, 'systemctl start %s' % cfg['ODOO_SERVICE'], use_sudo=True, timeout=300)
    print('started')

    rc, out, err = C.run_sql(
        client, "SELECT name, latest_version, state FROM ir_module_module WHERE name IN (%s)"
        % ', '.join("'%s'" % a for a in args))
    print(out or err)
    for label, cmd in [('service', 'systemctl is-active %s' % cfg['ODOO_SERVICE']),
                       ('http', 'curl -s -o /dev/null -w "%%{http_code}" --max-time 90 '
                                'http://127.0.0.1:8071/web/login')]:
        rc, out, err = C.run(client, cmd, use_sudo=True, timeout=150)
        print('%-8s %s' % (label, (out or err).strip()))
finally:
    client.close()
