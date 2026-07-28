# -*- coding: utf-8 -*-
"""Rename ZKTeco-era 'adms_*' columns on biometric_device_details to their
Hikvision-appropriate 'push_*' names, preserving existing data.

Runs before the ORM syncs the new field definitions, so the old column is
renamed in place rather than left as an orphaned column while a new empty
one gets created.
"""

# (old_column, new_column) - only fields that are actually stored in the DB;
# the compute-only, non-stored adms_server_url/_port/_url_raw/_host_ip and
# adms_pending_activation fields have no column and need no migration.
RENAMES = [
    ('adms_attlog_stamp', 'push_attlog_stamp'),
    ('adms_auto_fill_serial', 'push_auto_fill_serial'),
    ('adms_auto_registered', 'push_auto_registered'),
    ('adms_custom_timezone', 'push_custom_timezone'),
    ('adms_device_echo_time', 'push_device_echo_time'),
    ('adms_device_seen_time', 'push_device_seen_time'),
    ('adms_device_seen_tz', 'push_device_seen_tz'),
    ('adms_last_heartbeat', 'push_last_heartbeat'),
    ('adms_offline_threshold', 'push_offline_threshold'),
    ('adms_operlog_stamp', 'push_operlog_stamp'),
    ('adms_port_status_html', 'push_port_status_html'),
    ('adms_push_count', 'push_record_count'),
    ('adms_receive_only', 'push_receive_only'),
    ('adms_status', 'push_status'),
    ('adms_time_offset_hours', 'push_time_offset_hours'),
]


def migrate(cr, version):
    cr.execute("""
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'biometric_device_details'
    """)
    existing = {row[0] for row in cr.fetchall()}

    for old, new in RENAMES:
        if old in existing and new not in existing:
            cr.execute(
                'ALTER TABLE biometric_device_details '
                'RENAME COLUMN "%s" TO "%s"' % (old, new)
            )

    # The connection_mode/source selection value 'adms' -> 'push'. Both
    # biometric_device_details.connection_mode and
    # hikvision_machine_attendance.source use this value.
    cr.execute("""
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'biometric_device_details' AND column_name = 'connection_mode'
    """)
    if cr.fetchone():
        cr.execute("""
            UPDATE biometric_device_details SET connection_mode = 'push'
            WHERE connection_mode = 'adms'
        """)

    cr.execute("""
        SELECT column_name FROM information_schema.columns
        WHERE table_name = 'hikvision_machine_attendance' AND column_name = 'source'
    """)
    if cr.fetchone():
        cr.execute("""
            UPDATE hikvision_machine_attendance SET source = 'push'
            WHERE source = 'adms'
        """)
