# -*- coding: utf-8 -*-
{
    'name': 'kormiDotHRM — Mobile Backend',
    # Bumped for the stored fields added in this release (kormi.access.grant
    # role / is_manager, kormi.config require_login_with_token; 1.7.0:
    # kormi.notification applicant_* and kormi.config notify_new_applicants).
    # A new stored field with an unchanged manifest version is the classic
    # Odoo.sh UndefinedColumn crash — the registry skips the schema update.
    # 1.8.0: /kormi/api/v1/leave/stats (time-off statistics on Approvals).
    # 1.9.0: statistics filters and group by; hr.attendance check-in/out
    # source labels (computed, not stored).
    # 1.10.0: payroll (Odoo's own or Dot BD), timesheets and time-off balance
    # cards; kormi.config payroll_source / show_timesheets /
    # show_leave_balance are new stored fields.
    'version': '1.10.0',
    'category': 'Human Resources/Attendance',
    'summary': 'Backend for the kormiDotHRM mobile app. Serves internal users and '
               'portal users, on Odoo 18.0, 19.0 and 19.5.',
    'description': """
kormiDotHRM — Mobile Backend
=========================

Backend companion to the **kormiDotHRM** Flutter application.

Two audiences, two data paths
-----------------------------

* **Internal users** keep using the ordinary ORM through ``/web/dataset/call_kw``.
* **Portal users** have no ACL on HR models and cannot be granted one without
  being promoted to billable internal users. They talk only to the endpoints in
  this module, which run ``sudo()`` *after* checking a ``kormi.access.grant``
  record. Every portal write is audited.

Token authentication
--------------------

Devices enrol once and are issued an ``res.users.apikeys`` key. Odoo refuses API
keys at ``/web/session/authenticate`` (that path is interactive), so this module
exchanges a key for a session itself, at a single rate-limited endpoint.

Optional integrations
---------------------

Detected at runtime, never declared as dependencies:

* ``dotbd_hr_zk_attendance_suite``
* ``dotbd_hr_hikvision_attendance_suite``
* ``dotbd_hr_zkteco_hikvision``

Installs and runs perfectly well with none of them present.

Support
-------

* Email: info@dotbdsolutions.com
* Website: https://dotbdsolutions.com
    """,
    'author': 'Dot BD Solutions Limited',
    'maintainer': 'Rafiur Rahman Rafit',
    'website': 'https://www.dotbdsolutions.com',
    'license': 'OPL-1',
    'support': 'info@dotbdsolutions.com',
    'images': ['static/description/banner.png'],
    'depends': ['base', 'web', 'mail', 'hr', 'hr_attendance', 'hr_holidays'],
    'data': [
        'security/kormi_security.xml',
        'views/kormi_config_views.xml',
        'views/kormi_access_grant_views.xml',
        'views/kormi_site_views.xml',
        'views/hr_employee_views.xml',
        'views/hr_attendance_views.xml',
        'views/kormi_device_views.xml',
        'views/kormi_audit_log_views.xml',
        'views/kormi_notification_views.xml',
        'views/kormi_menus.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': False,
}
