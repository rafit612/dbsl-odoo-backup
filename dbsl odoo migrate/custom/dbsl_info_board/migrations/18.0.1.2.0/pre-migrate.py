# -*- coding: utf-8 -*-
"""
Migration: 18.0.1.2.0 (pre-migrate)

Ensure the lunch pricing/subsidy columns on res_company exist before the ORM
loads (res.company is read on almost every request).
"""

import logging

logger = logging.getLogger(__name__)


def _ensure_col(cr, table, col, col_type, default):
    cr.execute(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name=%s AND column_name=%s",
        (table, col))
    if not cr.fetchone():
        if default is None:
            cr.execute(f'ALTER TABLE {table} ADD COLUMN "{col}" {col_type}')
        else:
            cr.execute(
                f'ALTER TABLE {table} ADD COLUMN "{col}" {col_type} DEFAULT %s',
                (default,))
        logger.info("18.0.1.2.0 pre: added %s.%s", table, col)


def migrate(cr, version):
    _ensure_col(cr, 'res_company', 'lunch_full_amount', 'double precision', '80.0')
    _ensure_col(cr, 'res_company', 'lunch_company_amount', 'double precision', '60.0')
    logger.info("18.0.1.2.0 pre: complete")
