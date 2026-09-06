# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
{
    'name': 'FaceNet Attendance',
    'version': '19.0.1.0.0',
    'category': 'Human Resources/Attendance',
    'sequence': 11,
    'summary': "AI face-recognition attendance for Odoo 19 — automatic check-in/out, live "
               "camera wall, floor map tracking, unknown-visitor log, restricted-area alarms.",
    'description': """
FaceNet Attendance
===================
Turns the cameras you already have into an AI-powered attendance and site-awareness system.
People are recognized by face as they arrive and leave — hr.attendance records itself, no
badges or fingerprint scanners needed. A standalone AI recognition server (RTSP + face
detection/recognition) pushes results here over a token-authenticated REST API; this module
stores the configuration, turns check-in/out into hr.attendance, logs unknown visitors,
exposes enrolled people's photos to the server, and embeds the live camera wall and floor map.

All heavy video/AI work runs on the separate server app, never in an Odoo worker.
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
        'views/face_interaction_session_views.xml',
        'views/face_zone_views.xml',
        'views/face_zone_session_views.xml',
        'views/face_not_working_event_views.xml',
        'views/face_unauthorized_access_views.xml',
        'views/face_break_event_views.xml',
        'views/face_floor_views.xml',
        'views/face_retention_policy_views.xml',
        'views/res_config_settings_views.xml',
        'views/hr_employee_views.xml',
        'views/setup_guide_templates.xml',
        'views/camera_wall_templates.xml',
        'views/camera_live_templates.xml',
        'views/face_floor_templates.xml',
        'views/dashboard_templates.xml',
        'views/face_attendance_menus.xml',
    ],
    'images': [
        'static/description/banner-hero.png',
        'static/description/screenshot-1-camera-wall.png',
        'static/description/screenshot-2-live-view-ai.png',
        'static/description/screenshot-3-floor-map.png',
        'static/description/screenshot-4-presence-board.png',
        'static/description/screenshot-5-settings.png',
        'static/description/screenshot-6-operations-menu.png',
        'static/description/screenshot-7-privacy-delete.png',
        'static/description/screenshot-8-learning.png',
        'static/description/screenshot-9-ai-learning.png',
        'static/description/screenshot-10-attendance-events.png',
        'static/description/screenshot-11-zone-work-time.png',
        'static/description/screenshot-12-unknown-visitors.png',
    ],
    'price': 399.00,
    'currency': 'USD',
    'installable': True,
    'application': True,
    'auto_install': False,
    'license': 'OPL-1',
}
