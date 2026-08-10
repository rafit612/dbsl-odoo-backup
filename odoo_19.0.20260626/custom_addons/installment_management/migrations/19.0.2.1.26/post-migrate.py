# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.1.26: freeze the 6 default hr.job records
against future data resyncs.

Real incident (2026-08-09, production): ``data/investment_data.xml`` had
``noupdate="0"`` covering its 6 default designations (Chairman, Managing
Director, Executive Director, Deputy Director, Assistant Director, Marketing
Manager) with hardcoded ``hierarchy_level`` values 1-6. Every module upgrade
re-applied those exact hardcoded levels — including on a production database
where the admin had already used "Renumber Hierarchy Levels" to fix
duplicate levels between these 6 defaults and their own additional custom
designations (Company, Board Director, Director, Joint Director). A routine
upgrade silently reset the 6 defaults back to 1-6, recreating the exact
collisions the renumbering had fixed, with no error and no warning.

The XML file itself now marks these 6 records ``noupdate="1"`` going
forward, but that attribute only takes effect the moment a record is FIRST
created — it does not retroactively change the ``noupdate`` flag already
stored on ``ir_model_data`` for a database where the module was installed
before this fix shipped. This migration flips that stored flag explicitly,
once, for every database upgrading through this version, so these 6 jobs
are never silently overwritten again on any future upgrade.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

FROZEN_XML_IDS = [
    'job_chairman', 'job_md', 'job_ed', 'job_dd', 'job_ad', 'job_mm',
]


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})

    imd = env['ir.model.data'].sudo().search([
        ('module', '=', 'installment_management'),
        ('name', 'in', FROZEN_XML_IDS),
        ('noupdate', '=', False),
    ])
    if imd:
        imd.write({'noupdate': True})
        _logger.info(
            '19.0.2.1.26: froze %d default hr.job record(s) (%s) against future data '
            'resyncs — their hierarchy_level (and other fields) will never be silently '
            'reset by a module upgrade again.',
            len(imd), ', '.join(imd.mapped('name')),
        )
    else:
        _logger.info('19.0.2.1.26: no unfrozen default hr.job records found — nothing to do.')
