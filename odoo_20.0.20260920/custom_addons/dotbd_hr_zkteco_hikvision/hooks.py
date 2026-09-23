# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#
################################################################################
import logging

from odoo.exceptions import UserError
from odoo.tools import convert_file

_logger = logging.getLogger(__name__)

MODULE = 'dotbd_hr_zkteco_hikvision'

# This module is the de-duplicated merge of dotbd_hr_zk_attendance_suite and
# dotbd_hr_hikvision_attendance_suite (see PLAN.md). It intentionally keeps
# the SAME _name for every de-duplicated model (dotbd.employee.salary,
# biometric.device.details, daily.attendance, etc.) as both standalone
# modules — Phase 1 of the merge is "copy one module's model file, repoint
# module-qualified strings," not a rename. That means this module collides
# on model names with BOTH standalone modules, for the same reason those two
# collide with each other: Odoo merges same-named model classes from
# different addons into one at registry-build time. Refuse to install
# alongside either standalone module, same as they refuse to install
# alongside each other.
_CONFLICTING_MODULES = [
    'dotbd_hr_zk_attendance_suite',
    'dotbd_hr_hikvision_attendance_suite',
]

# Payroll data files to load conditionally — mirrors both source modules.
# Payroll data files to load conditionally.
#
# NOTE: views/hr_payslip_views.xml used to be listed here. It added an
# invisible <field name="late_check_in_ids"/> to the hr.payslip form, but no
# model in this addon ever defines that field on hr.payslip (the hr.payslip
# integration is done at runtime through payslip INPUT LINES, see
# dotbd_payslip._sync_to_hr_payroll). On databases with hr_payroll_community
# the form therefore crashed with
#   "hr.payslip"."late_check_in_ids" field is undefined
# The file is gone; migration 19.0.1.2.4 removes the stale view from
# databases where the old hook already installed it.
_PAYROLL_DATA_FILES = [
    'data/salary_rule_data.xml',
]


def post_init_hook(env):
    """Load payroll integration data files only if hr_payroll_community is installed."""
    payroll_installed = env['ir.module.module'].sudo().search([
        ('name', '=', 'hr_payroll_community'),
        ('state', '=', 'installed'),
    ], limit=1)

    if not payroll_installed:
        _logger.info("hr_payroll_community not installed - skipping payroll integration data.")
        return

    _logger.info("hr_payroll_community is installed - loading payroll integration data...")
    for filename in _PAYROLL_DATA_FILES:
        # Each file gets its own SAVEPOINT. Without one, a file that fails
        # half-way (e.g. a view that does not validate) leaves the rows it
        # already INSERTed on the cursor behind — the except below hides the
        # error, but the partial records survive the commit. That is how the
        # broken hr.payslip view used to end up in databases with no xml id
        # at all. See migration 19.0.1.2.4.
        try:
            with env.cr.savepoint():
                convert_file(env, MODULE, filename, idref={}, mode='init', noupdate=True)
            _logger.info("Loaded payroll data file: %s", filename)
        except Exception as e:
            _logger.warning("Could not load payroll data file %s: %s", filename, e)


def _check_no_conflicting_module(env):
    """Refuse to install alongside either standalone source module.

    See the _CONFLICTING_MODULES comment above — this module still shares
    model names with both, so co-installing any pair of these three modules
    would silently corrupt shared tables.
    """
    other = env['ir.module.module'].sudo().search([
        ('name', 'in', _CONFLICTING_MODULES),
        ('state', 'in', ('installed', 'to install', 'to upgrade')),
    ], limit=1)
    if other:
        raise UserError(
            "Cannot install '%s' alongside '%s'.\n\n"
            "This module is the combined ZKTeco + Hikvision suite and still "
            "shares its internal model names (biometric.device.details, the "
            "payroll engine, roster, anomaly detection, etc.) with both "
            "standalone modules it was built from. Odoo merges same-named "
            "models from different modules into one shared table, so "
            "running this alongside either standalone module would "
            "silently mix code and corrupt data — not a supported "
            "configuration.\n\n"
            "Uninstall the standalone module(s) before installing this one, "
            "or keep this deployment on the standalone module if you only "
            "need one vendor."
            % (MODULE, other.name)
        )


def pre_init_hook(env):
    """Pre-init hook: refuse conflicting co-install.

    NOTE (resolved 2026-08-21, Phase 8 completion pass): both source modules
    additionally bootstrap a raw ir_model/ir_model_data row for
    biometric.device.log here, working around a load-order problem where
    their ir.model.access.csv needed model_biometric_device_log to resolve
    before the model was registered. This module does **not** need that, and
    deliberately does not copy it: biometric_device_log.py is imported from
    models/__init__.py in the normal way, and fresh -i installs on scratch
    DBs pass with the ACL rows resolving without any SQL bootstrap. Adding
    the workaround back would mean hand-writing ir_model rows that Odoo is
    already writing correctly — re-check with a fresh install, not by
    assumption, if that ever appears to regress.
    """
    _check_no_conflicting_module(env)
    _logger.info("Running pre_init_hook for %s...", MODULE)
