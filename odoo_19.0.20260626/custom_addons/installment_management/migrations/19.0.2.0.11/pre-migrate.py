# -*- coding: utf-8 -*-
"""Pre-migration script for 19.0.2.0.11.

Adds the `duration_months_to` column introduced on
`installment.interest.rate`.

Why this is needed:
- Existing databases may already have the updated Python code loaded.
- `_onchange_duration()` searches using `duration_months_to`.
- If the module was copied/restarted without a schema upgrade, PostgreSQL
  raises: column installment_interest_rate.duration_months_to does not exist.

The column is intentionally nullable. Existing records keep NULL so they
continue to behave as exact-duration interest-rate rows.
"""

import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Create missing duration range column before ORM/model upgrade runs."""
    cr.execute(
        """
        ALTER TABLE IF EXISTS installment_interest_rate
        ADD COLUMN IF NOT EXISTS duration_months_to integer
        """
    )
    _logger.info(
        "Ensured installment_interest_rate.duration_months_to column exists."
    )
