# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2024-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit
#
################################################################################
{
    "name": "Smart Islamic Office Dashboard",
    "version": "18.0.1.2.0",
    "summary": "Complete Digital Office Board with Prayer Times, Ramadan Schedule, Attendance, Notices & Stats 🕌",
    "description": """
Smart Islamic Office Dashboard
==============================
Transform your office display into a productive and spiritually connected hub. 
Designed for modern Islamic workplaces, this module combines essential business KPIs with religious observances.

 **Key Features:**
 🕌 **Islamic Essentials:**
   - **Salat Times:** Automatic prayer times (Fajr, Dhuhr, Asr, Maghrib, Isha) with sunrise data.
   - **Ramadan Mode:** dedicated Sehri/Iftar countdowns and calendar.
   - **Islamic Calendar:** Hijri date display alongside Gregorian.

 🏢 **Office Productivity:**
   - **Smart Staff Check-in:** Real-time attendance status for logged-in users.
   - **Business Stats:** Project status, Sales pipeline, and Client leads.
   - **Leave Management:** Time-off summaries and upcoming holidays.
   - **Digital Notice Board:** Pin important announcements and circulars.

 🎨 **Modern Experience:**
   - **Themes:** Built-in Light & Dark modes affecting the entire dashboard.
   - **Apps Grid:** Quick launcher for Odoo apps.
   - **Responsive Design:** Works on large TV screens, desktops, and tablets.

 **Perfect for:** 
 - Reception Displays
 - Employee Common Areas
 - Personal Dashboards

    """,
    "author": "Dot BD Solutions Limited",
    "company": "Dot BD Solutions Limited",
    "maintainer": "Rafiur Rahman Rafit",
    "website": "https://dotbdsolutions.com",
    "support": "info@dotbdsolutions.com",
    "license": "LGPL-3",
    "keywords": [
        "Islamic Dashboard",
        "Office Board",
        "Prayer Times",
        "Salat",
        "Namaz",
        "Ramadan",
        "Hijri",
        "Checkin",
        "Attendance",
        "Digital Signage",
        "HR Dashboard"
    ],
    "category": "Human Resources",
    "depends": [
        "web",
        "hr",
        "hr_attendance",
        "hr_holidays",
        "project",
        "sale",
        "crm",
        "resource",
    ],
    "data": [
        "security/ir.model.access.csv",
        "data/dbsl_lunch_vote_data.xml",
        "views/dbsl_info_board_views.xml",
        "views/dbsl_salat_time_views.xml",
        "views/dbsl_ramadan_schedule_views.xml",
        "views/dbsl_notice_views.xml",
        "views/dbsl_special_day_views.xml",
        "views/menu_bookmark_views.xml",
        "views/res_config_setting_views.xml",
        "views/dbsl_info_board_menus.xml",
        "views/dbsl_lunch_vote_views.xml",
    ],
    "assets": {
        "web.assets_backend": [
            "dbsl_info_board/static/src/components/**/*",
            "dbsl_info_board/static/src/webclient/**/*",
        ],
    },
    "images": [
        "static/description/banner.png",
    ],
    "auto_install": False,
    "application": True,
    "installable": True,
}
