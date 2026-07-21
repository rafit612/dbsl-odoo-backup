# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
{
    'name': 'DotBD Face Attendance',
    'version': '19.0.1.0.0',
    'category': 'Human Resources/Attendance',
    'sequence': 11,
    'summary': "Face-recognition attendance for Odoo 19 — camera server bridge, "
               "hr.attendance from faces, unknown-visitor log, live feed, retention.",
    'description': """
DotBD Face Attendance
=====================
The Odoo side of the face-attendance system. A standalone server app (RTSP + face
recognition) pushes results here over a token-authenticated REST API; this module stores
the configuration, turns check-in/out into hr.attendance, logs unknown visitors, exposes
enrolled people's photos to the server, and embeds the live feed.

All heavy video/AI work runs on the server, never in an Odoo worker.
""",
    'author': "Rafiur Rahman Rafit",
    'company': "Dot BD Solutions Limited",
    'maintainer': "Dot BD Solutions Limited",
    'depends': ['base', 'base_setup', 'hr', 'hr_attendance', 'contacts'],
    'data': [
        'security/face_attendance_security.xml',
        'security/ir.model.access.csv',
        'data/face_retention_policy_data.xml',
        'views/face_server_views.xml',
        'views/face_camera_views.xml',
        'views/face_identity_views.xml',
        'views/face_event_views.xml',
        'views/face_unknown_visitor_views.xml',
        'views/face_recording_views.xml',
        'views/face_plate_event_views.xml',
        'views/face_media_purge_views.xml',
        'views/face_presence_views.xml',
        'views/face_presence_session_views.xml',
        'views/face_retention_policy_views.xml',
        'views/res_config_settings_views.xml',
        'views/setup_guide_templates.xml',
        'views/camera_wall_templates.xml',
        'views/camera_live_templates.xml',
        'views/face_attendance_menus.xml',
    ],
    'price': 69.00,
    'currency': 'USD',
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'OPL-1',
}
