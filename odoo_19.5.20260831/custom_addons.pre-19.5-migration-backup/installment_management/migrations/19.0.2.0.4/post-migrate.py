# -*- coding: utf-8 -*-
"""Post-migration script for 19.0.2.0.4.

The ORM creates the project-level investment rule fields and partner transfer
override field during module upgrade. No data rewrite is required here because
existing product rules remain valid fallbacks until project rules are filled.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    _logger.info("Project-level investment royalty fields are ready for configuration.")
