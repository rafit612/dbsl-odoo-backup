# -*- coding: utf-8 -*-
"""Post-migration for 19.0.2.1.7 (critical fix: Settings page RPC_ERROR).

`default_agency_partner_id` on res.config.settings crashed EVERY Settings >
Installment Management page load with:
    Exception: Field res.config.settings.default_agency_partner_id without
    attribute 'default_model'
res.config.settings treats any field name starting with `default_` as a
special "set a per-model default value" field (see
odoo/addons/base/models/res_config.py `_get_classified_fields`), completely
unrelated to `config_parameter=`. Renamed the field (and its config_parameter
key) to `unsettled_agency_partner_id`. Carry forward any value already saved
under the old key so nobody who configured it loses their setting.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    ICP = env['ir.config_parameter'].sudo()
    old_value = ICP.get_param('installment_management.default_agency_partner_id')
    if old_value:
        ICP.set_param('installment_management.unsettled_agency_partner_id', old_value)
        ICP.search([
            ('key', '=', 'installment_management.default_agency_partner_id')
        ]).unlink()
        _logger.info(
            '19.0.2.1.7: carried forward Default Agency Partner (partner id %s) '
            'from the old config_parameter key to the new one.', old_value)
    else:
        _logger.info('19.0.2.1.7: no prior Default Agency Partner value to carry forward.')
