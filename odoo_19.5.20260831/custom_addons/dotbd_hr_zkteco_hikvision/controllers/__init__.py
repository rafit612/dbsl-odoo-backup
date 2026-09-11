# Phase 6 — controller merge, see TODO.md.

# Shared routes (true collisions between both source modules — merged into
# single vendor-agnostic implementations, module-qualified strings repointed,
# raw zk_machine_attendance/hikvision_machine_attendance table reads switched
# to the daily_attendance UNION view).
from . import attendance_main_dashboard
from . import payroll_dashboard
from . import attendance_anomaly_dashboard

# Vendor-only routes (no collision — different URL prefixes entirely).
# adms_controller: /iclock/*, /db/<db>/iclock/* (ZKTeco ADMS push).
# hikvision_event_controller: /hikvision/event* (Hikvision push).
from . import adms_controller
from . import hikvision_event_controller

# Phase 7 — device/attendance map, merged into one controller under new
# vendor-neutral routes (/biometric/device/map, /biometric/attendance/map)
# now that Leaflet is vendored into this module too (static/src/lib/leaflet).
from . import device_map
