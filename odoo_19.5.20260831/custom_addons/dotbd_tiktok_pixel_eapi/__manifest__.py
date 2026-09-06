# -*- coding: utf-8 -*-
#############################################################################
#
#    Dot BD Solutions Limited
#
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit (<https://www.dotbdsolutions.com>)
#
#    You can modify it under the terms of the Odoo Proprietary License
#    (OPL-1). See <https://www.odoo.com/documentation/master/legal/licenses.html>
#    for more details.
#
#############################################################################
{
    'name': "TikTok Pixel & Conversion API",
    'version': '19.5.1.1.0',
    'category': 'Website',
    'summary': (
        "TikTok Pixel + Conversion API (Events API) server-side tracking with deduplication. "
        "14 events: PageView, ViewContent, AddToCart, InitiateCheckout, AddPaymentInfo, "
        "PlaceAnOrder, Purchase, CompleteRegistration, Search, AddToWishlist, Subscribe, "
        "Contact, SubmitForm, SubmitApplication. SHA-256 Advanced Matching, ttclid/ttp, multi-website."
    ),
    'description': (
        "TikTok Pixel & Conversion API | Server-Side Tracking for Odoo 19\n"
        "==================================================================\n\n"
        "Keywords: TikTok Pixel, TikTok Conversion API, TikTok Events API, TikTok CAPI, "
        "TikTok EAPI, TikTok Server Side Tracking, TikTok Ads Tracking, "
        "TikTok eCommerce Tracking, TikTok Purchase Tracking, TikTok ViewContent, "
        "TikTok AddToCart, TikTok InitiateCheckout, TikTok PageView, "
        "TikTok Advanced Matching, SHA-256 hashing, ttclid, ttp cookie, "
        "TikTok event deduplication, TikTok advanced matching, "
        "Odoo TikTok integration, TikTok Ads Odoo, TikTok Pixel Odoo 19, "
        "TikTok Conversion Tracking Odoo, Server Side Conversion Tracking, "
        "TikTok for Business, TikTok marketing, TikTok retargeting, "
        "TikTok ROAS optimization, TikTok catalog tracking, "
        "website_event tracking, event registration tracking, "
        "newsletter subscribe tracking, contact form tracking, job application tracking, "
        "wishlist tracking, search tracking, form PII hashing\n\n"
        "Full TikTok integration for Odoo 19:\n"
        "  - TikTok Pixel (browser) + Conversion API (server-side) with deduplication\n"
        "  - 14 events: PageView, ViewContent, AddToCart, InitiateCheckout, AddPaymentInfo,\n"
        "    PlaceAnOrder, Purchase, CompleteRegistration, Search, AddToWishlist, Subscribe,\n"
        "    Contact, SubmitForm, SubmitApplication\n"
        "  - Advanced Matching: SHA-256 hashed email, phone (E.164), external_id\n"
        "  - Anonymous user matching via form field PII capture (crypto.subtle)\n"
        "  - Event registration form tracking with sessionStorage PII bridge\n"
        "  - ttclid capture from URL + _ttp cookie support\n"
        "  - Per-website pixel configuration override (multi-website ready)\n"
        "  - Test Event Code for Events Manager browser + server verification\n"
    ),
    'author': 'Dot BD Solutions Limited',
    'company': 'Dot BD Solutions Limited',
    'maintainer': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'depends': ['base', 'website_sale', 'payment', 'auth_signup'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/website_views.xml',
        'views/tiktok_pixel_template.xml',
    ],
    'images': [
        'static/description/banner.png',
        'static/description/ss_odoo_settings_tiktok.png',
        'static/description/ss_tiktok_overview_chart.png',
        'static/description/ss_tiktok_test_events_list.png',
        'static/description/ss_tiktok_test_event_detail.png',
        'static/description/ss_tiktok_test_events_open.png',
        'static/description/ss_tiktok_funnel_params.png',
        'static/description/screenshot_1_pixel_settings.png',
        'static/description/screenshot_2_advanced_matching.png',
        'static/description/screenshot_3_test_events.png',
        'static/description/screenshot_4_events_api.png',
    ],
    'price': 29.99,
    'currency': 'USD',
    'license': 'OPL-1',
    'installable': True,
    'auto_install': False,
    'application': False,
}
