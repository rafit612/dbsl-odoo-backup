# -*- coding: utf-8 -*-
"""SSH/SFTP to the target Odoo box, plus the two ways of running things on it.

Credentials come from ~/.config/a2z-migration/target.env (or $A2Z_TARGET_ENV),
never from this repo — see tools/target.env.example.
"""
import os
import shlex

import paramiko

DEFAULT_ENV = os.path.expanduser('~/.config/a2z-migration/target.env')


def load_target(path=None):
    path = path or os.environ.get('A2Z_TARGET_ENV', DEFAULT_ENV)
    if not os.path.exists(path):
        raise SystemExit(
            'No target file at %s.\n'
            'Copy a2z_migration/tools/target.env.example there, fill it in, '
            'and chmod 600 it.' % path)
    cfg = {}
    for line in open(path):
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            cfg[key.strip()] = value.strip()
    missing = [k for k in ('SSH_HOST', 'SSH_USER', 'SSH_PASSWORD', 'ODOO_DB') if not cfg.get(k)]
    if missing:
        raise SystemExit('%s is missing: %s' % (path, ', '.join(missing)))
    cfg.setdefault('ODOO_SERVICE', 'odoo192')
    cfg.setdefault('ODOO_CONF', '/etc/odoo192.conf')
    cfg.setdefault('ODOO_VENV', '/opt/odoo192/venv/bin/python')
    cfg.setdefault('REMOTE_HOME', '/home/adminuser/a2z')
    return cfg


def connect(cfg=None):
    cfg = cfg or load_target()
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(cfg['SSH_HOST'], username=cfg['SSH_USER'],
                   password=cfg['SSH_PASSWORD'], timeout=60)
    client.a2z_cfg = cfg
    return client


def run(client, command, use_sudo=False, timeout=600):
    """Run a shell command. `use_sudo` pipes the password to sudo -S.

    Quoting through sudo bit this project repeatedly: anything with quotes,
    parentheses or $ in it should go through `run_sql`/`put_script` instead of
    being inlined here.
    """
    cfg = client.a2z_cfg
    if use_sudo:
        command = "echo %s | sudo -S -p '' bash -c %s" % (
            shlex.quote(cfg['SSH_PASSWORD']), shlex.quote(command))
    _stdin, stdout, stderr = client.exec_command(command, timeout=timeout)
    out = stdout.read().decode('utf-8', 'replace')
    err = stderr.read().decode('utf-8', 'replace')
    return stdout.channel.recv_exit_status(), out, err


def put(client, local_path, remote_path):
    sftp = client.open_sftp()
    try:
        sftp.put(local_path, remote_path)
    finally:
        sftp.close()


def put_text(client, text, remote_path):
    sftp = client.open_sftp()
    try:
        with sftp.open(remote_path, 'w') as handle:
            handle.write(text)
    finally:
        sftp.close()


def run_sql(client, sql, database=None):
    """Run SQL by uploading it as a file.

    Inlining SQL into an ssh+sudo command line is how this project lost an hour
    to `unexpected EOF while looking for matching quote`. A file has no quoting
    problem at all.
    """
    cfg = client.a2z_cfg
    remote = '/tmp/a2z_query.sql'
    put_text(client, sql if sql.endswith('\n') else sql + '\n', remote)
    cmd = ('chmod 644 %s; PGPASSWORD=%s psql -h localhost -U %s -d %s -f %s'
           % (remote, shlex.quote(cfg['DB_PASSWORD']), cfg['DB_USER'],
              database or cfg['ODOO_DB'], remote))
    return run(client, cmd, use_sudo=True, timeout=1800)


def run_odoo_script(client, script_name, env=None, timeout=14400):
    """Feed one migration step into `odoo-bin shell` on the target.

    Output is tee'd to /tmp/a2z_live.log on the server AND returned. Note the
    live log only fills at the end: the pipeline's grep buffers, so watch the
    database rather than the log to follow a long step.
    """
    cfg = client.a2z_cfg
    exports = ' '.join('%s=%s' % (k, shlex.quote(str(v))) for k, v in (env or {}).items())
    inner = 'bash %s/run_step.sh %s' % (cfg['REMOTE_HOME'], script_name)
    command = ('%s bash -c %s' % (exports, shlex.quote(inner))) if exports else inner
    return run(client, command, use_sudo=True, timeout=timeout)
