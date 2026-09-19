#!/usr/bin/env python3
"""Deploy employee_information_a2z to the test or production Odoo.

    tools/deploy_eia2z.py --target test
    tools/deploy_eia2z.py --target prod

Builds the package from the local module (no scratch files), then, in the
standing order for these servers: back up (module directory always, database
too on production), stop the service, upload, one-off `-u`, check the version
Odoo reports, restore the previous code if the upgrade did not take, start,
and confirm the login page answers. Credentials come from conn.py's target
file, never from here.
"""
import argparse
import ast
import os
import sys
import tarfile
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conn as C  # noqa: E402

LOCAL_ADDONS = '/home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626/custom_addons'
MODULE = 'employee_information_a2z'
TARGETS = {
    'test': dict(service='odoo192', user='odoo192', db='odoo192_db', conf='/etc/odoo192.conf',
                 py='/opt/odoo192/venv/bin/python3', addons='/opt/odoo192/custom_addons',
                 root='/opt/odoo192', port=8071, backup_db=False),
    'prod': dict(service='odoo19', user='odoo19', db='maryland_live', conf='/etc/odoo19.conf',
                 py='/opt/odoo19/venv/bin/python3', addons='/opt/odoo19/custom_addons',
                 root='/opt/odoo19', port=8069, backup_db=True),
}


def local_version():
    manifest = ast.literal_eval(open(os.path.join(LOCAL_ADDONS, MODULE, '__manifest__.py')).read())
    return manifest['version']


def build_tarball():
    fd, path = tempfile.mkstemp(suffix='.tgz', prefix='eia2z-')
    os.close(fd)
    with tarfile.open(path, 'w:gz') as tar:
        tar.add(os.path.join(LOCAL_ADDONS, MODULE), arcname=MODULE,
                filter=lambda ti: None if '__pycache__' in ti.name else ti)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--target', choices=sorted(TARGETS), required=True)
    args = ap.parse_args()
    t = TARGETS[args.target]
    version = local_version()
    stamp = time.strftime('%Y%m%d-%H%M')
    client = C.connect()

    def sh(cmd, timeout=3000):
        rc, out, err = C.run(client, cmd, use_sudo=True, timeout=timeout)
        return rc, (out or '') + (err or '')

    def must(label, res, ok=lambda rc, o: rc == 0):
        rc, out = res
        print('%-16s rc=%s %s' % (label, rc, out.strip()[-400:]))
        if not ok(rc, out):
            sys.exit('ABORT at %s' % label)

    def db_version():
        return sh("""sudo -u postgres psql -d %s -tAc "SELECT state||' '||latest_version FROM ir_module_module WHERE name='%s'" """
                  % (t['db'], MODULE))[1].strip()

    before = db_version()
    print('target %s (%s) | installed: %s | deploying %s' % (args.target, t['db'], before, version))
    backup_dir = '%s/eia2z.bak-%s-%s' % (t['root'], (before.split() or ['unknown'])[-1], stamp)
    if t['backup_db']:
        must('db backup', sh('mkdir -p /var/backups/pre-eia2z && chown postgres /var/backups/pre-eia2z && '
                             'sudo -u postgres pg_dump -Fc -f /var/backups/pre-eia2z/%s-%s.dump %s && '
                             'ls -lh /var/backups/pre-eia2z/%s-%s.dump' % (t['db'], stamp, t['db'], t['db'], stamp)))
    must('module backup', sh('cp -a %s/%s %s && echo %s' % (t['addons'], MODULE, backup_dir, backup_dir)))

    tgz = build_tarball()
    try:
        C.put(client, tgz, '/tmp/eia2z-deploy.tgz')
    finally:
        os.remove(tgz)
    must('stop', sh('systemctl stop %s && sleep 3; systemctl is-active %s || true' % (t['service'], t['service'])),
         ok=lambda rc, o: 'inactive' in o)
    must('upload', sh('rm -rf %s/%s && tar xzf /tmp/eia2z-deploy.tgz -C %s && chown -R %s:%s %s/%s && '
                      'rm -f /tmp/eia2z-deploy.tgz && grep "\'version\'" %s/%s/__manifest__.py'
                      % (t['addons'], MODULE, t['addons'], t['user'], t['user'], t['addons'], MODULE, t['addons'], MODULE)),
         ok=lambda rc, o: version in o)
    log = '/tmp/eia2z_%s_upgrade.log' % args.target
    rc, out = sh('sudo -u %s %s /opt/odoo-src/odoo-bin -c %s -d %s -u %s --stop-after-init --logfile=%s '
                 '--log-level=info; echo EXIT=$?' % (t['user'], t['py'], t['conf'], t['db'], MODULE, log))
    print('upgrade          %s' % out.strip())
    errors = sh("grep -nE 'ERROR|CRITICAL|Traceback|ParseError' %s | grep -v custom_home_menu | head -20 || true" % log)[1].strip()
    after = db_version()
    print('installed now    %s | upgrade errors: %s' % (after, errors or 'none'))
    failed = version not in after
    if failed:
        print('UPGRADE DID NOT TAKE -> restoring the previous module code before restart')
        sh('rm -rf %s/%s && cp -a %s %s/%s' % (t['addons'], MODULE, backup_dir, t['addons'], MODULE))
    must('start', sh('systemctl start %s && sleep 15; systemctl is-active %s' % (t['service'], t['service'])),
         ok=lambda rc, o: 'active' in o)
    must('http', sh('curl -s -o /dev/null -w "%%{http_code}" -m 30 http://127.0.0.1:%s/web/login' % t['port']),
         ok=lambda rc, o: '200' in o)
    if failed:
        sys.exit('Upgrade failed; %s restored to %s and running.' % (args.target, before))
    print('DEPLOY OK (%s -> %s)' % (before, after))


if __name__ == '__main__':
    main()
