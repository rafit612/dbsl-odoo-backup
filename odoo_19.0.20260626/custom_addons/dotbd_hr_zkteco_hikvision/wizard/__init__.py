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

# Phase 8 completion pass (2026-08-21) — the six vendor-specific wizards that
# already-ported code referenced but no earlier phase had brought in.
#
# ZKTeco (fingerprint template store, referenced by
# biometric_device_details.py's action_download_templates /
# action_upload_templates / action_bulk_upload_templates — without these the
# buttons Phase 5 put on the device form raised KeyError at click time):
#   biometric_template_wizard : single-device JSON template upload
#   bulk_template_wizard      : multi-device JSON template upload
#   adms_template_wizard      : DB <-> JSON export/import + ADMS queue sync
# All three got a domain=[('vendor','=','zk')] on their device picker plus, on
# bulk_template_wizard, a real @api.constrains — a Many2one/Many2many domain
# is UI-only in Odoo (Phase 4's finding), and a Hikvision device has no
# fingerprint template store to write into.
#
# Hikvision (ISAPI, referenced by hr_employee.py's enrollment actions and the
# device form's push buttons):
#   hikvision_card_enroll_wizard : attach a card number to an employeeNo
#   hikvision_face_upload_wizard : preview-then-send an employee photo as a
#                                  face template
#   hikvision_push_config_wizard : review/apply HTTP Host Notification setup
# Each got ('vendor','=','hikvision') on its device picker, and the push
# config wizard a matching @api.constrains.
from . import biometric_template_wizard
from . import bulk_template_wizard
from . import adms_template_wizard
from . import hikvision_card_enroll_wizard
from . import hikvision_face_upload_wizard
from . import hikvision_push_config_wizard
