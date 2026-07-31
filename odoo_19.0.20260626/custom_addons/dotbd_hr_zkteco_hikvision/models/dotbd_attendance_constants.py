# -*- coding: utf-8 -*-
################################################################################
#
#    Dot BD Solutions Limited
#    Copyright (C) 2025-TODAY Dot BD Solutions Limited.
#
################################################################################
"""Shared selection lists for raw punch records.

Extracted from what used to be duplicated verbatim at the top of both
source modules' zk_machine_attendance.py / hikvision_machine_attendance.py
(confirmed byte-identical). `daily_attendance.py`'s SQL view needs these
before either vendor's machine-attendance model exists in this module
(Phase 3), and both vendor models will import from here instead of
defining their own copy — see PLAN.md.
"""

# ==================== Verification Method Codes ====================
# All known verification method codes returned by biometric devices.
# Different device models (especially iFace series with palm/face) return
# different codes. We must handle ALL of them to avoid ValueError crashes.
ATTENDANCE_TYPE_SELECTION = [
    ('0', 'Password'),
    ('1', 'Finger'),
    ('2', 'Type_2'),
    ('3', 'Password'),
    ('4', 'Card'),
    ('5', 'Other'),
    ('6', 'Multi-Modal'),
    ('7', 'Palm'),
    ('8', 'Palm Vein'),
    ('9', 'Iris'),
    ('10', 'Voice'),
    ('15', 'Face'),
    ('20', 'Face + Finger'),
    ('21', 'Face + Password'),
    ('22', 'Finger + Password'),
    ('23', 'Face + Finger + Card'),
    ('24', 'Palm + Face'),
    ('25', 'Palm + Finger'),
    ('26', 'Palm + Face + Finger'),
    ('27', 'Card + Finger'),
    ('28', 'Card + Face'),
    ('100', 'Other Biometric'),
    ('200', 'Mixed Verification'),
    ('255', 'Duplicate'),
    ('other', 'Unknown Method'),
]

PUNCH_TYPE_SELECTION = [
    ('0', 'Check In'),
    ('1', 'Check Out'),
    ('2', 'Break Out'),
    ('3', 'Break In'),
    ('4', 'Overtime In'),
    ('5', 'Overtime Out'),
    ('255', 'Duplicate'),
    ('other', 'Unknown'),
]

_VALID_ATTENDANCE_TYPES = {code for code, _ in ATTENDANCE_TYPE_SELECTION}
_VALID_PUNCH_TYPES = {code for code, _ in PUNCH_TYPE_SELECTION}
