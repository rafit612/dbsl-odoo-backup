# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.1.10.

Backfill the new project-level unsettled routing and freeze the same values on
existing investments.  Before this version routing was read dynamically from
global settings, so the current global value is the only safe historical
source during upgrade.
"""

import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    env = api.Environment(cr, SUPERUSER_ID, {})
    ICP = env['ir.config_parameter'].sudo()

    destination = ICP.get_param(
        'installment_management.unsettled_amount_destination', 'company'
    )
    if destination not in ('company', 'agency'):
        destination = 'company'

    partner_value = ICP.get_param(
        'installment_management.unsettled_agency_partner_id'
    )
    try:
        partner = env['res.partner'].browse(int(partner_value)).exists() \
            if partner_value else False
    except (TypeError, ValueError):
        partner = False

    # An Agency destination without a partner could never post a valid
    # allocation. Repair that legacy-invalid state to the safe Company default.
    if destination == 'agency' and not partner:
        _logger.warning(
            '19.0.2.1.10: global unsettled destination was Agency without a '
            'valid partner; falling back to Company during migration.'
        )
        destination = 'company'
        ICP.set_param(
            'installment_management.unsettled_amount_destination', destination
        )

    routing_vals = {
        'unsettled_amount_destination': destination,
        'unsettled_agency_partner_id': partner.id
            if destination == 'agency' and partner else False,
    }

    projects = env['project.project'].with_context(active_test=False).search([])
    if projects:
        projects.write(routing_vals)

    investments = env['investment.record'].with_context(active_test=False).search([])
    if investments:
        investments.with_context(skip_investment_sync=True).write(routing_vals)

    _logger.info(
        '19.0.2.1.10: copied global unsettled routing (%s) to %s projects and '
        'froze it on %s existing investments.',
        destination, len(projects), len(investments),
    )
