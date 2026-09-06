# -*- coding: utf-8 -*-
"""Post-migration script for 19.0.2.0.10.

Issue #20: the commission engine no longer caps upline traversal at 5 levels
(0 now means unlimited and is the default). Databases where Settings were
saved under the old default have '5' persisted in ir.config_parameter, which
would keep silently truncating commissions for hierarchies deeper than 5.
Rewrite exactly that old default to '0'; any other explicitly chosen value
(e.g. '3', '10') is respected and left untouched.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    cr.execute(
        """
        UPDATE ir_config_parameter
           SET value = '0'
         WHERE key = 'installment_management.max_hierarchy_levels'
           AND value = '5'
        """
    )
    if cr.rowcount:
        _logger.info(
            "max_hierarchy_levels: old default '5' rewritten to '0' (unlimited) per issue #20."
        )

    # Issue #4: installment.plan.line now enforces server-side that its product
    # is installment-eligible. Products already referenced by existing plan
    # lines are de-facto installment products (they predate the flag) — mark
    # them so legacy plans keep working through resale/transfer/edit flows.
    cr.execute(
        """
        UPDATE product_template pt
           SET is_installment_product = TRUE
         WHERE pt.id IN (
                   SELECT DISTINCT pp.product_tmpl_id
                     FROM installment_plan_line ipl
                     JOIN product_product pp ON pp.id = ipl.product_id
               )
           AND pt.is_installment_product IS DISTINCT FROM TRUE
        """
    )
    if cr.rowcount:
        _logger.info(
            "Flagged %s legacy product template(s) referenced by installment plan "
            "lines as installment products (issue #4 constraint).", cr.rowcount,
        )
