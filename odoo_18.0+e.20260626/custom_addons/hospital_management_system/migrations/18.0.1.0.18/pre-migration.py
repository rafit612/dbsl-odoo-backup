import logging
from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)

def migrate(cr, version):
    _logger.info(">>> UPGRADE START: Pre-migration script for 18.0.1.0.18")
    
    # 1. FORCE DROP the orphan table causing issues
    # The model "hospital.service.package.line" was renamed to ".item", but the old table persists
    # and causes FK constraint errors because Odoo still tries to inspect it.
    try:
        _logger.info("Forcing DROP of table 'hospital_service_package_line'...")
        cr.execute("DROP TABLE IF EXISTS hospital_service_package_line CASCADE")
        _logger.info("Drop command executed successfully (or table didn't exist).")
    except Exception as e:
        _logger.error("Failed to drop legacy table: %s", e)

    # 2. Cleanup Registry (Scorched Earth)
    # Ensure no 'ir_model' entry exists for the old model name, which might trigger validation.
    try:
        _logger.info("Checking for orphan ir_model entries...")
        cr.execute("DELETE FROM ir_model WHERE model = 'hospital.service.package.line'")
        _logger.info("Deleted orphan model definitions if any.")
    except Exception as e:
        _logger.error("Failed to cleanup ir_model: %s", e)

    # 3. Deep Cleanup
    try:
        _logger.info("Performing deep registry cleanup...")
        # Get model ID
        cr.execute("SELECT id FROM ir_model WHERE model = 'hospital.service.package.line'")
        model_row = cr.fetchone()
        if model_row:
            model_id = model_row[0]
            # Delete constraints linked to model ID
            cr.execute("DELETE FROM ir_model_constraint WHERE model = %s", (model_id,))
        
        # Delete fields linked by model name
        cr.execute("DELETE FROM ir_model_fields WHERE model = 'hospital.service.package.line'")
        
        # ir_model_relation table does not exist in standard Odoo or is not relevant here.
        # cr.execute("DELETE FROM ir_model_relation WHERE model = 'hospital.service.package.line'")
        
        _logger.info("Deep cleanup complete.")
    except Exception as e:
        _logger.error("Deep cleanup failed: %s", e)

    _logger.info(">>> UPGRADE END: Pre-migration 18.0.1.0.18 complete.")
