# -*- coding: utf-8 -*-
"""
Post-migration 18.0.1.2.0 — Fleet Trip models
Verifies tables were created and logs column counts.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    _logger.info('Fleet Trip migration 18.0.1.2.0 — post-migrate start')

    for table in ('fleet_vehicle_trip', 'fleet_vehicle_trip_segment'):
        cr.execute("""
            SELECT COUNT(*) FROM information_schema.columns
            WHERE table_name = %s AND table_schema = 'public'
        """, (table,))
        count = cr.fetchone()[0]
        if count:
            _logger.info('  Table %s: %d columns OK', table, count)
        else:
            _logger.warning('  Table %s: NOT FOUND — check model registration!', table)
