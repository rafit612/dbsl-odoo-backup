# Populated phase by phase — see TODO.md.
from . import dotbd_review_report
from . import batch_pdf_generation_wizard
from . import dotbd_roster_generate

# Unblocked now that Phase 2 (biometric.device.details) exists — see
# models/__init__.py for the matching set of Phase-1-straggler imports.
from . import attendance_download_wizard

# Phase 4 — device-to-device transfer wizards, same-vendor-only (CLAUDE.md
# rule #4). Both depend on Phase 3 methods (device_connect/_get_device_password
# for ZK, _get_isapi/_record_isapi_result for Hikvision) and, for ZK, on
# adms.device.command + biometric.fp.template (Phase 3).
from . import biometric_transfer_wizard
from . import hikvision_biometric_transfer_wizard

# Phase 3/4 gap, closed 2026-08-01: action_import_employees_from_device (one
# of the Phase 3 dispatch-pair methods) creates records in these two wizards
# — they were never brought in during Phase 3/4, only referenced. No
# module-qualified strings, no cross-model dependency beyond
# biometric.device.details and hr.employee (both already in this module).
from . import zk_import_users_wizard
from . import hikvision_import_users_wizard
