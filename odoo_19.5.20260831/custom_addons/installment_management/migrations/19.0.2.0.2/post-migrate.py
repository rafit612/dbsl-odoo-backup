# -*- coding: utf-8 -*-
"""Post-migration script for 19.0.2.0.2.

Backfills snapshots introduced for real estate investment products,
royalty due dates, funding status visibility and transfer audit history.
"""
import logging

_logger = logging.getLogger(__name__)


def _column_exists(cr, table, column):
    cr.execute(
        """
        SELECT 1
          FROM information_schema.columns
         WHERE table_name = %s
           AND column_name = %s
        """,
        (table, column),
    )
    return bool(cr.fetchone())


def _columns_exist(cr, table, columns):
    return all(_column_exists(cr, table, column) for column in columns)


def migrate(cr, version):
    if not version:
        return

    _logger.info("Running post-migration for installment_management 19.0.2.0.2...")

    if _columns_exist(cr, 'investment_record', ['project_id', 'original_project_id', 'internal_project_id']):
        cr.execute(
            """
            UPDATE investment_record
               SET original_project_id = COALESCE(original_project_id, project_id),
                   internal_project_id = COALESCE(internal_project_id, project_id)
             WHERE project_id IS NOT NULL
            """
        )
        _logger.info("Backfilled project snapshots on %s investment record(s).", cr.rowcount)

    if _columns_exist(cr, 'investment_record', ['product_id', 'original_product_id', 'internal_product_id']):
        cr.execute(
            """
            UPDATE investment_record
               SET original_product_id = COALESCE(original_product_id, product_id),
                   internal_product_id = COALESCE(internal_product_id, product_id)
             WHERE product_id IS NOT NULL
            """
        )
        _logger.info("Backfilled product snapshots on %s investment record(s).", cr.rowcount)

    if _columns_exist(cr, 'investment_royalty_line', ['period_end', 'due_date']):
        cr.execute(
            """
            UPDATE investment_royalty_line
               SET due_date = COALESCE(due_date, period_end)
             WHERE period_end IS NOT NULL
            """
        )
        _logger.info("Backfilled royalty due dates on %s line(s).", cr.rowcount)

    if _columns_exist(cr, 'investment_royalty_line', ['record_id', 'partner_id']):
        cr.execute(
            """
            UPDATE investment_royalty_line line
               SET partner_id = record.partner_id
              FROM investment_record record
             WHERE line.record_id = record.id
               AND line.partner_id IS NULL
            """
        )
        _logger.info("Backfilled royalty investor snapshots on %s line(s).", cr.rowcount)

    if _columns_exist(cr, 'investment_royalty_line', ['record_id', 'project_id']):
        cr.execute(
            """
            UPDATE investment_royalty_line line
               SET project_id = record.project_id
              FROM investment_record record
             WHERE line.record_id = record.id
               AND line.project_id IS NULL
            """
        )
        _logger.info("Backfilled royalty project snapshots on %s line(s).", cr.rowcount)

    if _columns_exist(cr, 'investment_royalty_line', ['record_id', 'product_id']):
        cr.execute(
            """
            UPDATE investment_royalty_line line
               SET product_id = record.product_id
              FROM investment_record record
             WHERE line.record_id = record.id
               AND line.product_id IS NULL
            """
        )
        _logger.info("Backfilled royalty product snapshots on %s line(s).", cr.rowcount)

    _logger.info("Post-migration for installment_management 19.0.2.0.2 complete.")
