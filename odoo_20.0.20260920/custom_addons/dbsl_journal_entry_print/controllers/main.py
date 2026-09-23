# -*- coding: utf-8 -*-
from odoo import http
from odoo.http import request


class JournalEntryPrintPreview(http.Controller):

    @http.route(
        '/dbsl_journal_entry_print/preview/<string:ids>',
        type='http',
        auth='user',
        methods=['GET'],
    )
    def print_preview(self, ids, **kwargs):
        """Render the journal entry report HTML and inject window.print()
        so the browser print dialog opens automatically."""

        record_ids = [int(i) for i in ids.split(',') if i.strip().isdigit()]
        html, _mime = request.env['ir.actions.report']._render_qweb_html(
            'dbsl_journal_entry_print.report_journal_entry',
            record_ids,
        )

        # Inject the auto-print script just before </body>
        auto_print = (
            b'<script>'
            b'window.onload = function() { window.print(); };'
            b'</script>'
        )
        html = html.replace(b'</body>', auto_print + b'</body>', 1)

        return request.make_response(
            html,
            headers=[('Content-Type', 'text/html; charset=utf-8')],
        )
