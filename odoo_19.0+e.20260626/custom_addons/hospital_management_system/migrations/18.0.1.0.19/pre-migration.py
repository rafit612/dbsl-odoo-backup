import logging
from odoo import api, SUPERUSER_ID

_logger = logging.getLogger(__name__)

def migrate(cr, version):
    _logger.info(">>> UPGRADE START: Pre-migration script for 18.0.1.0.19")
    
    # 1. FORCE DROP the orphan table causing issues
    try:
        _logger.info("Forcing DROP of table 'hospital_service_package_line'...")
        cr.execute("DROP TABLE IF EXISTS hospital_service_package_line CASCADE")
        _logger.info("Drop command executed successfully (or table didn't exist).")
    except Exception as e:
        _logger.error("Failed to drop legacy table: %s", e)

    # 1. Cleanup Invalid Foreign Keys (Fix for Upgrade 18.0.1.0.19)
    try:
        _logger.info("Cleaning up invalid foreign keys in hospital_service_booking...")
        
        # Must drop NOT NULL constraint before setting to NULL
        cr.execute("ALTER TABLE hospital_service_booking ALTER COLUMN service_package_id DROP NOT NULL")
        
        cr.execute("""
            UPDATE hospital_service_booking 
            SET service_package_id = NULL 
            WHERE service_package_id IS NOT NULL 
            AND service_package_id NOT IN (SELECT id FROM product_template)
        """)
        _logger.info("Invalid foreign keys cleaned.")
    except Exception as e:
        _logger.error("Failed to clean FKs: %s", e)

    # 2. Cleanup Registry (Scorched Earth)
    try:
        _logger.info("Checking for orphan ir_model entries...")
        
        # Get model ID before deleting ir_model
        cr.execute("SELECT id FROM ir_model WHERE model = 'hospital.service.package.line'")
        model_row = cr.fetchone()
        
        if model_row:
            model_id = model_row[0]
            # Delete constraints first
            cr.execute("DELETE FROM ir_model_constraint WHERE model = %s", (model_id,))
            
        # Delete fields
        cr.execute("DELETE FROM ir_model_fields WHERE model = 'hospital.service.package.line'")
        
        # Finally delete ir_model
        cr.execute("DELETE FROM ir_model WHERE model = 'hospital.service.package.line'")
        
        # cr.execute("DELETE FROM ir_model_relation WHERE model = 'hospital.service.package.line'")
        _logger.info("Deep cleanup complete.")
    except Exception as e:
        _logger.error("Failed to cleanup ir_model: %s", e)

    _logger.info(">>> UPGRADE END: Pre-migration 18.0.1.0.19 complete.")
