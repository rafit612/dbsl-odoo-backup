from odoo import api, SUPERUSER_ID

def migrate(cr, version):
    cr.execute("""
        ALTER TABLE biometric_device_details
        ADD COLUMN IF NOT EXISTS adms_receive_only boolean NOT NULL DEFAULT true;
        UPDATE biometric_device_details SET adms_receive_only = true;
    """)
