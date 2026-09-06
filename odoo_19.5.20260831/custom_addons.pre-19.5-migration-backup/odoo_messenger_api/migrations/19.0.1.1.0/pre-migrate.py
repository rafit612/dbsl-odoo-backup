# Migration: 19.0.1.0.0 → 19.0.1.1.0
# Adds messenger_blocked (bool) and messenger_linked_user_id (int FK) to res_partner.
# Running this in pre-migrate means the columns exist before the ORM touches res.partner,
# which prevents "column does not exist" errors during the upgrade.

import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Add new res.partner columns introduced by odoo_messenger_api 1.1.0."""

    # --- messenger_blocked ---------------------------------------------------
    cr.execute("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_name = 'res_partner'
          AND column_name = 'messenger_blocked'
    """)
    if not cr.fetchone():
        _logger.info("migration 19.0.1.1.0: adding res_partner.messenger_blocked")
        cr.execute("""
            ALTER TABLE res_partner
            ADD COLUMN messenger_blocked boolean NOT NULL DEFAULT false
        """)
    else:
        _logger.info("migration 19.0.1.1.0: res_partner.messenger_blocked already exists, skipping")

    # --- messenger_linked_user_id --------------------------------------------
    cr.execute("""
        SELECT column_name
        FROM information_schema.columns
        WHERE table_name = 'res_partner'
          AND column_name = 'messenger_linked_user_id'
    """)
    if not cr.fetchone():
        _logger.info("migration 19.0.1.1.0: adding res_partner.messenger_linked_user_id")
        cr.execute("""
            ALTER TABLE res_partner
            ADD COLUMN messenger_linked_user_id integer
            REFERENCES res_users(id) ON DELETE SET NULL
        """)
    else:
        _logger.info("migration 19.0.1.1.0: res_partner.messenger_linked_user_id already exists, skipping")
