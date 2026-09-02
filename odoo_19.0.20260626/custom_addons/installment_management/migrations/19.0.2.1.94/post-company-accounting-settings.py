# -*- coding: utf-8 -*-
"""Copy the 19 system-wide accounting settings onto each company (v19.0.2.1.94).

Those settings — commission journal, commission expense account, employee
payable, royalty accounts, agency/administration accounts, the default agency
partner, the default investment product — used to live in `ir.config_parameter`,
which is system-wide. They now live on `res.company`, because every one of them
names a record a company owns.

`res.company._installment_config_record()` still falls back to the old parameter,
so the module keeps resolving the right records with or without this script.
What it would NOT do is show them: `res.config.settings` reads the company field,
so an administrator opening Settings after the upgrade would see nineteen blank
boxes and reasonably conclude the configuration had been lost. Worse, they might
re-pick a value, save, and never notice the two sources had diverged.

So this copies each parameter onto every company that can actually use the record
it names. A company that cannot (the account or journal belongs to someone else)
is left blank on purpose — that is the whole point of the release, and a blank
box is the honest signal that this company still needs configuring.

Idempotent: a company field that is already set is never overwritten, so an
administrator's own choice always wins over the legacy value.
"""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return

    from odoo import api, SUPERUSER_ID
    env = api.Environment(cr, SUPERUSER_ID, {})

    from odoo.addons.installment_management.models.res_company import (
        COMPANY_SETTING_FIELDS,
    )

    # model per key, so the id can be browsed as the right thing
    def model_for(field_name):
        field = env['res.company']._fields.get(field_name)
        return field.comodel_name if field else None

    ICP = env['ir.config_parameter'].sudo()
    companies = env['res.company'].sudo().search([])
    copied = skipped_foreign = skipped_set = 0

    for key, field_name in COMPANY_SETTING_FIELDS.items():
        comodel = model_for(field_name)
        if not comodel:
            _logger.warning('v2.1.94: no res.company field %s, skipping %s',
                            field_name, key)
            continue
        raw = ICP.get_param(key)
        if not raw:
            continue
        try:
            record = env[comodel].sudo().browse(int(raw)).exists()
        except (TypeError, ValueError):
            continue
        if not record:
            continue
        for company in companies:
            if company[field_name]:
                skipped_set += 1
                continue
            if not company._belongs_to_company(record):
                # Another company's account/journal. Leaving it blank is the
                # correct outcome, not a failure to migrate.
                skipped_foreign += 1
                continue
            company.sudo()[field_name] = record.id
            copied += 1

    _logger.info(
        'v2.1.94 accounting settings: %s copied onto companies, %s left blank '
        '(record belongs to another company), %s already set by an administrator',
        copied, skipped_foreign, skipped_set)
