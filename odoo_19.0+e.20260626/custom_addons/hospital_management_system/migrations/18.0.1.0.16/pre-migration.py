import logging

_logger = logging.getLogger(__name__)

def migrate(cr, version):
    _logger.info(">>> UPGRADE START: Pre-migration script for 18.0.1.0.16")

    # 1. PRESERVE DATA: Copy service name from old table to new legacy_service_name column
    try:
        # Check if legacy_service_name column exists
        cr.execute("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name='hospital_service_booking' AND column_name='legacy_service_name'
        """)
        if not cr.fetchone():
            _logger.info("Adding 'legacy_service_name' column to hospital_service_booking")
            cr.execute("ALTER TABLE hospital_service_booking ADD COLUMN legacy_service_name VARCHAR")

        # Copy service names
        _logger.info("Copying service names to legacy column")
        cr.execute("""
           UPDATE hospital_service_booking b
           SET legacy_service_name = p.name
           FROM hospital_service_package p
           WHERE b.service_package_id = p.id
        """)
        _logger.info("Successfully copied service names.")
    except Exception as e:
        _logger.warning("Data preservation step failed: %s", e)


    # 2. DROP TABLE: hospital_service_package_line
    # This table causes the Foreign Key constraint error: hospital_service_package_line_service_id_fkey
    try:
        _logger.info("Dropping table hospital_service_package_line")
        cr.execute("DROP TABLE IF EXISTS hospital_service_package_line CASCADE")
        _logger.info("Dropped 'hospital_service_package_line'")
    except Exception as e:
        _logger.error("Failed to drop hospital_service_package_line: %s", e)

    # 3. DROP SQL CONSTRAINT: hospital_service_booking_service_package_id_fkey
    try:
        _logger.info("Dropping constraint hospital_service_booking_service_package_id_fkey")
        cr.execute("ALTER TABLE hospital_service_booking DROP CONSTRAINT IF EXISTS hospital_service_booking_service_package_id_fkey")
        _logger.info("Dropped booking FK constraint")
    except Exception as e:
        _logger.warning("Failed to drop booking constraint: %s", e)
    
    _logger.info(">>> UPGRADE END: Pre-migration script complete.")
