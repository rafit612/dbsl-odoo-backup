# -*- coding: utf-8 -*-
"""
Migration: 18.0.1.1.0 (pre-migrate)

Ensure the daily lunch-voting columns on res_company exist BEFORE the ORM
loads. res.company is read on almost every request, so if the server restarts
with the new code before ``-u`` finishes, a missing column crashes the whole
instance. Creating them here (idempotent) closes that window.

Note: lunch_vote_image is an attachment-backed Image field (no DB column), so
it is intentionally not listed here.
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
        logger.info("18.0.1.1.0 pre: added %s.%s", table, col)


def migrate(cr, version):
    _ensure_col(cr, 'res_company', 'lunch_voting_enabled', 'boolean', 'false')
    _ensure_col(cr, 'res_company', 'lunch_vote_open_time', 'double precision', '10.0')
    _ensure_col(cr, 'res_company', 'lunch_vote_close_time', 'double precision', '11.0')
    _ensure_col(cr, 'res_company', 'lunch_vendor_mobile', 'varchar', None)
    _ensure_col(cr, 'res_company', 'lunch_sms_template', 'text', None)
    _ensure_col(cr, 'res_company', 'lunch_vote_image_filename', 'varchar', None)
    _ensure_col(cr, 'res_company', 'lunch_full_amount', 'double precision', '80.0')
    _ensure_col(cr, 'res_company', 'lunch_company_amount', 'double precision', '60.0')
    logger.info("18.0.1.1.0 pre: complete")
