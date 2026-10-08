# -*- coding: utf-8 -*-
"""Fold the CRM link into dotbd_voip; retire the Helpdesk and SMS link addons."""
from odoo import SUPERUSER_ID, api


MERGED = ('dotbd_voip_crm',)
RETIRED = ('dotbd_voip_helpdesk', 'dotbd_voip_sms')


def migrate(cr, version):
    # The CRM link's records (lead call-queue fields, buttons) now belong to
    # dotbd_voip: move their xmlids so nothing is dropped and recreated.
    cr.execute("""
        UPDATE ir_model_data d SET module = 'dotbd_voip'
         WHERE d.module = ANY(%s)
           AND NOT EXISTS (SELECT 1 FROM ir_model_data o
                            WHERE o.module = 'dotbd_voip' AND o.name = d.name)
    """, (list(MERGED),))
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['ir.model.data']._module_data_uninstall(list(MERGED + RETIRED))
    cr.execute(
        "UPDATE ir_module_module SET state = 'uninstalled', latest_version = NULL "
        "WHERE name = ANY(%s)",
        (list(MERGED + RETIRED),),
    )
