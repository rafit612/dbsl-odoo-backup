# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2026-TODAY Dot BD Solutions Limited.
#    Author: Rafiur Rahman Rafit

################################################################################
{
    'name': 'eLearning External Video (HLS/MP4/Bunny Stream with DRM) with Watermark',
    'version': '19.0.3.0.0',
    'summary': 'Self-host your eLearning videos. Adaptive quality, '
               'floating per-user watermark (email + date + IP), full Bunny '
               'Stream management (upload/browse/delete/analytics), and an '
               'adblock-safe Odoo proxy fallback.',
    'description': """
eLearning External Video (HLS/MP4/Bunny Stream) with Watermark
================================================================

Stop sending your students to YouTube or Vimeo. Stream your video lessons
directly from your own server - or from Bunny Stream with DRM and CDN
support, managed entirely from inside Odoo - inside Odoo eLearning.

Key Features
------------
* Plug any HLS playlist or direct MP4 URL from your own file server
* Full Bunny Stream integration: upload videos to Bunny straight from a
  slide, browse/search your library with thumbnails and view counts,
  create collections on the fly, refresh status/duration/analytics, and
  delete videos - all without leaving Odoo
* Per-course default Bunny library/collection, with a global fallback
* Auto-signed Bunny iframe URLs when Bunny token authentication is enabled
* Optional webhook: a lesson's status updates itself the instant Bunny
  finishes encoding, with every call recorded in a Webhook Logs screen
* Adaptive bitrate streaming - the player auto-picks the best quality
  for each student's connection
* Floating per-user watermark (email + date + IP) for logged-in viewers,
  drifts to a random position every few seconds
* Modern player with playback speed and quality picker
* Optional 'Stream via Odoo' fallback for students with adblockers or
  strict corporate networks
* Right-click, download button, and Picture-in-Picture disabled
* Auto-completes lessons at 90 percent playback - same as the YouTube
  integration
* Compatible with Odoo 19 Community and Enterprise
""",
    'category': 'Website/eLearning',
    'sequence': 10,
    'author': 'Dot BD Solutions Limited',
    'company': 'Dot BD Solutions Limited',
    'maintainer': 'Rafiur Rahman Rafit',
    'website': 'https://dotbdsolutions.com',
    'support': 'info@dotbdsolutions.com',
    'depends': ['website_slides'],
    'data': [
        'security/ir.model.access.csv',
        'views/res_config_settings_views.xml',
        'views/slide_slide_views.xml',
        'views/slide_channel_views.xml',
        'views/bunny_video_views.xml',
        'views/bunny_webhook_log_views.xml',
        'views/local_video_views.xml',
        'wizard/bunny_video_upload_wizard_views.xml',
        'wizard/local_video_upload_wizard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'website_slides_external_video/static/src/js/local_video_upload.js',
            'website_slides_external_video/static/src/xml/local_video_upload.xml',
        ],
        'web.assets_frontend': [
            'website_slides_external_video/static/lib/hls.min.js',
            'website_slides_external_video/static/lib/plyr.min.js',
            'website_slides_external_video/static/lib/plyr.css',
            'website_slides_external_video/static/lib/playerjs.min.js',
            'website_slides_external_video/static/src/js/external_video_player.js',
            'website_slides_external_video/static/src/scss/external_video_player.scss',
        ],
    },
    'images': [
        'static/description/banner.png',
        'static/description/icon.png',
        'static/description/dotbd_solutions_logo.png',
        'static/description/screenshot_admin.png',
        'static/description/screenshot_player.png',
    ],
    'price': 119.99,
    'currency': 'USD',
    'license': 'OPL-1',
    'installable': True,
    'auto_install': False,
    'application': False,
}
