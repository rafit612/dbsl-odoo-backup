# -*- coding: utf-8 -*-
"""Pre-migration for 19.0.2.0.17 (stale split_chairman_percent cleanup).

Older builds left a ``split_chairman_percent`` field registered in
``ir_model_fields`` (with no backing column) on product/project models.
The field no longer exists in the code, but as long as the row survives in
``ir_model_fields`` the registry keeps loading it as a stored field, so any
fetch of product.template rows crashes with::

    psycopg2.errors.UndefinedColumn:
        column product_template.split_chairman_percent does not exist

(e.g. rendering a product many2one display_name on investment list views).
A normal ``-u`` does not remove it because the row is not owned by this
module's current field set, so it must be deleted explicitly before the
registry is rebuilt.
"""
import logging

_logger = logging.getLogger(__name__)

STALE_FIELDS = [
    ('product.template', 'split_chairman_percent'),
    ('product.product', 'split_chairman_percent'),
    ('project.project', 'split_chairman_percent'),
]


def migrate(cr, version):
    if not version:
        return

    for model, fname in STALE_FIELDS:
        cr.execute(
            "SELECT id FROM ir_model_fields WHERE model = %s AND name = %s",
            (model, fname),
        )
        ids = tuple(row[0] for row in cr.fetchall())
        if not ids:
            continue
        cr.execute(
            "DELETE FROM ir_model_data"
            " WHERE model = 'ir.model.fields' AND res_id IN %s",
            (ids,),
        )
        cr.execute("DELETE FROM ir_model_fields WHERE id IN %s", (ids,))
        table = model.replace('.', '_')
        cr.execute(
            'ALTER TABLE "%s" DROP COLUMN IF EXISTS "%s"' % (table, fname)
        )
        _logger.info(
            "Removed stale field %s.%s (ir_model_fields ids %s)",
            model, fname, list(ids),
        )
