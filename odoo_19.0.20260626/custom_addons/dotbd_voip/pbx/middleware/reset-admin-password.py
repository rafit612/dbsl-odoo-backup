#!/usr/bin/python3
"""Reset a middleware portal administrator password from the host console."""
from getpass import getpass

import app

username = input('Administrator username: ').strip()
password = getpass('New password (minimum 14 characters): ')
confirmation = getpass('Confirm new password: ')
if len(password) < 14:
    raise SystemExit('Password must be at least 14 characters.')
if password != confirmation:
    raise SystemExit('Passwords do not match.')
with app.db() as conn, conn.cursor() as cursor:
    cursor.execute('UPDATE admins SET password_hash=%s WHERE username=%s RETURNING username',
                   (app.hash_password(password), username))
    row = cursor.fetchone()
    if not row:
        raise SystemExit('No administrator with that username exists.')
    cursor.execute('INSERT INTO audit_log(tenant_slug,action,detail) VALUES(%s,%s,%s)',
                   ('', 'admin-password-reset', 'Administrator password reset from host console'))
print(f"Password updated for {row['username']}.")
