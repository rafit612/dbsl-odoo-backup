#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited
#    Author: Rafiur Rahman Rafit

{
    'name': 'Odoo CORS & Proxy Manager',
    'version': '19.0.1.0.0',
    'summary': 'Fix CORS errors and proxy external APIs through Odoo — no nginx changes required',
    'description': """
Odoo CORS & Proxy Manager
==========================

Two powerful tools in one module to connect external websites with your Odoo server.

**1. CORS Headers (Quick Fix)**
Automatically adds Cross-Origin Resource Sharing (CORS) headers to every
HTTP response — including proper handling of browser ``OPTIONS`` preflight requests.

**2. Server-Side Proxy (Recommended)**
Forward external API calls through Odoo — completely bypasses CORS restrictions.
No browser security issues, no API key exposure.

Why you need this
-----------------
If you embed Odoo API calls (REST / JSON-RPC / custom controllers) inside a
website hosted on a **different domain**, the browser blocks the requests with:

    Access to fetch at 'https://your-odoo.com/api/...' from origin
    'https://your-website.com' has been blocked by CORS policy …

This module **eliminates that error instantly** — no nginx config, no reverse
proxy changes, no Odoo source-code patches required.

Works on
--------
- Odoo.sh  ✅
- Self-hosted / Docker  ✅
- Odoo SaaS (odoo.com)  ❌  (SaaS does not allow custom module installation or server-side patching)

What it does
------------
1. Monkey-patches ``Root.dispatch()`` to inject CORS headers on every response.
2. Registers an ``OPTIONS`` catch-all controller so preflight requests return
   ``200 OK`` with the correct ``Access-Control-*`` headers.
3. Universal proxy route ``/proxy/<path>`` forwards requests to configured upstream servers.
4. Configurable via UI — manage allowed origins and proxy servers from
   ``CORS & Proxy Manager → CORS Settings / Proxy Servers``.

Compatible with Odoo 18 (see also version 19.0.x for Odoo 19).
    """,
    'category': 'Website/Technical',
    'author': 'Dot BD Solutions Limited',
    'website': 'https://www.dotbdsolutions.com',
    'license': 'OPL-1',
    'depends': ['base', 'web'],
    'data': [
        'security/ir.model.access.csv',
        'data/cors_default_data.xml',
        'views/cors_config_views.xml',
    ],
    'images': [
        'static/description/banner.png',
    ],
    'demo': [],
    'installable': True,
    'application': True,
    'auto_install': False,
    'price': 2.49,
    'currency': 'USD',
}
