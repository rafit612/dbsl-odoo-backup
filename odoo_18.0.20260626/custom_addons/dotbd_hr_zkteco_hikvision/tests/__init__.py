# -*- coding: utf-8 -*-
from . import test_hikvision_isapi
from . import test_device_isapi
from . import test_attendance_backfill
from . import test_event_push
from . import test_enrollment

# Phase 8 completion pass — the tests that only make sense in the merged
# module: vendor defaults, vendor dispatch, the cross-vendor guards, the
# per-vendor enrolment actions, and the daily.attendance UNION where both
# vendors deliberately meet.
from . import test_vendor_dispatch
