def migrate(cr, version):
    """1.1.0 dropped change notifications: remove their leftover tables."""
    cr.execute("""
        DROP TABLE IF EXISTS openclaw_notify_trigger_field_rel, openclaw_notify_payload_field_rel,
                             openclaw_event, openclaw_notify_rule CASCADE
    """)
