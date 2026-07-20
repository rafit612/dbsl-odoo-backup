# -*- coding: utf-8 -*-
{
    'name': 'Document Management',
    'summary': 'Collect, organize and share documents (Community Edition).',
    'description': """
Document Management for Odoo Community
======================================
Upload, organize and share your documents:
* Folders with unlimited hierarchy
* Tags with colors
* Favorites, archiving, locking
* Share documents publicly via secure link
* Chatter, activities and document requests
* Search panel navigation (folders / tags)
* Drag-and-drop upload on the Documents kanban
* One-click upload, folder, link, request and spreadsheet creation
* Full-screen in-app preview for PDFs, images, video/audio, text, CSV and Excel/ODS files
* Spreadsheet-style preview with toolbar, row/column headers and sheet tabs
* Smart URL preview for YouTube links and iframe-safe websites
* Office preview extraction for DOCX/PPTX/ODT files where possible
    """,
    'category': 'Productivity/Documents',
    'version': '19.0.3.1.0',
    'author': 'Rafiur Rahman Rafit',
    'license': 'LGPL-3',
    'application': True,
    'sequence': 80,
    'depends': ['base', 'mail', 'portal', 'attachment_indexation'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'data/document_data.xml',
        'data/document_folder_data.xml',
        'views/document_tag_views.xml',
        'views/document_folder_views.xml',
        'views/document_document_views.xml',
        'views/document_share_templates.xml',
        'views/document_centralize_rule_views.xml',
        'views/res_config_settings_views.xml',
        'views/document_menus.xml',
        'wizard/document_operation_wizard_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'document_management/static/src/scss/document_management.scss',
            'document_management/static/src/js/document_preview.js',
            'document_management/static/src/views/document_kanban.js',
            'document_management/static/src/views/document_kanban.xml',
        ],
    },
    'installable': True,
}
