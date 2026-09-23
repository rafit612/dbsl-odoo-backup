# -*- coding: utf-8 -*-
"""
Migration 19.0.1.2.0 — Fleet Trip models
The ir.sequence record is created via data/fleet_trip_sequence.xml (noupdate=1).
This pre-migration script is intentionally minimal — Odoo creates the new model
tables (fleet_vehicle_trip, fleet_vehicle_trip_segment) automatically during upgrade.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    _logger.info('Fleet Trip pre-migration 19.0.1.2.0 — nothing to do, tables created by ORM.')
