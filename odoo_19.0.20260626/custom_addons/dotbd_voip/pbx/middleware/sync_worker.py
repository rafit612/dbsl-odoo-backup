#!/usr/bin/python3
"""Called by systemd timer to reconcile active tenants from Odoo."""
import app
import time

app.init_db()
with app.db() as conn, conn.cursor() as cur:
    cur.execute('''select slug,active from tenants
                   where active and (synced_at is null or synced_at <= now() - make_interval(mins => sync_minutes))
                   order by id''')
    tenants = cur.fetchall()
with app.db() as conn, conn.cursor() as cur:
    cur.execute('select slug from tenants order by id')
    all_tenants = cur.fetchall()
for tenant in tenants:
    slug = tenant['slug']
    try:
        app.sync(slug)
    except Exception as exc:
        app.record_sync_error(slug, exc)
# The PBX keeps a temporary spool copy while uploading recordings to Odoo.
# Bound local disk use even if a carrier call never reaches a later sync.
for tenant in all_tenants:
    monitor = app.DATA / tenant['slug'] / 'spool' / 'monitor'
    if monitor.exists():
        cutoff = time.time() - 7 * 86400
        for recording in monitor.iterdir():
            try:
                if recording.is_file() and recording.stat().st_mtime < cutoff:
                    recording.unlink()
            except OSError:
                pass
app.check_operational_alerts()
