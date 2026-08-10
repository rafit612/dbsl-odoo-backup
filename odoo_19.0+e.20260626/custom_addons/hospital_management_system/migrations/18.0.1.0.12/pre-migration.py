import logging

_logger = logging.getLogger(__name__)

def migrate(cr, version):
    _logger.info("Pre-migration: Fixing upgrade constraints for version %s", version)

    # 1. Drop the table that caused the specific error reported by the user
    # Error: hospital_service_package_line_service_id_fkey
    # This table was verified to be empty.
    _logger.info("Pre-migration: Dropping table hospital_service_package_line")
    cr.execute("DROP TABLE IF EXISTS hospital_service_package_line CASCADE")

    # 2. Proactively drop the FK constraint on the booking table to prevent the next error
    # The users booking table has data, so we don't drop the table, just the constraint 
    # that links to the obsolete hospital.service.package table.
    _logger.info("Pre-migration: Dropping constraint hospital_service_booking_service_package_id_fkey")
    cr.execute("ALTER TABLE hospital_service_booking DROP CONSTRAINT IF EXISTS hospital_service_booking_service_package_id_fkey")
    
    _logger.info("Pre-migration checks complete.")
