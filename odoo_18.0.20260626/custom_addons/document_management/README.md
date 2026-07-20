# Document Management for Odoo 19 Community

Clean Community implementation inspired by the user experience of Odoo Documents, without copying Enterprise/OEEL source code.

## Added in 19.0.2.0.0

- Drag-and-drop upload on the Documents kanban view.
- Drop files on a folder card to upload directly into that folder.
- Right-side preview panel from kanban cards.
- Full preview window from list/form views.
- Preview support for images, PDFs, text files, CSV, audio and video.
- Spreadsheet/office file support with safe fallback: XLS/XLSX/ODS/DOCX/PPTX are stored, tagged, shared and downloaded; CSV previews in browser.
- Metadata panel: owner, folder, contact, modified date, tags and share status.
- Backend routes for upload and preview are implemented inside this module.

## Existing features

- Files, URL links and folders.
- Folder hierarchy.
- Tags with colors.
- Favorites, locks, archive, chatter and activities.
- Public secure share links with optional expiry.
- Version history when replacing files.
- Multi-company rules and user/administrator groups.

## Notes

- This module does not include Enterprise-only spreadsheet editing, Sign integration, OCR or AI document extraction.
- Browser preview availability depends on the browser. PDF/image/text/media works directly; Office files usually need download or an external viewer.


## External Python dependencies

The module can store/download all files without extra packages. Browser-native previews do not need extra Python packages:

- Images: handled by the browser
- PDF: handled by the browser PDF viewer
- Audio/video: handled by the browser media player
- Text/CSV: handled by the module itself

For better spreadsheet and Office previews, install the optional dependencies:

```bash
cd /home/odoo-dbsl/Downloads/odoo/odoo_19.0.20260626
venv/bin/pip install -r custom_addons/document_management/requirements.txt
```

Preview helpers:

- `openpyxl`: XLSX preview
- `xlrd`: old XLS preview
- `odfpy`: ODS/ODT/ODP compatibility helper
- `python-docx`: DOCX text preview
- `python-pptx`: PPTX text preview

Old binary Microsoft formats like `.doc` and `.ppt` are safely stored and downloadable. Full browser preview for those legacy formats normally requires a converter such as LibreOffice, so this Community module keeps them as download/open-locally files by default.


## 19.0.3.0.2

- Fixed early asset-loading crash when Odoo loads backend JS before `document.body` is available.
