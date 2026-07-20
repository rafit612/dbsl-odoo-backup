# -*- coding: utf-8 -*-
"""
Migration: 18.0.5.10.40
Remove old duplicate map menus from previous versions.
All map features are now unified in a single menu + template.
"""

import logging
logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Delete old OWL client action menu and device-only map action."""
    
    # 1. Delete old OWL Employee Attendance Map menu
    cr.execute("""
        DELETE FROM ir_ui_menu 
        WHERE id IN (
            SELECT res_id FROM ir_model_data 
            WHERE module = 'dotbd_hr_zk_attendance_suite' 
            AND name = 'menu_employee_attendance_map'
        )
    """)
    if cr.rowcount:
        logger.info("Removed old menu_employee_attendance_map (%d rows)", cr.rowcount)
    
    # 2. Delete old OWL client action
    cr.execute("""
        DELETE FROM ir_act_client 
        WHERE id IN (
            SELECT res_id FROM ir_model_data 
            WHERE module = 'dotbd_hr_zk_attendance_suite' 
            AND name = 'action_employee_attendance_map'
        )
    """)
    if cr.rowcount:
        logger.info("Removed old action_employee_attendance_map (%d rows)", cr.rowcount)
    
    # 3. Delete old Device Location Map URL action (was only action, no menu)
    cr.execute("""
        DELETE FROM ir_act_url 
        WHERE id IN (
            SELECT res_id FROM ir_model_data 
            WHERE module = 'dotbd_hr_zk_attendance_suite' 
            AND name = 'action_device_location_map'
        )
    """)
    if cr.rowcount:
        logger.info("Removed old action_device_location_map (%d rows)", cr.rowcount)
    
    # 4. Clean up orphaned ir_model_data entries
    cr.execute("""
        DELETE FROM ir_model_data 
        WHERE module = 'dotbd_hr_zk_attendance_suite' 
        AND name IN (
            'menu_employee_attendance_map', 
            'action_employee_attendance_map',
            'action_device_location_map'
        )
    """)
    if cr.rowcount:
        logger.info("Cleaned up old ir_model_data entries (%d rows)", cr.rowcount)
    
    logger.info("✅ Map menu cleanup migration complete - unified map only")