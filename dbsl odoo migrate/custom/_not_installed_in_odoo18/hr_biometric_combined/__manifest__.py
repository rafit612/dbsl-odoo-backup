# -*- coding: utf-8 -*-
{
    'name': 'Combined Biometric Attendance Integration',
    'version': '1.0.0',
    'category': 'Human Resources',
    'summary': 'Combined module integrating ZKteco uFace 202 and multiple biometric devices with HR Attendance',
    'description': """
This module combines the functionalities of the hr_zk_attendance and odoo-biometric-attendance modules.
It supports biometric attendance integration for ZKteco uFace 202 and multiple other biometric devices including ZKTeco, eSSL, Cams, and more.
""",
    'author': 'Cybrosys Techno Solutions & Cams Biometrics',
    'company': 'Cybrosys Techno Solutions & Cams Biometrics',
    'maintainer': 'Cybrosys Techno Solutions & Cams Biometrics',
    'website': 'https://www.cybrosys.com',
    'depends': ['base_setup', 'hr', 'hr_attendance'],
    'external_dependencies': {
        'python': ['pyzk'],
    },
    'data': [
        # From hr_zk_attendance
        'security/ir.model.access.csv',
        'views/biometric_device_details_views.xml',
        'views/hr_employee_views.xml',
        'views/daily_attendance_views.xml',
        'views/biometric_device_attendance_menus.xml',
        'views/res_config_settings_views.xml',
        'views/device_service_tag_views.xml',
        'views/hr_attendance_views.xml',
        'views/hr_employee_views.xml',
    ],
    'images': [
        'static/description/banner.jpg',
        'static/description/banner.png',
    ],
    'license': 'AGPL-3',
    'installable': True,
    'auto_install': False,
    'application': False,
}
