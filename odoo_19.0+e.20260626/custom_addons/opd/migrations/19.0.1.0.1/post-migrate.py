# -*- coding: utf-8 -*-
"""
Migration 19.0.1.0.1 — post-migrate

`crm.lead.service_type` used to be defined by this module (opd), with
selection values ('hairtransplant', 'skincare'). It is now also defined by
hospital_management_system, with a different selection ('ht', 'skin',
'aesthetic', 'consultation') — since both modules can be installed
together, the field has been renamed here to `opd_service_type` to avoid
the two modules silently overriding each other's selection (which broke
production: existing leads stored 'hairtransplant', a value not present
in whichever module's definition happened to load last).

This migration, run after the ORM has created the new opd_service_type
column:
  1. Copies each lead's existing service_type value into the new
     opd_service_type column, preserving the original OPD workflow data.
  2. Remaps the shared service_type column to hospital_management_system's
     selection so existing leads stay valid under whichever module now
     owns that field.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    cr.execute("""
        UPDATE crm_lead
        SET opd_service_type = service_type
        WHERE service_type IN ('hairtransplant', 'skincare')
    """)
    _logger.info(
        "opd 19.0.1.0.1 post-migrate: copied %d lead(s) service_type -> opd_service_type",
        cr.rowcount
    )

    # Only remap the shared column if hospital_management_system actually
    # owns crm.lead.service_type now (it's the module with the newer
    # selection). If it's not installed, opd is still the sole owner of
    # that field and its own selection values remain valid as-is.
    cr.execute("""
        SELECT state FROM ir_module_module WHERE name = 'hospital_management_system'
    """)
    row = cr.fetchone()
    if not row or row[0] != 'installed':
        _logger.info(
            "opd 19.0.1.0.1 post-migrate: hospital_management_system not installed, "
            "leaving crm_lead.service_type as-is"
        )
        return

    cr.execute("""
        UPDATE crm_lead SET service_type = 'ht' WHERE service_type = 'hairtransplant'
    """)
    _logger.info(
        "opd 19.0.1.0.1 post-migrate: remapped %d lead(s) service_type hairtransplant -> ht",
        cr.rowcount
    )

    cr.execute("""
        UPDATE crm_lead SET service_type = 'skin' WHERE service_type = 'skincare'
    """)
    _logger.info(
        "opd 19.0.1.0.1 post-migrate: remapped %d lead(s) service_type skincare -> skin",
        cr.rowcount
    )
