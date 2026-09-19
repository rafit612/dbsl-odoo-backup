# -*- coding: utf-8 -*-
"""Deduplicate dotbd.ecommerce.binding before the unique constraints are
(re)created as models.Constraint.

Odoo 19 silently ignores the old `_sql_constraints` attribute (see
odoo/orm/model_classes.py), so a database that ran 19.0.1.0.0 may already
hold duplicate bindings the ORM never rejected. Adding the constraint on an
upgrade with duplicate rows present would fail outright, so any duplicates
are removed first, keeping the lowest id (the earliest-created, presumably
still-referenced row) of each group.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    for column, label in (
        ('external_id', 'external_uniq (backend_id, model_name, external_id)'),
        ('res_id', 'odoo_uniq (backend_id, model_name, res_id)'),
    ):
        cr.execute(
            """
            DELETE FROM dotbd_ecommerce_binding b
            USING dotbd_ecommerce_binding keep
            WHERE b.backend_id = keep.backend_id
              AND b.model_name = keep.model_name
              AND b.%s = keep.%s
              AND b.id > keep.id
            """ % (column, column)
        )
        if cr.rowcount:
            _logger.warning(
                'dotbd_ecommerce_connector: removed %s duplicate binding(s) '
                'that violated %s before recreating it as a real constraint.',
                cr.rowcount, label,
            )
