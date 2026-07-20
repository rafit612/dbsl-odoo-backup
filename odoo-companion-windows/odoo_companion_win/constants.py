"""Shared constants for the Windows build.

Identical to the Linux build except that config/state live under %APPDATA%
(Windows) instead of the XDG directories.
"""
import os
from pathlib import Path

APP_ID = "com.dotbdsolutions.OdooCompanion"
APP_NAME = "Odoo Companion"
APP_VERSION = "2.22.0"
DESKTOP_ID = "odoo-companion"
ICON_NAME = "odoo-companion"

_APPDATA = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
CONFIG_DIR = _APPDATA / "OdooCompanion"
DATA_DIR = _APPDATA / "OdooCompanion"

CONFIG_FILE = CONFIG_DIR / "config.json"
STATE_FILE = DATA_DIR / "state.json"

NOTIFICATION_LOG_LIMIT = 30
SERVER_STATUS_INTERVAL_SECONDS = 10 * 60
DEFAULT_POLL_MINUTES = 1.0
DEFAULT_NOTIFICATION_POLL_SECONDS = 5
MIN_NOTIFICATION_POLL_SECONDS = 3
DEFAULT_TIMER_REMINDER_MINUTES = 10
DEFAULT_TIMER_IDLE_MINUTES = 10
DEFAULT_TIMER_IDLE_WARNING_SECONDS = 20
DEFAULT_ATTENDANCE_GRACE_MINUTES = 15
DEFAULT_LUNCH_REMINDER_MINUTES = 15

MUTE_LABELS = {
    "inbox": "Inbox (mentions, assignments, follower updates)",
    "channels": "Discuss chats and channels",
    "calls": "Discuss voice/video calls",
    "attendance": "No-check-in reminder",
    "crm": "Stale CRM lead reminder",
    "calendar": "Meeting-starting-soon reminder",
    "helpdesk": "Helpdesk SLA reminder",
    "expense": "Expense approval reminder",
    "attendanceEvents": "Employee check-in/check-out alerts",
    "serverStatus": "Server online/offline alerts",
    "timesheetReminder": "Task timer still-running reminder",
    "timesheetIdle": "Task timer idle/auto-stop alerts",
    "lunch": "Lunch vote reminders",
}

MODULE_MODELS = {
    "crm": "crm.lead",
    "sale": "sale.order",
    "helpdesk": "helpdesk.ticket",
    "calendar": "calendar.event",
    "stock": "stock.picking",
    "account": "account.move",
    "timesheet": "account.analytic.line",
    "approval": "approval.approver",
    "pos": "pos.session",
    "expense": "hr.expense",
    "project": "project.task",
    "hr": "hr.employee",
    "attendance": "hr.attendance",
    "leave": "hr.leave",
    "purchase": "purchase.order",
    "recruitment": "hr.applicant",
    "zkAttendance": "biometric.device.details",
}

MODULE_LABELS = {
    "crm": "CRM",
    "sale": "Sales",
    "helpdesk": "Helpdesk",
    "calendar": "Calendar",
    "stock": "Inventory",
    "account": "Accounting",
    "timesheet": "Timesheets",
    "approval": "Approvals",
    "pos": "Point of Sale",
    "expense": "Expenses",
    "project": "Project",
    "hr": "HR",
    "attendance": "Attendance",
    "leave": "Time Off",
    "purchase": "Purchase",
    "recruitment": "Recruitment",
    "zkAttendance": "ZK Attendance Suite",
}

UNSAFE_MODELS = {"attendance.summary.analysis"}

DEFAULT_CONFIG = {
    "odoo_url": "",
    "db": "",
    "login": "",
    "poll_minutes": DEFAULT_POLL_MINUTES,
    "notification_poll_seconds": DEFAULT_NOTIFICATION_POLL_SECONDS,
    "timer_reminder_minutes": DEFAULT_TIMER_REMINDER_MINUTES,
    "timer_idle_minutes": DEFAULT_TIMER_IDLE_MINUTES,
    "timer_idle_warning_seconds": DEFAULT_TIMER_IDLE_WARNING_SECONDS,
    "timer_idle_auto_stop": True,
    "attendance_grace_minutes": DEFAULT_ATTENDANCE_GRACE_MINUTES,
    "lunch_vote_reminder_minutes": DEFAULT_LUNCH_REMINDER_MINUTES,
    "mute": {key: False for key in MUTE_LABELS},
    "uid": None,
    "partner_id": None,
    "employee_id": None,
    "odoo_version": None,
    "module_access": {},
    "autostart_enabled": True,
    "floating_widget_enabled": True,
}

DEFAULT_STATE = {
    "last_message_id": 0,
    "inbox_baseline_done": False,
    "last_channel_message_id": 0,
    "channel_baseline_done": False,
    "active_call_channels": [],
    "notification_log": [],
    "server_status": None,
    "server_status_checked_at": None,
    "attendance_reminder_date": None,
    "attendance_reminder_at": None,
    "stale_lead_reminders": {},
    "reminded_meeting_ids": [],
    "helpdesk_sla_reminders": {},
    "last_attendance_poll_at": None,
    "notified_attendance_ids": [],
    "active_timer": None,
    "last_error": None,
    "last_poll_at": None,
    "last_notification_poll_at": None,
    "attendance_self": None,
    "floating_widget_pos": None,
    "last_service_seen_at": None,
    "timer_stop_pending": None,
    "lunch_close_reminded_date": None,
    "lunch_workend_reminded_date": None,
}
