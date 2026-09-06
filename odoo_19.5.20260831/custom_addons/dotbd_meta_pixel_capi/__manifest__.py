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
    'name': "Facebook Conversions API and Facebook Meta Pixel",
    'version': '19.5.3.2.5',
    'category': 'Website',
    'summary': (
        "Meta Pixel + CAPI server-side tracking with event deduplication. "
        "Facebook Lead Ads webhook to Odoo CRM leads. "
        "PageView, ViewContent, AddToCart, InitiateCheckout, Purchase, Lead events. "
        "SHA-256 PII hashing, fbp/fbc, GTM dataLayer, UTM attribution."
    ),
    'description': (
        "Meta Pixel & Conversions API | Facebook Lead Ads to Odoo CRM\n"
        "=============================================================\n\n"
        "Keywords: Meta Pixel, Facebook Pixel, Conversions API, CAPI, Facebook Lead Ads, "
        "Lead Ads CRM, Facebook Ads Tracking, eCommerce Tracking, Server Side Tracking, "
        "Facebook Webhook, GTM dataLayer, UTM attribution, Purchase Tracking, "
        "AddToCart Tracking, ViewContent, InitiateCheckout, PageView, SHA-256 hashing, "
        "fbp fbc cookie, event deduplication, Odoo Facebook integration, "
        "Facebook CRM integration, Meta Ads, Facebook Ads, Pixel Tracking Odoo\n\n"
        "Full Meta/Facebook integration for Odoo:\n"
        "  - Meta Pixel (browser) + Conversions API (server-side) with deduplication\n"
        "  - Events: PageView, ViewContent, AddToCart, InitiateCheckout, Purchase, Lead\n"
        "  - Facebook Lead Ads webhook creates crm.lead automatically\n"
        "  - UTM source/medium/campaign attribution on every lead\n"
        "  - All PII hashed per Facebook spec (SHA-256 with normalization)\n"
        "  - fbp/fbc cookie support, external_id, GTM dataLayer compatible\n"
    ),
    'author': 'Dot BD Solutions Limited',
    'company': 'Dot BD Solutions Limited',
    'maintainer': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'depends': ['base', 'website_sale', 'payment', 'crm', 'utm', 'auth_signup'],
    'data': [
        'views/res_config_settings_views.xml',
        'views/website_views.xml',
        'views/meta_pixel_template.xml',
    ],
    'images': [
        'static/description/banner.png',
    ],
    'price': 29.99,
    'currency': 'USD',
    'license': 'OPL-1',
    'installable': True,
    'auto_install': False,
    'application': False,
}
