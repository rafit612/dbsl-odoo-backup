#!/usr/bin/env python3
"""Put the migration kit on the target: the steps, the runner, the docs.

    python3 tools/deploy_migration.py            upload everything that differs
    python3 tools/deploy_migration.py --check    say what differs, change nothing
    python3 tools/deploy_migration.py --clean    also delete strays the kit did not put there

`run_step.sh` in this repo is a TEMPLATE: it carries `__REMOTE_HOME__`,
`__ODOO_USER__`, `__ODOO_VENV__`, `__ODOO_CONF__` and `__ODOO_DB__` rather than
one instance's paths, so the same file can drive a test box and a production
box. Nothing substituted them — the server's copy had been edited by hand once
and there was no way to reproduce it, so re-uploading the repo copy would have
shipped a runner that fails on every placeholder. This renders it from
`~/.config/a2z-migration/target.env` on the way up.

Everything is compared by MD5 first, so a run that changes nothing says so.
"""
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conn as C

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CHECK = '--check' in sys.argv
CLEAN = '--clean' in sys.argv


def md5_bytes(b):
    return hashlib.md5(b).hexdigest()


def render_runner(cfg):
    """The template, with this target's real paths in it."""
    with open(os.path.join(HERE, 'run_step.sh'), 'rb') as fh:
        text = fh.read().decode('utf-8')
    for token, key, default in (
            ('__REMOTE_HOME__', 'REMOTE_HOME', '/home/adminuser/a2z'),
            ('__ODOO_USER__', 'ODOO_SERVICE', 'odoo192'),
            ('__ODOO_VENV__', 'ODOO_VENV', '/opt/odoo192/venv/bin/python'),
            ('__ODOO_CONF__', 'ODOO_CONF', '/etc/odoo192.conf'),
            ('__ODOO_DB__', 'ODOO_DB', 'odoo192_db')):
        text = text.replace(token, cfg.get(key) or default)
    left = [t for t in ('__REMOTE_HOME__', '__ODOO_USER__', '__ODOO_VENV__',
                        '__ODOO_CONF__', '__ODOO_DB__') if t in text]
    if left:
        raise SystemExit('run_step.sh still has %s after rendering' % ', '.join(left))
    return text.encode('utf-8')


def main():
    client = C.connect()
    cfg = client.a2z_cfg
    home = cfg['REMOTE_HOME']

    # what we intend the server to hold: remote path -> bytes
    payload = {}
    for name in sorted(os.listdir(os.path.join(ROOT, 'import'))):
        if name.endswith('.py'):
            with open(os.path.join(ROOT, 'import', name), 'rb') as fh:
                payload['import/' + name] = fh.read()
    for name in ('MAPPING.md', 'README.md', 'PLAN.md', 'TODO.md'):
        path = os.path.join(ROOT, name)
        if os.path.exists(path):
            with open(path, 'rb') as fh:
                payload[name] = fh.read()
    payload['run_step.sh'] = render_runner(cfg)

    rc, out, _err = C.run(
        client, 'cd %s && md5sum import/*.py *.md run_step.sh 2>/dev/null' % home,
        use_sudo=True)
    remote = {}
    for line in (out or '').splitlines():
        digest, _, name = line.partition('  ')
        if len(digest) == 32:
            remote[name.strip()] = digest

    new = [p for p in payload if p not in remote]
    changed = [p for p in payload if p in remote and remote[p] != md5_bytes(payload[p])]
    stray = [p for p in remote if p not in payload]

    print('identical : %d' % (len(payload) - len(new) - len(changed)))
    print('new       : %s' % (', '.join(sorted(new)) or 'none'))
    print('changed   : %s' % (', '.join(sorted(changed)) or 'none'))
    print('on the server, not in the kit: %s' % (', '.join(sorted(stray)) or 'none'))

    if CHECK:
        print('\n--check: nothing was written')
        return
    if not new and not changed and not (CLEAN and stray):
        print('\nnothing to do')
        return

    # Upload via /tmp, then move with sudo: the kit directory is root-owned in
    # places, and sftp writing straight into it fails with EACCES.
    for path in sorted(new + changed):
        C.put_text(client, payload[path].decode('utf-8'), '/tmp/a2z_upload')
        C.run(client, 'mkdir -p %s/import && cp /tmp/a2z_upload %s/%s '
                      '&& chmod 644 %s/%s && rm -f /tmp/a2z_upload'
                      % (home, home, path, home, path), use_sudo=True)
        print('   uploaded %s' % path)
    if 'run_step.sh' in new + changed:
        C.run(client, 'chmod 755 %s/run_step.sh' % home, use_sudo=True)

    if CLEAN and stray:
        for path in sorted(stray):
            C.run(client, 'rm -f %s/%s' % (home, path), use_sudo=True)
            print('   removed  %s' % path)

    print('\ndone')


if __name__ == '__main__':
    main()
