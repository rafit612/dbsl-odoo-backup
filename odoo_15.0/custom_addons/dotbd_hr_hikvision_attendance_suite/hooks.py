# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#
################################################################################
import logging
from odoo import api, SUPERUSER_ID
from odoo.exceptions import UserError
from odoo.tools import convert_file

_logger = logging.getLogger(__name__)

MODULE = 'dotbd_hr_hikvision_attendance_suite'

# This module was forked from dotbd_hr_zk_attendance_suite. Only the models
# explicitly named after ZK (zk.machine.attendance -> hikvision.machine.
# attendance, zk.import.users.wizard -> hikvision.import.users.wizard) were
# renamed during the fork — every other model kept its original _name
# (biometric.device.details, biometric.device.log, daily.attendance, the
# entire dotbd.* payroll engine, and more). Odoo merges Python model classes
# across addons that share the same _name into one combined class/table, so
# installing both modules in the same database would silently splice ZK code
# and Hikvision code onto the same tables — whichever module's method loads
# last silently wins on any same-named method (action_test_connection, etc.).
# A full model rename is the correct long-term fix; until that lands, refuse
# to install alongside the sibling module rather than corrupt data silently.
_CONFLICTING_MODULE = 'dotbd_hr_zk_attendance_suite'

# Payroll data files to load conditionally
_PAYROLL_DATA_FILES = [
    'data/salary_rule_data.xml',
    'views/hr_payslip_views.xml',
]


def _as_env(*args):
    """Normalize hook args: Odoo 15/16 pass (cr,) or (cr, registry), Odoo 17+ pass (env)."""
    first = args[0]
    if isinstance(first, api.Environment):
        return first
    return api.Environment(first, SUPERUSER_ID, {})


def post_init_hook(*args):
    """Post-init hook: load payroll data files if hr_payroll_community is installed."""
    env = _as_env(*args)
    payroll_installed = env['ir.module.module'].sudo().search([
        ('name', '=', 'hr_payroll_community'),
        ('state', '=', 'installed'),
    ], limit=1)

    if payroll_installed:
        _logger.info("hr_payroll_community is installed - loading payroll integration data...")
        for filename in _PAYROLL_DATA_FILES:
            try:
                # Odoo 15/16: convert_file(cr, module, ...) — Odoo 17+: convert_file(env, module, ...)
                try:
                    convert_file(
                        env.cr, MODULE, filename,
                        idref={}, mode='init', noupdate=True,
                    )
                except (TypeError, AttributeError):
                    convert_file(
                        env, MODULE, filename,
                        idref={}, mode='init', noupdate=True,
                    )
                _logger.info("Loaded payroll data file: %s", filename)
            except Exception as e:
                _logger.warning("Could not load payroll data file %s: %s", filename, e)
    else:
        _logger.info("hr_payroll_community not installed - skipping payroll integration data.")


def _check_no_conflicting_module(env):
    """Refuse to install if the sibling ZK-fork module is present.

    Both modules still share the vast majority of their model names (see the
    comment on _CONFLICTING_MODULE above). Odoo merges same-named model
    classes from different addons into one at registry-build time, so having
    both installed would silently corrupt shared tables and let whichever
    module loads last override the other's methods. Raising here aborts the
    whole install transaction cleanly — nothing is left half-installed.
    """
    other = env['ir.module.module'].sudo().search([
        ('name', '=', _CONFLICTING_MODULE),
        ('state', 'in', ('installed', 'to install', 'to upgrade')),
    ], limit=1)
    if other:
        raise UserError(
            "Cannot install '%s' alongside '%s'.\n\n"
            "Both modules were built from the same codebase and still share "
            "most of their internal model names (biometric.device.details, "
            "the payroll engine, roster, anomaly detection, etc.). Odoo "
            "merges same-named models from different modules into one "
            "shared table, so running both at once would silently mix "
            "ZKTeco and Hikvision code on the same data — not a supported "
            "configuration.\n\n"
            "Use only one of the two suites in this database. If you "
            "need both ZKTeco and Hikvision hardware on one deployment, "
            "keep the devices on separate Odoo databases until a proper "
            "shared/de-forked release is available."
            % (MODULE, _CONFLICTING_MODULE)
        )


def pre_init_hook(*args):
    """
    Pre-init hook to ensure biometric.device.log model exists in ir_model before
    ir.model.access.csv is loaded (which references model_biometric_device_log).

    Uses safe SQL compatible with Odoo 17/18/19 by detecting the ir_model.name
    column type (JSONB in Odoo 17+ vs VARCHAR in older versions).
    """
    env = _as_env(*args)
    _check_no_conflicting_module(env)
    _logger.info("Running pre_init_hook for dotbd_hr_hikvision_attendance_suite...")
    cr = env.cr

    # Check if the model already exists in ir_model
    cr.execute("SELECT id FROM ir_model WHERE model = 'biometric.device.log'")
    row = cr.fetchone()
    if row:
        model_id = row[0]
        _logger.info("biometric.device.log model entry already exists (id=%s).", model_id)
    else:
        _logger.info("Creating biometric.device.log model entry...")
        try:
            # Detect whether ir_model.name is JSONB (Odoo 17+) or VARCHAR (Odoo 16-)
            cr.execute(
                "SELECT data_type FROM information_schema.columns "
                "WHERE table_name = 'ir_model' AND column_name = 'name'"
            )
            name_col_type = (cr.fetchone() or ['varchar'])[0].lower()

            if name_col_type == 'jsonb':
                name_value = '{"en_US": "Biometric Device Operation Log"}'
            else:
                name_value = 'Biometric Device Operation Log'

            cr.execute(
                """
                INSERT INTO ir_model (model, name, state, transient, "order")
                VALUES ('biometric.device.log', %s, 'base', False, 'id')
                RETURNING id
                """,
                (name_value,)
            )
            model_id = cr.fetchone()[0]

            # Register the external ID so the ACL CSV can resolve 'model_biometric_device_log'
            cr.execute(
                """
                INSERT INTO ir_model_data (module, name, model, res_id, noupdate)
                VALUES ('dotbd_hr_hikvision_attendance_suite', 'model_biometric_device_log',
                        'ir.model', %s, True)
                ON CONFLICT (module, name) DO NOTHING
                """,
                (model_id,)
            )
            _logger.info(
                "Created biometric.device.log model entry (id=%s).", model_id
            )
        except Exception as e:
            _logger.warning("Could not create biometric.device.log model entry: %s", e)
