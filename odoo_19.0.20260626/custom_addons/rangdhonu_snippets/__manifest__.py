# -*- coding: utf-8 -*-
{
    "name": "Rongdhanu Website Snippets",
    "version": "19.0.1.0.0",
    "category": "Website/Website",
    "summary": "Editable website builder snippets for the Rongdhanu Builders design",
    "description": """
Rongdhanu Website Snippets
==========================

Turns the Rongdhanu site design into proper website builder blocks. Every
section that used to live inside a single "Embed Code" snippet is now its own
snippet: drag it anywhere, edit its text inline, and swap its images from the
builder.

The blocks appear under the **Rongdhanu** category of the snippet panel.
""",
    "author": "DBSL",
    "license": "LGPL-3",
    "depends": ["website"],
    "data": [
        "views/layout.xml",
        "views/snippets/s_rdb_hero.xml",
        "views/snippets/s_rdb_ticker.xml",
        "views/snippets/s_rdb_stats.xml",
        "views/snippets/s_rdb_about.xml",
        "views/snippets/s_rdb_why.xml",
        "views/snippets/s_rdb_feature.xml",
        "views/snippets/s_rdb_projects.xml",
        "views/snippets/s_rdb_film.xml",
        "views/snippets/s_rdb_process.xml",
        "views/snippets/s_rdb_affiliations.xml",
        "views/snippets/s_rdb_testimonials.xml",
        "views/snippets/s_rdb_cta.xml",
        "views/snippets/s_rdb_map.xml",
        "views/snippets/s_rdb_contact.xml",
        "views/snippets/s_rdb_about_hero.xml",
        "views/snippets/s_rdb_overview.xml",
        "views/snippets/s_rdb_mission.xml",
        "views/snippets/s_rdb_leadership.xml",
        "views/snippets/s_rdb_property_hero.xml",
        "views/snippets/s_rdb_property_listing.xml",
        "views/snippets/s_rdb_video_band.xml",
        "views/snippets/s_rdb_property_cta.xml",
        # must come last: it references every template above
        "views/snippets/snippets.xml",
    ],
    "assets": {
        "web.assets_frontend": [
            "rangdhonu_snippets/static/src/css/rdb_home.css",
            "rangdhonu_snippets/static/src/css/rdb_about.css",
            "rangdhonu_snippets/static/src/css/rdb_properties.css",
            "rangdhonu_snippets/static/src/css/rdb_pages.css",
            "rangdhonu_snippets/static/src/js/rdb_common.js",
            "rangdhonu_snippets/static/src/js/rdb_chrome.js",
            "rangdhonu_snippets/static/src/js/rdb_projects.js",
            "rangdhonu_snippets/static/src/js/rdb_map.js",
            "rangdhonu_snippets/static/src/js/rdb_property_listing.js",
        ],
    },
    "installable": True,
    "application": False,
}
