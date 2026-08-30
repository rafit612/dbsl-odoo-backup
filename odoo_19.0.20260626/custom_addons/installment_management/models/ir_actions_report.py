# -*- coding: utf-8 -*-
"""Render large PDF print jobs in batches instead of one giant subprocess.

Printing many records at once hands wkhtmltopdf every document in a single
invocation. Each investment sheet carries a 20-row royalty schedule plus its
commission tables, so a few dozen of them is enough to push that one process
past Odoo's RLIMIT_AS and it dies with SIGSEGV — surfaced to the user as:

    Wkhtmltopdf failed (error code: -11). Memory limit too low or maximum
    file number of subprocess reached.

Raising the memory ceiling only moves the wall further away; the job still
grows with the number of records. Rendering in fixed-size batches and merging
the results keeps peak memory flat no matter how many records are selected.

IMPORTANT — not every report may be batched. A report that aggregates ALL the
selected records into ONE document (a grouped list with subtotals and a grand
total) would come back as several separate tables, each with its own totals, if
its records were split across batches. Those reports set
``batch_render_allowed = False`` and are always rendered whole.
"""

import logging

from odoo import api, fields, models
from odoo.tools.pdf import merge_pdf

_logger = logging.getLogger(__name__)

DEFAULT_BATCH_SIZE = 20


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    batch_render_allowed = fields.Boolean(
        string='Batch Large Print Jobs',
        default=True,
        help='When a print job covers more records than the configured batch '
             'size, render it in batches and merge the result, so memory use '
             'stays flat. Turn OFF for a report that combines every selected '
             'record into a single document (a grouped list with subtotals) — '
             'batching would split it into separate tables.',
    )

    @api.model
    def _pdf_batch_size(self):
        """0 or less disables batching entirely."""
        raw = self.env['ir.config_parameter'].sudo().get_param(
            'installment_management.pdf_batch_size', DEFAULT_BATCH_SIZE)
        try:
            return int(raw)
        except (TypeError, ValueError):
            return DEFAULT_BATCH_SIZE

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        if isinstance(res_ids, int):
            res_ids = [res_ids]

        batch_size = self._pdf_batch_size()
        report = self._get_report(report_ref)
        should_batch = (
            batch_size > 0
            and res_ids
            and len(res_ids) > batch_size
            and report
            and report.report_type == 'qweb-pdf'
            and report.batch_render_allowed
        )
        if not should_batch:
            return super()._render_qweb_pdf(report_ref, res_ids, data=data)

        ids = list(res_ids)
        chunks = [ids[i:i + batch_size] for i in range(0, len(ids), batch_size)]
        _logger.info('Rendering %s for %d record(s) in %d batch(es) of %d.',
                     report.report_name, len(ids), len(chunks), batch_size)

        parts = []
        for index, chunk in enumerate(chunks, start=1):
            # Each batch is its own wkhtmltopdf process, so peak memory is set
            # by the batch size rather than by how many records were selected.
            content, _content_type = super()._render_qweb_pdf(
                report_ref, chunk, data=data)
            if content:
                parts.append(content)
            _logger.info('  batch %d/%d done (%d record(s), %d KB)',
                         index, len(chunks), len(chunk), len(content or b'') // 1024)

        if not parts:
            return b'', 'pdf'
        if len(parts) == 1:
            return parts[0], 'pdf'
        return merge_pdf(parts), 'pdf'
