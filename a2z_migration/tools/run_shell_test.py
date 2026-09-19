#!/usr/bin/env python3
"""Run employee_information_a2z shell tests on the TEST server (odoo192).

    tools/run_shell_test.py test_withdrawal_two_step.py test_employee_query.py

Each file is uploaded and piped into `odoo-bin shell`; the tests roll their
own transaction back. A file only counts as passed when it prints its
"=== ... PASSED ===" line. Production is deliberately not a target.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conn as C  # noqa: E402

TESTS_DIR = '/home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626/custom_addons/employee_information_a2z/tests/shell'


def main(names):
    client = C.connect()
    failed = []
    for name in names:
        local = name if os.path.isabs(name) else os.path.join(TESTS_DIR, name)
        remote = '/tmp/%s' % os.path.basename(local)
        log = '/tmp/%s.log' % os.path.splitext(os.path.basename(local))[0]
        C.put(client, local, remote)
        rc, out, err = C.run(client,
            'chmod 644 %s && sudo -u odoo192 /opt/odoo192/venv/bin/python3 /opt/odoo-src/odoo-bin shell '
            '-c /etc/odoo192.conf -d odoo192_db --no-http --logfile=%s < %s 2>&1; echo EXIT=$?' % (remote, log, remote),
            use_sudo=True, timeout=3000)
        text = out or err
        print('\n================ %s ================' % os.path.basename(local))
        print(text[-12000:])
        rc2, logerr, _ = C.run(client, "grep -nE 'Traceback|ERROR' %s | head -8 || true" % log, use_sudo=True)
        print('log errors:', logerr.strip() or 'none')
        if not re.search(r'=== .* (\d+)/\1 PASSED ===', text):
            failed.append(os.path.basename(local))
    print('\nSUMMARY: %s' % ('ALL PASSED' if not failed else 'FAILED: ' + ', '.join(failed)))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main(sys.argv[1:])
