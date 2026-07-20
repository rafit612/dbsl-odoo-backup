# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.0.19.

First-Period Extra % moved from project.project to investment.record (owner
follow-up after the Maryland2 QA pass): the project now only holds an
optional policy CAP (``first_period_extra_max_percent``); the actual delay
measurement and approval decision live per investment.

No data migration needed: the feature was added in 19.0.2.0.17 and confirmed
unused on the live database before this rename (no project had a non-zero
``first_period_extra_percent``), so there is nothing to carry over.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    _logger.info(
        'installment_management 19.0.2.0.19: First-Period Extra %% relocated '
        'from project.project to investment.record. No data to migrate.'
    )
