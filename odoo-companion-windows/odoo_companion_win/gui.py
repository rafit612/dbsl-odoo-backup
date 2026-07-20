"""PySide6 GUI for the Windows build. Mirrors the Linux app's pages and reuses
all of features.py for data and actions."""
import sys
import time
from datetime import datetime, timezone

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QPushButton, QScrollArea, QSpinBox,
    QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .charts import chart_card
from .client import OdooClient
from .constants import (
    APP_NAME, APP_VERSION, DEFAULT_ATTENDANCE_GRACE_MINUTES, DEFAULT_LUNCH_REMINDER_MINUTES,
    DEFAULT_NOTIFICATION_POLL_SECONDS, DEFAULT_TIMER_IDLE_MINUTES, DEFAULT_TIMER_REMINDER_MINUTES, MIN_NOTIFICATION_POLL_SECONDS,
    MODULE_LABELS, MUTE_LABELS,
)
from .features import (
    FeatureRunner, check_server_status, elapsed_hours, format_clock, notification_target_url, open_target,
)
from .helpers import (
    PAGE_MODULE, aggregate, fmt_date, fmt_dt, fmt_hours, fmt_money, m2o_id, m2o_name, module_page_specs,
)
from .platform_win import is_autostart_enabled, set_autostart_enabled
from .secret_store import lookup_secret, store_secret
from .storage import config_store, reset_cached_identity, state_store

try:
    from .idle import get_user_idle_seconds
except Exception:
    def get_user_idle_seconds():
        return None


# ---- async helper: run a blocking call off the GUI thread, callback on GUI thread ----
class _TaskSignals(QObject):
    done = Signal(object, object)


class _Task(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.signals = _TaskSignals()

    def run(self):
        try:
            self.signals.done.emit(self.fn(), None)
        except Exception as exc:  # noqa: BLE001
            self.signals.done.emit(None, exc)


_PENDING_TASKS = set()


def run_async(fn, callback):
    task = _Task(fn)
    task.setAutoDelete(False)  # keep the C++ object alive until the signal fires
    _PENDING_TASKS.add(task)

    def wrapper(result, error):
        _PENDING_TASKS.discard(task)
        callback(result, error)

    task.signals.done.connect(wrapper)
    QThreadPool.globalInstance().start(task)


def open_record(model, res_id):
    url = config_store.read().get("odoo_url")
    if url and model and res_id:
        open_target({"kind": "record", "model": model, "res_id": res_id, "odoo_url": url})


def open_app_path(path):
    url = config_store.read().get("odoo_url")
    if url:
        open_target({"kind": "url", "url": f"{url}/odoo/{path}"})


def _sort_value(text):
    s = str(text if text is not None else "").strip()
    if s in ("", "-"):
        return (3, "")
    cleaned = s.replace(",", "").replace("d", "").replace(":", "").replace("⏱", "").strip()
    try:
        return (1, float(cleaned))
    except ValueError:
        return (2, s.lower())


def _clip(text, limit):
    text = str(text or "").strip()
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)].rstrip() + "…"


class _Item(QTableWidgetItem):
    def __lt__(self, other):
        return _sort_value(self.text()) < _sort_value(other.text())


def _clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        if widget:
            widget.deleteLater()
        elif item.layout():
            _clear_layout(item.layout())


def build_table(columns, rows):
    table = QTableWidget(len(rows), len(columns))
    table.setHorizontalHeaderLabels(columns)
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setAlternatingRowColors(True)
    table.setSortingEnabled(False)
    colors = {"error": QColor(200, 40, 40), "success": QColor(30, 150, 60), "warning": QColor(200, 130, 0)}
    for r, (cells, model, res_id) in enumerate(rows):
        for c in range(len(columns)):
            cell = cells[c] if c < len(cells) else ""
            text, css = (cell if isinstance(cell, tuple) else (cell, None))
            item = _Item("" if text is None else str(text))
            if css in colors:
                item.setForeground(colors[css])
            if c == 0:
                item.setData(Qt.UserRole, (model, res_id))
            table.setItem(r, c, item)
    table.setSortingEnabled(True)
    table.resizeColumnsToContents()
    table.horizontalHeader().setStretchLastSection(True)

    def on_double(row, _col):
        first = table.item(row, 0)
        if first:
            target = first.data(Qt.UserRole)
            if target and target[0] and target[1]:
                open_record(target[0], target[1])

    table.cellDoubleClicked.connect(on_double)
    table.setToolTip("Double-click a row to open it in Odoo")
    return table


def card(widget_or_layout):
    frame = QFrame()
    frame.setObjectName("card")
    box = QVBoxLayout(frame)
    if isinstance(widget_or_layout, QWidget):
        box.addWidget(widget_or_layout)
    else:
        box.addLayout(widget_or_layout)
    return frame


# ---------------------------------------------------------------- module pages
class ModulePage(QWidget):
    def __init__(self, spec):
        super().__init__()
        self.spec = spec
        self.rows = []
        self.widgets = {}
        self.loaded = False
        self._suppress = False
        layout = QVBoxLayout(self)

        filters = QHBoxLayout()
        for f in spec.get("filters", []):
            widget = self._make_filter(f)
            self.widgets[f["id"]] = widget
            filters.addWidget(widget)
        filters.addStretch(1)
        if spec.get("odoo_path"):
            open_btn = QPushButton("Open in Odoo")
            open_btn.clicked.connect(lambda: open_app_path(spec["odoo_path"]))
            filters.addWidget(open_btn)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        filters.addWidget(refresh)
        layout.addLayout(filters)

        self.summary = QLabel("")
        self.summary.setStyleSheet("color: gray;")
        layout.addWidget(self.summary)

        self.charts_row = QHBoxLayout()
        layout.addLayout(self.charts_row)

        self.table_box = QVBoxLayout()
        layout.addLayout(self.table_box, 1)

    def _make_filter(self, f):
        kind = f["kind"]
        if kind == "year":
            combo = QComboBox()
            year = datetime.now().year
            for y in range(year, year - 6, -1):
                combo.addItem(str(y), y)
            combo.currentIndexChanged.connect(self.refresh)
            return combo
        if kind == "month":
            combo = QComboBox()
            combo.addItem("All months", None)
            for i, name in enumerate(["January", "February", "March", "April", "May", "June", "July",
                                      "August", "September", "October", "November", "December"], 1):
                combo.addItem(name, i)
            combo.currentIndexChanged.connect(self.refresh)
            return combo
        if kind == "search":
            edit = QLineEdit()
            edit.setPlaceholderText(f.get("placeholder", "Search..."))
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.setInterval(350)
            timer.timeout.connect(self.refresh)
            edit.textChanged.connect(lambda _t: timer.start())
            return edit
        if kind == "choice":
            combo = QComboBox()
            for value, label in f["choices"]:
                combo.addItem(label, value)
            combo.currentIndexChanged.connect(self.render)
            return combo
        if kind == "m2o":
            combo = QComboBox()
            combo.addItem(f["all_label"], "")
            combo.currentIndexChanged.connect(lambda _i: None if self._suppress else self.render())
            return combo
        return QWidget()

    def on_show(self):
        if not self.loaded:
            self.loaded = True
            self.refresh()

    def refresh(self):
        params = {"year": None, "month": None, "search": None}
        for f in self.spec.get("filters", []):
            widget = self.widgets[f["id"]]
            if f["kind"] == "year":
                params["year"] = widget.currentData()
            elif f["kind"] == "month":
                params["month"] = widget.currentData()
            elif f["kind"] == "search":
                params["search"] = widget.text().strip() or None
        self.summary.setText(f"Loading {self.spec['title']}…")

        def done(rows, error):
            if error:
                self.summary.setText(f"{self.spec['title']} failed: {error}")
                return
            self.rows = rows or []
            for f in self.spec.get("filters", []):
                if f["kind"] == "m2o":
                    self._populate_m2o(self.widgets[f["id"]], f)
            self.render()

        run_async(lambda: self.spec["fetch"](params), done)

    def _populate_m2o(self, combo, f):
        field = f["field"]
        pairs = {}
        for row in self.rows:
            rid = m2o_id(row, field)
            if rid is not None:
                pairs[rid] = m2o_name(row, field)
        current = combo.currentData()
        self._suppress = True
        combo.clear()
        combo.addItem(f["all_label"], "")
        for rid, name in sorted(pairs.items(), key=lambda kv: str(kv[1])):
            combo.addItem(name, rid)
        idx = combo.findData(current)
        combo.setCurrentIndex(idx if idx >= 0 else 0)
        self._suppress = False

    def render(self):
        rows = list(self.rows)
        for f in self.spec.get("filters", []):
            widget = self.widgets[f["id"]]
            if f["kind"] == "choice":
                value = widget.currentData()
                if value:
                    rows = [r for r in rows if f["match"](r, value)]
            elif f["kind"] == "m2o":
                value = widget.currentData()
                if value:
                    rows = [r for r in rows if m2o_id(r, f["field"]) == value]

        _clear_layout(self.charts_row)
        for chart in self.spec.get("charts", []):
            segments = aggregate(rows, chart["key"], chart.get("value"))
            segments = sorted(segments, key=lambda kv: kv[1], reverse=True)[: chart.get("limit", 12)]
            self.charts_row.addWidget(card(chart_card(chart["title"], segments, chart.get("fmt"), chart.get("kind", "donut"), chart.get("note"))))
        self.charts_row.addStretch(1)

        summary = self.spec.get("summary")
        self.summary.setText(summary(rows) if summary else f"{len(rows)} records")

        _clear_layout(self.table_box)
        table_rows = [self.spec["row"](r) for r in rows[:500]]
        self.table_box.addWidget(build_table(self.spec["columns"], table_rows))


# ---------------------------------------------------------------- Dashboard
TAB_APP_LINKS = {
    "Work": [("Project", "project"), ("Timesheets", "timesheets")],
    "Time Off": [("Time Off", "time-off"), ("Calendar", "calendar")],
    "Sales/CRM": [("CRM", "crm"), ("Sales", "sales"), ("Point of Sale", "point-of-sale")],
    "Ops": [("Helpdesk", "helpdesk"), ("Inventory", "inventory"), ("Approvals", "approvals")],
    "Expenses": [("Expenses", "expenses")],
    "Purchase": [("Purchase", "purchase")],
    "Recruitment": [("Recruitment", "recruitment")],
}


def _money(value):
    return None if value is None else fmt_money(value)


class DashboardPage(QWidget):
    def __init__(self):
        super().__init__()
        self.loaded = False
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.status = QLabel("Loading…")
        top.addWidget(self.status, 1)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        top.addWidget(refresh)
        layout.addLayout(top)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.inner = QWidget()
        self.inner_layout = QVBoxLayout(self.inner)
        self.scroll.setWidget(self.inner)
        layout.addWidget(self.scroll, 1)

    def on_show(self):
        if not self.loaded:
            self.loaded = True
            self.refresh()

    def refresh(self):
        self.status.setText("Loading dashboard…")

        def done(data, error):
            if error:
                self.status.setText(f"Dashboard failed: {error}")
                return
            self.status.setText(f"{config_store.read().get('odoo_url', '')}")
            self.render(data)

        run_async(lambda: FeatureRunner().fetch_dashboard(), done)

    def render(self, data):
        _clear_layout(self.inner_layout)
        late = None
        if data.get("isLateToday") is not None:
            late = (f"Late {data.get('lateMinutesToday') or 0}m", "error") if data.get("isLateToday") else ("On time", "success")
        groups = [
            ("Work", [
                ("Checked in", fmt_dt(data.get("checkIn"))),
                ("Checked out", fmt_dt(data.get("checkOut"))),
                ("Hours worked today", format_clock(data.get("hoursWorkedTodaySeconds")) if data.get("hoursWorkedTodaySeconds") is not None else None),
                ("Today's status", late),
                ("Open tasks", data.get("tasksOpen")),
                ("Projects", data.get("projectsCount")),
                ("Timesheet hours today", fmt_hours(data.get("timesheetHoursToday")) if data.get("timesheetHoursToday") is not None else None),
            ]),
            ("Time Off", [
                ("Time off pending", data.get("leavePending")),
                ("Time off approved", data.get("leaveApproved")),
                ("Time off this month", f"{data.get('timeOffDaysThisMonth')}d" if data.get("timeOffDaysThisMonth") is not None else None),
                ("Time off this year", f"{data.get('timeOffDaysThisYear')}d" if data.get("timeOffDaysThisYear") is not None else None),
            ]),
            ("Sales/CRM", [
                ("CRM leads assigned", data.get("crmLeadsAssigned")),
                ("Quotations sent", data.get("quotationsSent")),
                ("Sales this month", _money(data.get("salesThisMonth"))),
                ("POS orders today", data.get("posOrdersToday")),
                ("POS sales today", _money(data.get("posSalesToday"))),
            ]),
            ("Ops", [
                ("Helpdesk tickets", data.get("ticketsAssigned")),
                ("Today's meetings", data.get("todaysMeetings")),
                ("Transfers to validate", data.get("transfersWaitingValidation")),
                ("Overdue invoices", f"{data.get('overdueInvoicesCount')} ({_money(data.get('overdueInvoicesAmount'))})" if data.get("overdueInvoicesCount") is not None else None),
                ("Pending approvals", data.get("pendingApprovals")),
            ]),
            ("Expenses", [
                ("My pending expenses", data.get("myExpensesPending")),
                ("Pending amount", _money(data.get("myExpensesTotal"))),
                ("Awaiting my approval", data.get("expensesPendingApproval")),
            ]),
            ("Purchase", [
                ("RFQs (Draft)", data.get("purchaseDraft")),
                ("To Approve", data.get("purchaseToApprove")),
                ("Confirmed this month", _money(data.get("purchaseTotal"))),
            ]),
            ("Recruitment", [
                ("New applicants", data.get("applicantsNew")),
                ("Total in pipeline", data.get("applicantsInProgress")),
            ]),
        ]
        for title, rows in groups:
            rows = [(label, value) for label, value in rows if value is not None]
            if not rows:
                continue
            box = QVBoxLayout()
            header = QHBoxLayout()
            h = QLabel(title)
            h.setStyleSheet("font-weight:600; font-size:14px;")
            header.addWidget(h, 1)
            for label, path in TAB_APP_LINKS.get(title, []):
                btn = QPushButton(f"Open {label}")
                btn.clicked.connect(lambda _c, p=path: open_app_path(p))
                header.addWidget(btn)
            box.addLayout(header)
            for label, value in rows:
                line = QHBoxLayout()
                line.addWidget(QLabel(label), 1)
                if isinstance(value, tuple):
                    val = QLabel(value[0])
                    if value[1] == "error":
                        val.setStyleSheet("color:#c82828;")
                    elif value[1] == "success":
                        val.setStyleSheet("color:#1e963c;")
                    line.addWidget(val)
                else:
                    line.addWidget(QLabel(str(value)))
                box.addLayout(line)
            self.inner_layout.addWidget(card(box))
        self.inner_layout.addStretch(1)


# ---------------------------------------------------------------- Attendance
class AttendancePage(QWidget):
    def __init__(self):
        super().__init__()
        self.loaded = False
        self.rows = []
        layout = QVBoxLayout(self)

        filters = QHBoxLayout()
        self.department = QComboBox()
        self.department.addItem("All departments", None)
        self.department.currentIndexChanged.connect(self.refresh)
        filters.addWidget(self.department)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search employee…")
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(350)
        timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda _t: timer.start())
        filters.addWidget(self.search, 1)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        filters.addWidget(refresh)
        layout.addLayout(filters)

        self.chart_row = QHBoxLayout()
        layout.addLayout(self.chart_row)
        self.table_box = QVBoxLayout()
        layout.addLayout(self.table_box)

        # Monthly view
        m = QHBoxLayout()
        m.addWidget(QLabel("Monthly view:"))
        self.month_emp = QComboBox()
        self.month_emp.addItem("Pick an employee", None)
        m.addWidget(self.month_emp)
        self.month_year = QComboBox()
        for y in range(datetime.now().year, datetime.now().year - 6, -1):
            self.month_year.addItem(str(y), y)
        m.addWidget(self.month_year)
        self.month_month = QComboBox()
        for i, name in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1):
            self.month_month.addItem(name, i)
        self.month_month.setCurrentIndex(datetime.now().month - 1)
        m.addWidget(self.month_month)
        load = QPushButton("Load")
        load.clicked.connect(self.load_month)
        m.addWidget(load)
        m.addStretch(1)
        layout.addLayout(m)
        self.month_box = QVBoxLayout()
        layout.addLayout(self.month_box)

        layout.addWidget(QLabel("Working hours schedules"))
        self.sched_box = QVBoxLayout()
        layout.addLayout(self.sched_box, 1)

    def on_show(self):
        if self.loaded:
            return
        self.loaded = True
        self.refresh()

        def extras(result, error):
            if error:
                return
            employees, schedules = result
            self.department.blockSignals(True)
            for emp in employees or []:
                self.month_emp.addItem(emp["name"], emp["id"])
            self.department.blockSignals(False)
            _clear_layout(self.sched_box)
            rows = [([s.get("name"), f"{s.get('hours_per_week')}h", s.get("workdays"), str(s.get("employees"))], None, None) for s in schedules or []]
            self.sched_box.addWidget(build_table(["Working hours", "Hours/week", "Workdays", "Employees"], rows))

        def load_depts(depts, error):
            if not error:
                for d in depts or []:
                    self.department.addItem(d["name"], d["id"])

        run_async(lambda: FeatureRunner().fetch_departments(), load_depts)
        run_async(lambda: (FeatureRunner().fetch_employees(), FeatureRunner().fetch_working_schedules()), extras)

    def refresh(self):
        dept = self.department.currentData()
        search = self.search.text().strip() or None

        def done(rows, error):
            if error:
                return
            self.rows = rows or []
            self.render()

        run_async(lambda: FeatureRunner().fetch_attendance_today(department_id=dept, search=search), done)

    def render(self):
        _clear_layout(self.chart_row)
        segments = sorted([(m2o_name(r, "employee_id"), r.get("hours") or 0) for r in self.rows], key=lambda kv: kv[1], reverse=True)
        self.chart_row.addWidget(card(chart_card("Hours worked today by employee", segments, fmt_hours)))
        self.chart_row.addStretch(1)
        _clear_layout(self.table_box)
        table_rows = []
        for r in self.rows:
            late = r.get("late")
            status = ("Late", "error") if late else ("On time", "success") if late is False else ("-", None)
            table_rows.append(([m2o_name(r, "employee_id"), fmt_dt(r.get("check_in")), fmt_dt(r.get("check_out")), fmt_hours(r.get("hours") or 0), status], "hr.attendance", r.get("id")))
        self.table_box.addWidget(build_table(["Employee", "Check in", "Check out", "Hours", "Status"], table_rows))

    def load_month(self):
        emp = self.month_emp.currentData()
        if not emp:
            return
        year = self.month_year.currentData()
        month = self.month_month.currentData()

        def done(rows, error):
            _clear_layout(self.month_box)
            if error:
                self.month_box.addWidget(QLabel(f"Could not load: {error}"))
                return
            total = sum(r.get("worked_hours") or 0 for r in rows or [])
            self.month_box.addWidget(QLabel(f"Total this month: {fmt_hours(total)} across {len(rows or [])} days"))
            table_rows = [([fmt_dt(r.get("check_in")), fmt_dt(r.get("check_out")), fmt_hours(r.get("worked_hours") or 0)], "hr.attendance", r.get("id")) for r in rows or []]
            self.month_box.addWidget(build_table(["Check in", "Check out", "Hours"], table_rows))

        run_async(lambda: FeatureRunner().fetch_attendance_month(emp, year, month), done)


# ---------------------------------------------------------------- Timer
class TimerPage(QWidget):
    def __init__(self):
        super().__init__()
        self.loaded = False
        self.tasks = {}
        layout = QVBoxLayout(self)
        self.status = QLabel("")
        layout.addWidget(self.status)

        self.running = QWidget()
        run_box = QVBoxLayout(self.running)
        self.task_label = QLabel("")
        self.task_label.setStyleSheet("font-weight:600; font-size:15px;")
        run_box.addWidget(self.task_label)
        self.time_label = QLabel("0:00:00")
        self.time_label.setStyleSheet("font-size:34px; font-weight:700;")
        run_box.addWidget(self.time_label)
        self.description = QLineEdit()
        self.description.setPlaceholderText("What are you working on? (optional)")
        run_box.addWidget(self.description)
        stop = QPushButton("Stop timer")
        stop.setStyleSheet("background:#c0392b; color:white; padding:8px; font-weight:600;")
        stop.clicked.connect(self.stop_timer)
        run_box.addWidget(stop)
        layout.addWidget(card(self.running))

        self.idle = QWidget()
        idle_box = QVBoxLayout(self.idle)
        srow = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter tasks…")
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(400)
        timer.timeout.connect(self.load_tasks)
        self.search.textChanged.connect(lambda _t: timer.start())
        srow.addWidget(self.search, 1)
        idle_box.addLayout(srow)
        self.task_combo = QComboBox()
        idle_box.addWidget(self.task_combo)
        start = QPushButton("Start timer")
        start.clicked.connect(self.start_timer)
        idle_box.addWidget(start)
        layout.addWidget(card(self.idle))

        layout.addWidget(QLabel("Today's timesheet"))
        self.timesheet_box = QVBoxLayout()
        layout.addLayout(self.timesheet_box, 1)

    def on_show(self):
        if not self.loaded:
            self.loaded = True
            self.load_tasks()
        self.refresh_state()
        self.refresh_timesheet()

    def refresh_state(self):
        active = state_store.read().get("active_timer")
        self.running.setVisible(bool(active))
        self.idle.setVisible(not active)
        if active:
            self.task_label.setText(active.get("task_name") or "Running task")
            self.time_label.setText(format_clock(elapsed_hours(active["started_at"]) * 3600))

    def tick(self):
        active = state_store.read().get("active_timer")
        if active and self.running.isVisible():
            self.time_label.setText(format_clock(elapsed_hours(active["started_at"]) * 3600))

    def load_tasks(self):
        self.status.setText("Loading tasks…")

        def done(rows, error):
            self.task_combo.clear()
            self.tasks = {}
            if error:
                self.status.setText(f"Could not load tasks: {error}")
                return
            for task in rows or []:
                project = m2o_name(task, "project_id", "")
                label = f"{task.get('name')} ({project})" if project else task.get("name")
                self.task_combo.addItem(label, task["id"])
                self.tasks[task["id"]] = task
            self.status.setText(f"Loaded {len(rows or [])} tasks.")

        run_async(lambda: FeatureRunner().fetch_timer_tasks(self.search.text()), done)

    def start_timer(self):
        task_id = self.task_combo.currentData()
        task = self.tasks.get(task_id)
        if not task:
            self.status.setText("Choose a task first.")
            return
        project_id = m2o_id(task, "project_id")

        def done(_r, error):
            self.status.setText(f"Could not start: {error}" if error else "Timer started.")
            self.refresh_state()

        run_async(lambda: FeatureRunner().start_task_timer(int(task_id), task.get("name"), project_id), done)

    def stop_timer(self):
        description = self.description.text().strip()

        def done(_r, error):
            self.status.setText(f"Could not stop: {error}" if error else "Timer stopped.")
            self.description.clear()
            self.refresh_state()
            self.refresh_timesheet()

        run_async(lambda: FeatureRunner().stop_task_timer(description), done)

    def refresh_timesheet(self):
        def done(rows, error):
            _clear_layout(self.timesheet_box)
            if error:
                self.timesheet_box.addWidget(QLabel(f"Could not load: {error}"))
                return
            total = sum(r.get("unit_amount") or 0 for r in rows or [])
            table_rows = [([m2o_name(r, "task_id", m2o_name(r, "project_id", "-")), r.get("name") or "", fmt_hours(r.get("unit_amount") or 0)], "account.analytic.line", r.get("id")) for r in rows or []]
            self.timesheet_box.addWidget(QLabel(f"Total today: {fmt_hours(total)}"))
            self.timesheet_box.addWidget(build_table(["Task / Project", "Description", "Hours"], table_rows))

        run_async(lambda: FeatureRunner().fetch_my_timesheet_today(), done)


# ---------------------------------------------------------------- Timesheets
class TimesheetsPage(QWidget):
    def __init__(self):
        super().__init__()
        self.loaded = False
        layout = QVBoxLayout(self)
        row1 = QHBoxLayout()
        self.project = QComboBox()
        self.project.addItem("All projects", None)
        row1.addWidget(self.project)
        self.employee = QComboBox()
        self.employee.addItem("All employees", None)
        row1.addWidget(self.employee)
        self.date_from = QLineEdit()
        self.date_from.setPlaceholderText("From YYYY-MM-DD")
        row1.addWidget(self.date_from)
        self.date_to = QLineEdit()
        self.date_to.setPlaceholderText("To YYYY-MM-DD")
        row1.addWidget(self.date_to)
        today = QPushButton("Today")
        today.clicked.connect(lambda: self._quick("today"))
        row1.addWidget(today)
        month = QPushButton("This month")
        month.clicked.connect(lambda: self._quick("month"))
        row1.addWidget(month)
        layout.addLayout(row1)
        row2 = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search description/task/project…")
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(350)
        timer.timeout.connect(self.render)
        self.search.textChanged.connect(lambda _t: timer.start())
        row2.addWidget(self.search, 1)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        row2.addWidget(refresh)
        layout.addLayout(row2)
        self.total = QLabel("")
        layout.addWidget(self.total)
        self.table_box = QVBoxLayout()
        layout.addLayout(self.table_box, 1)
        self.rows = []

    def on_show(self):
        if self.loaded:
            return
        self.loaded = True

        def filters(result, error):
            if error:
                return
            employees, projects = result
            for p in projects or []:
                self.project.addItem(p["name"], p["id"])
            for e in employees or []:
                self.employee.addItem(e["name"], e["id"])

        run_async(lambda: (FeatureRunner().fetch_employees(), FeatureRunner().fetch_projects()), filters)
        self.refresh()

    def _quick(self, kind):
        today = datetime.now().date()
        self.date_to.setText(today.isoformat())
        self.date_from.setText((today.replace(day=1) if kind == "month" else today).isoformat())
        self.refresh()

    def refresh(self):
        project = self.project.currentData()
        employee = self.employee.currentData()
        df = self.date_from.text().strip() or None
        dt = self.date_to.text().strip() or None

        def done(rows, error):
            if error:
                self.total.setText(f"Failed: {error}")
                return
            self.rows = rows or []
            self.render()

        run_async(lambda: FeatureRunner().fetch_timesheet_entries(project_id=project, employee_id=employee, date_from=df, date_to=dt), done)

    def render(self):
        search = self.search.text().strip().lower()
        rows = self.rows
        if search:
            rows = [r for r in rows if search in (r.get("name") or "").lower() or search in m2o_name(r, "task_id", "").lower() or search in m2o_name(r, "project_id", "").lower()]
        total = sum(r.get("unit_amount") or 0 for r in rows)
        self.total.setText(f"Total: {fmt_hours(total)} across {len(rows)} entries")
        _clear_layout(self.table_box)
        table_rows = []
        for r in rows[:500]:
            task_id = m2o_id(r, "task_id")
            cells = [fmt_date(r.get("date")), m2o_name(r, "employee_id"), m2o_name(r, "project_id"), m2o_name(r, "task_id"), r.get("name") or "", fmt_hours(r.get("unit_amount") or 0)]
            table_rows.append((cells, "project.task" if task_id else "account.analytic.line", task_id or r.get("id")))
        self.table_box.addWidget(build_table(["Date", "Employee", "Project", "Task", "Description", "Hours"], table_rows))


# ---------------------------------------------------------------- Notifications
class NotificationsPage(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.render)
        top.addWidget(refresh)
        clear = QPushButton("Clear all")
        clear.clicked.connect(self.clear_all)
        top.addWidget(clear)
        top.addStretch(1)
        layout.addLayout(top)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.inner = QWidget()
        self.inner_layout = QVBoxLayout(self.inner)
        self.scroll.setWidget(self.inner)
        layout.addWidget(self.scroll, 1)

    def on_show(self):
        self.render()

    def render(self):
        _clear_layout(self.inner_layout)
        log = state_store.read().get("notification_log") or []
        if not log:
            self.inner_layout.addWidget(QLabel("No notifications yet."))
            self.inner_layout.addStretch(1)
            return
        for entry in log:
            box = QVBoxLayout()
            title = QLabel(entry.get("title") or "")
            title.setStyleSheet("font-weight:600;")
            box.addWidget(title)
            body = QLabel((entry.get("body") or "")[:220])
            body.setWordWrap(True)
            box.addWidget(body)
            controls = QHBoxLayout()
            when = datetime.fromtimestamp((entry.get("time") or 0) / 1000).strftime("%Y-%m-%d %H:%M")
            controls.addWidget(QLabel(when), 1)
            target = entry.get("target")
            if notification_target_url(target):
                open_btn = QPushButton("Open")
                open_btn.clicked.connect(lambda _c, t=target: open_target(t))
                controls.addWidget(open_btn)
            snooze_key = (target or {}).get("snooze_key")
            if snooze_key:
                snooze = QPushButton("Snooze 1h")
                snooze.clicked.connect(lambda _c, e=entry.get("id"), k=snooze_key: self._snooze(e, k))
                controls.addWidget(snooze)
            remove = QPushButton("Remove")
            remove.clicked.connect(lambda _c, e=entry.get("id"): self._remove(e))
            controls.addWidget(remove)
            box.addLayout(controls)
            self.inner_layout.addWidget(card(box))
        self.inner_layout.addStretch(1)

    def _snooze(self, entry_id, key):
        FeatureRunner().snooze_reminder(key)
        self._remove(entry_id)

    def _remove(self, entry_id):
        state_store.update(lambda s: s.__setitem__("notification_log", [e for e in s.get("notification_log", []) if e.get("id") != entry_id]))
        self.render()

    def clear_all(self):
        state_store.update(lambda s: s.__setitem__("notification_log", []))
        self.render()


# ---------------------------------------------------------------- Settings
class SettingsPage(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        inner = QWidget()
        layout = QVBoxLayout(inner)
        scroll.setWidget(inner)
        outer = QVBoxLayout(self)
        outer.addWidget(scroll)

        layout.addWidget(QLabel("Connection"))
        self.url = QLineEdit()
        self.url.setPlaceholderText("https://mycompany.odoo.com")
        layout.addWidget(self._row("Odoo base URL", self.url))
        db_row = QHBoxLayout()
        self.db = QLineEdit()
        self.db.setPlaceholderText("Database")
        db_row.addWidget(self.db, 1)
        detect = QPushButton("Detect")
        detect.clicked.connect(self.detect_db)
        db_row.addWidget(detect)
        layout.addWidget(self._row("Database", db_row))
        self.login = QLineEdit()
        self.login.setPlaceholderText("you@company.com")
        layout.addWidget(self._row("Username/email", self.login))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText("Password or API key")
        layout.addWidget(self._row("Password/API key", self.password))

        self.poll_minutes = self._spin(layout, "Dashboard data poll every (minutes)", 1, 60, 1)
        self.notif_secs = self._spin(layout, "Check chats/calls/mentions every (seconds)", MIN_NOTIFICATION_POLL_SECONDS, 120, DEFAULT_NOTIFICATION_POLL_SECONDS)
        self.timer_reminder = self._spin(layout, "Remind about running timer every (minutes)", 1, 120, DEFAULT_TIMER_REMINDER_MINUTES)
        self.timer_idle = self._spin(layout, "Auto-stop timer after computer idle (minutes)", 1, 240, DEFAULT_TIMER_IDLE_MINUTES)
        self.timer_idle_auto_stop = QCheckBox("Auto-stop task timer when idle limit is reached")
        layout.addWidget(self.timer_idle_auto_stop)
        self.grace = self._spin(layout, "Warn if not checked in, grace after start (minutes)", 0, 240, DEFAULT_ATTENDANCE_GRACE_MINUTES)
        self.lunch_reminder = self._spin(layout, "Remind me to vote for lunch, minutes before close", 1, 120, DEFAULT_LUNCH_REMINDER_MINUTES)

        self.autostart = QCheckBox("Start automatically after login")
        layout.addWidget(self.autostart)
        self.floating_widget = QCheckBox("Show floating desktop widget")
        layout.addWidget(self.floating_widget)

        layout.addWidget(QLabel("Mute notification categories"))
        self.mute = {}
        for key, label in MUTE_LABELS.items():
            check = QCheckBox(label)
            self.mute[key] = check
            layout.addWidget(check)

        actions = QHBoxLayout()
        test = QPushButton("Test login")
        test.clicked.connect(self.test_login)
        save = QPushButton("Save settings")
        save.clicked.connect(self.save)
        modules = QPushButton("Check modules")
        modules.clicked.connect(lambda: self.main.load_module_access())
        actions.addWidget(test)
        actions.addWidget(save)
        actions.addWidget(modules)
        layout.addLayout(actions)
        self.message = QLabel("")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        layout.addWidget(QLabel(f"{APP_NAME} v{APP_VERSION} — developed by Rafiur Rahman Rafit for DotBD Solutions Limited"))
        layout.addStretch(1)
        self.reload()

    def _row(self, label, widget):
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(0, 0, 0, 0)
        lab = QLabel(label)
        lab.setFixedWidth(230)
        row.addWidget(lab)
        if isinstance(widget, QWidget):
            row.addWidget(widget, 1)
        else:
            row.addLayout(widget, 1)
        return w

    def _spin(self, layout, label, lo, hi, default):
        spin = QSpinBox()
        spin.setRange(lo, hi)
        spin.setValue(int(default))
        layout.addWidget(self._row(label, spin))
        return spin

    def reload(self):
        config = config_store.read()
        self.url.setText(config.get("odoo_url") or "")
        self.db.setText(config.get("db") or "")
        self.login.setText(config.get("login") or "")
        self.poll_minutes.setValue(int(config.get("poll_minutes") or 1))
        self.notif_secs.setValue(int(config.get("notification_poll_seconds") or DEFAULT_NOTIFICATION_POLL_SECONDS))
        self.timer_reminder.setValue(int(config.get("timer_reminder_minutes") or DEFAULT_TIMER_REMINDER_MINUTES))
        self.timer_idle.setValue(int(config.get("timer_idle_minutes") or DEFAULT_TIMER_IDLE_MINUTES))
        self.timer_idle_auto_stop.setChecked(bool(config.get("timer_idle_auto_stop", True)))
        self.grace.setValue(int(config.get("attendance_grace_minutes") if config.get("attendance_grace_minutes") is not None else DEFAULT_ATTENDANCE_GRACE_MINUTES))
        self.lunch_reminder.setValue(int(config.get("lunch_vote_reminder_minutes") or DEFAULT_LUNCH_REMINDER_MINUTES))
        self.autostart.setChecked(is_autostart_enabled() or bool(config.get("autostart_enabled", True)))
        self.floating_widget.setChecked(bool(config.get("floating_widget_enabled", True)))
        for key, check in self.mute.items():
            check.setChecked(bool((config.get("mute") or {}).get(key)))
        secret = lookup_secret(config.get("login"))
        if secret:
            self.password.setText(secret)

    def _values(self):
        return {
            "odoo_url": self.url.text().strip().rstrip("/"),
            "db": self.db.text().strip(),
            "login": self.login.text().strip(),
            "poll_minutes": float(self.poll_minutes.value()),
            "notification_poll_seconds": float(self.notif_secs.value()),
            "timer_reminder_minutes": float(self.timer_reminder.value()),
            "timer_idle_minutes": float(self.timer_idle.value()),
            "timer_idle_auto_stop": self.timer_idle_auto_stop.isChecked(),
            "attendance_grace_minutes": float(self.grace.value()),
            "lunch_vote_reminder_minutes": float(self.lunch_reminder.value()),
            "mute": {key: check.isChecked() for key, check in self.mute.items()},
            "autostart_enabled": self.autostart.isChecked(),
            "floating_widget_enabled": self.floating_widget.isChecked(),
        }

    def set_floating_widget_checked(self, enabled):
        self.floating_widget.setChecked(bool(enabled))

    def detect_db(self):
        self.message.setText("Detecting databases…")

        def done(dbs, error):
            if error:
                self.message.setText(str(error))
                return
            dbs = dbs or []
            if len(dbs) == 1:
                self.db.setText(dbs[0])
                self.message.setText(f"Database: {dbs[0]}")
            elif dbs:
                self.message.setText("Multiple databases: " + ", ".join(dbs))
            else:
                self.message.setText("No databases listed; enter it manually.")

        run_async(lambda: OdooClient({"odoo_url": self.url.text(), "db": "", "login": "", "poll_minutes": 1, "mute": {}}).list_databases(), done)

    def test_login(self):
        values = self._values()
        secret = self.password.text()
        if not (values["odoo_url"] and values["db"] and values["login"] and secret):
            self.message.setText("Fill URL, database, username and password first.")
            return
        self.message.setText("Testing login…")

        def done(result, error):
            self.message.setText(f"Login failed: {error}" if error else f"Login OK (uid {result['uid']}).")

        run_async(lambda: OdooClient(values, secret).authenticate(values["odoo_url"], values["db"], values["login"], secret), done)

    def save(self):
        values = self._values()
        secret = self.password.text()
        if not values["login"]:
            self.message.setText("Username/email is required.")
            return
        if secret:
            try:
                store_secret(values["login"], secret)
            except Exception as exc:  # noqa: BLE001
                self.message.setText(f"Keyring save failed: {exc}")
                return

        def update(config):
            config.update(values)
            config["uid"] = None
            config["partner_id"] = None
            config["employee_id"] = None
            config["odoo_version"] = None

        config_store.update(update)
        reset_cached_identity()
        set_autostart_enabled(values["autostart_enabled"])
        self.main.apply_floating_setting()
        self.message.setText("Saved. Fetching data…")
        self.main.reload_all()
        self.main.load_module_access()


# ---------------------------------------------------------------- Main window
from PySide6.QtWidgets import QMainWindow  # noqa: E402


class FloatingTimer(QWidget):
    """Always-on-top desktop widget for live attendance/timesheet status."""

    RESTING_OPACITY = 0.72
    HOVER_OPACITY = 0.97

    def __init__(self, main):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.main = main
        self.setObjectName("floating")
        self.setFixedSize(330, 190)
        self.setWindowOpacity(self.RESTING_OPACITY)
        self.setStyleSheet(
            "QWidget#floating{background:#20242b;border:1px solid rgba(255,255,255,0.22);border-radius:10px;}"
            "QLabel{color:white; letter-spacing:0px;}"
            "QLabel#muted{color:#aab2bf; font-size:11px;}"
            "QLabel#heading{color:#d7deea; font-size:11px; font-weight:600;}"
            "QLabel#badge{background:#3f88ff; color:white; border-radius:9px; padding:2px 7px; font-size:11px; font-weight:700;}"
            "QLabel#badgeMuted{background:#4b5563; color:#d1d5db; border-radius:9px; padding:2px 7px; font-size:11px; font-weight:700;}"
            "QLabel#close{color:#b7beca; font-size:15px; font-weight:700; padding:0 4px;}"
            "QLabel#primaryTime{font-size:24px; font-weight:800;}"
            "QLabel#timerTime{font-size:19px; font-weight:750; color:#9fe6bd;}"
            "QLabel#task{color:#f4f7fb; font-size:12px; font-weight:600;}"
            "QFrame#metric{background:rgba(255,255,255,0.08); border:1px solid rgba(255,255,255,0.10); border-radius:8px;}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 12)
        layout.setSpacing(7)

        top = QHBoxLayout()
        top.setSpacing(8)
        heading = QLabel("Odoo Companion")
        heading.setObjectName("heading")
        top.addWidget(heading, 1)
        self.notification_badge = QLabel("0")
        self.notification_badge.setObjectName("badgeMuted")
        self.notification_badge.setCursor(Qt.PointingHandCursor)
        self.notification_badge.mousePressEvent = lambda _event: self.main.open_page("notifications")
        top.addWidget(self.notification_badge)
        close = QLabel("✕")
        close.setObjectName("close")
        close.setCursor(Qt.PointingHandCursor)
        close.mousePressEvent = lambda _event: self.main.set_floating_enabled(False)
        top.addWidget(close)
        layout.addLayout(top)

        metrics = QHBoxLayout()
        metrics.setSpacing(8)
        work_metric, work_box = self._metric_box("WORKING TIME")
        self.work_time = QLabel("—")
        self.work_time.setObjectName("primaryTime")
        self.work_status = QLabel("Not checked in")
        self.work_status.setObjectName("muted")
        work_box.addWidget(self.work_time)
        work_box.addWidget(self.work_status)
        metrics.addWidget(work_metric, 1)

        timer_metric, timer_box = self._metric_box("TIMESHEET TIMER")
        self.timer_time = QLabel("—")
        self.timer_time.setObjectName("timerTime")
        self.timer_status = QLabel("No timer")
        self.timer_status.setObjectName("muted")
        timer_box.addWidget(self.timer_time)
        timer_box.addWidget(self.timer_status)
        metrics.addWidget(timer_metric, 1)
        layout.addLayout(metrics)

        self.task_label = QLabel("No task timer running")
        self.task_label.setObjectName("task")
        self.task_label.setFixedHeight(18)
        layout.addWidget(self.task_label)

        detail_row = QHBoxLayout()
        detail_row.setSpacing(8)
        self.check_in_label = QLabel("Check-in: —")
        self.check_in_label.setObjectName("muted")
        detail_row.addWidget(self.check_in_label, 1)
        self.notification_text = QLabel("Notifications: 0")
        self.notification_text.setObjectName("muted")
        detail_row.addWidget(self.notification_text)
        layout.addLayout(detail_row)

        self.idle_label = QLabel("")
        self.idle_label.setObjectName("muted")
        layout.addWidget(self.idle_label)
        self._drag_offset = None
        self._drag_start = None
        self._drag_moved = False

    def _metric_box(self, title):
        frame = QFrame()
        frame.setObjectName("metric")
        box = QVBoxLayout(frame)
        box.setContentsMargins(9, 7, 9, 8)
        box.setSpacing(1)
        label = QLabel(title)
        label.setObjectName("muted")
        box.addWidget(label)
        return frame, box

    def enterEvent(self, event):
        self.setWindowOpacity(self.HOVER_OPACITY)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setWindowOpacity(self.RESTING_OPACITY)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._drag_start = event.globalPosition().toPoint()
            self._drag_moved = False
            self.setWindowOpacity(self.HOVER_OPACITY)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.LeftButton:
            if self._drag_start and (event.globalPosition().toPoint() - self._drag_start).manhattanLength() > 6:
                self._drag_moved = True
            self.move(event.globalPosition().toPoint() - self._drag_offset)

    def mouseReleaseEvent(self, event):
        was_drag = self._drag_moved
        self._drag_offset = None
        self._drag_start = None
        self._drag_moved = False
        self.main.save_floating_position(self.pos())
        if event.button() == Qt.LeftButton and not was_drag:
            self.main.show_application()

    def closeEvent(self, event):
        event.ignore()
        self.main.set_floating_enabled(False)

    def _idle_countdown_text(self, config):
        if not config.get("timer_idle_auto_stop", True):
            return ""
        try:
            limit_seconds = max(0.0, float(config.get("timer_idle_minutes") or DEFAULT_TIMER_IDLE_MINUTES) * 60)
        except (TypeError, ValueError):
            limit_seconds = DEFAULT_TIMER_IDLE_MINUTES * 60
        if limit_seconds <= 0:
            return ""
        idle_seconds = get_user_idle_seconds()
        if idle_seconds is None:
            return ""
        remaining = max(0.0, limit_seconds - idle_seconds)
        return f"Idle auto-stop in {format_clock(remaining)}"

    def update_state(self):
        state = state_store.read()
        config = config_store.read()
        att = state.get("attendance_self") or {}
        active = state.get("active_timer")
        notification_count = len(state.get("notification_log") or [])
        badge_text = "99+" if notification_count > 99 else str(notification_count)
        self.notification_badge.setText(badge_text)
        self.notification_badge.setObjectName("badge" if notification_count else "badgeMuted")
        self.notification_badge.style().unpolish(self.notification_badge)
        self.notification_badge.style().polish(self.notification_badge)
        self.notification_text.setText(f"Notifications: {notification_count}")

        if att.get("checked_in") and att.get("current_start_epoch"):
            worked = (att.get("worked_seconds_completed") or 0) + max(0, time.time() - att["current_start_epoch"])
            check_in = att.get("check_in_local") or "—"
            self.work_time.setText(format_clock(worked))
            self.work_status.setText(f"Since {check_in}")
            self.check_in_label.setText(f"Check-in: {check_in}")
        elif att.get("last_check_out_local"):
            self.work_time.setText("—")
            self.work_status.setText("Checked out")
            self.check_in_label.setText(f"Last out: {att.get('last_check_out_local')}")
        else:
            self.work_time.setText("—")
            self.work_status.setText("Not checked in")
            self.check_in_label.setText("Check-in: —")

        if active:
            self.timer_time.setText(format_clock(elapsed_hours(active["started_at"]) * 3600))
            self.timer_status.setText("Live")
            self.task_label.setText(_clip(active.get("task_name") or "Running task", 48))
            self.idle_label.setText(self._idle_countdown_text(config))
        else:
            self.timer_time.setText("—")
            self.timer_status.setText("No timer")
            self.task_label.setText("No task timer running")
            self.idle_label.setText("")


class LunchPage(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        heading = QLabel("Lunch vote")
        heading.setStyleSheet("font-weight:600; font-size:15px;")
        layout.addWidget(heading)
        self.status = QLabel("Loading…")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        btn_row = QHBoxLayout()
        self.yes_btn = QPushButton("Yes 🍽️")
        self.yes_btn.clicked.connect(lambda: self.vote("yes"))
        self.no_btn = QPushButton("No")
        self.no_btn.clicked.connect(lambda: self.vote("no"))
        btn_row.addWidget(self.yes_btn)
        btn_row.addWidget(self.no_btn)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)
        self.counts = QLabel("")
        layout.addWidget(self.counts)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh)
        layout.addWidget(refresh)
        ov_heading = QLabel("Today's votes")
        ov_heading.setStyleSheet("font-weight:600;")
        layout.addWidget(ov_heading)
        self.overview = QVBoxLayout()
        layout.addLayout(self.overview, 1)

    def on_show(self):
        self.refresh()

    def refresh(self):
        def done(result, error):
            if error:
                self.status.setText(f"Could not load lunch vote: {error}")
                return
            state, overview = result
            self.render(state, overview)

        run_async(lambda: (FeatureRunner().fetch_lunch_vote(), FeatureRunner().fetch_lunch_overview()), done)

    def render(self, state, overview):
        _clear_layout(self.overview)
        if not state or not state.get("eligible"):
            self.status.setText("Lunch voting isn't enabled for you (or the module isn't installed).")
            self.yes_btn.setVisible(False)
            self.no_btn.setVisible(False)
            self.counts.setText("")
            return
        if state.get("off_day"):
            self.status.setText("No lunch voting today (Friday off).")
            self.yes_btn.setVisible(False)
            self.no_btn.setVisible(False)
            self.counts.setText("")
            return
        window = f"Voting window: {state.get('open_hm')}–{state.get('close_hm')}"
        if state.get("not_yet"):
            text = f"{window} — not open yet."
        elif state.get("is_open"):
            text = f"{window} — open now."
        else:
            text = f"{window} — closed."
        if state.get("pay_note"):
            text += "\n" + state["pay_note"]
        my = state.get("my_choice")
        if my:
            text = f"You voted: {'Yes 🍽️' if my == 'yes' else 'No'}.\n" + text
        if not state.get("checked_in"):
            text = "⚠ You must check in today before you can vote for lunch.\n" + text
        self.status.setText(text)
        can_vote = bool(state.get("is_open") and state.get("checked_in"))
        self.yes_btn.setVisible(can_vote)
        self.no_btn.setVisible(can_vote)
        self.yes_btn.setText("Yes 🍽️ ✓" if my == "yes" else "Yes 🍽️")
        self.no_btn.setText("No ✓" if my == "no" else "No")
        self.counts.setText(f"Yes: {state.get('yes_count')}  ·  No: {state.get('no_count')}  ·  Total: {state.get('total_count')}")
        if overview:
            for title, names, color in (
                ("Yes", overview.get("yes") or [], "#1e963c"),
                ("No", overview.get("no") or [], "#c82828"),
                ("Not voted", overview.get("not_voted") or [], None),
            ):
                head = QLabel(f"{title} ({len(names)})")
                head.setStyleSheet(f"font-weight:600; color:{color};" if color else "font-weight:600;")
                self.overview.addWidget(head)
                names_label = QLabel(", ".join(names) or "—")
                names_label.setWordWrap(True)
                self.overview.addWidget(names_label)

    def vote(self, choice):
        self.status.setText("Submitting your vote…")

        def done(_result, error):
            if error:
                self.status.setText(f"Vote failed: {error}")
                return
            self.refresh()

        run_async(lambda: FeatureRunner().cast_lunch_vote(choice), done)


class MainWindow(QMainWindow):
    WM_QUERYENDSESSION = 0x0011
    WM_ENDSESSION = 0x0016
    WM_POWERBROADCAST = 0x0218
    WM_WTSSESSION_CHANGE = 0x02B1
    PBT_APMQUERYSUSPEND = 0x0000
    PBT_APMSUSPEND = 0x0004
    WTS_CONSOLE_DISCONNECT = 0x2
    WTS_REMOTE_DISCONNECT = 0x4
    WTS_SESSION_LOGOFF = 0x5
    WTS_SESSION_LOCK = 0x7

    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1100, 720)
        self._last_seen_write_at = 0
        self._wts_registered = False
        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        self.nav = QListWidget()
        self.nav.setFixedWidth(170)
        self.nav.currentRowChanged.connect(self._on_nav)
        root.addWidget(self.nav)
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)

        self.pages = {}
        self._add_page("dashboard", "Dashboard", DashboardPage())
        self._add_page("attendance", "Attendance", AttendancePage())
        self._add_page("lunch", "Lunch", LunchPage())
        for spec in module_page_specs():
            self._add_page(spec["key"], spec["title"], ModulePage(spec))
        self.timer_page = TimerPage()
        self._add_page("timer", "Timer", self.timer_page)
        self._add_page("timesheets", "Timesheets", TimesheetsPage())
        self.notifications_page = NotificationsPage()
        self._add_page("notifications", "Notifications", self.notifications_page)
        self.settings_page = SettingsPage(self)
        self._add_page("settings", "Settings", self.settings_page)

        self.nav.setCurrentRow(0)
        self.load_module_access()
        self.check_lunch_availability()
        self.recover_timer_after_restart()
        self._register_system_event_hooks()

        self.floating = FloatingTimer(self)

        self.ticker = QTimer(self)
        self.ticker.setInterval(1000)
        self.ticker.timeout.connect(self._tick)
        self.ticker.start()
        self.tray = None  # set by app_main

    def toggle_floating(self):
        self.set_floating_enabled(not self.floating.isVisible())

    def set_floating_enabled(self, enabled):
        enabled = bool(enabled)
        config_store.update(lambda config: config.__setitem__("floating_widget_enabled", enabled))
        if hasattr(self, "settings_page"):
            self.settings_page.set_floating_widget_checked(enabled)
        self.apply_floating_setting()

    def apply_floating_setting(self):
        if config_store.read().get("floating_widget_enabled", True):
            self.show_floating_widget()
        else:
            self.floating.hide()

    def show_floating_widget(self):
        if not self.floating.isVisible():
            self._place_floating_widget()
        self.floating.update_state()
        self.floating.show()
        self.floating.raise_()

    def _available_geometry(self):
        screen = self.screen() or QApplication.primaryScreen()
        return screen.availableGeometry() if screen else None

    def _place_floating_widget(self):
        geometry = self._available_geometry()
        if not geometry:
            return
        saved = (state_store.read().get("floating_widget_pos") or {})
        try:
            x = int(saved.get("x"))
            y = int(saved.get("y"))
        except (TypeError, ValueError):
            x = geometry.right() - self.floating.width() - 24
            y = geometry.top() + 24
        max_x = max(geometry.left(), geometry.right() - self.floating.width())
        max_y = max(geometry.top(), geometry.bottom() - self.floating.height())
        x = min(max(geometry.left(), x), max_x)
        y = min(max(geometry.top(), y), max_y)
        self.floating.move(x, y)

    def save_floating_position(self, point):
        state_store.update(lambda state: state.__setitem__("floating_widget_pos", {"x": point.x(), "y": point.y()}))

    def open_page(self, name):
        info = self.pages.get(name)
        if not info:
            return
        self.nav.setCurrentRow(info["index"])
        self.show_application()

    def show_application(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _register_system_event_hooks(self):
        if sys.platform != "win32":
            return
        try:
            import ctypes

            hwnd = int(self.winId())
            if ctypes.windll.wtsapi32.WTSRegisterSessionNotification(hwnd, 0):
                self._wts_registered = True
        except Exception as exc:  # noqa: BLE001
            print(f"Odoo Companion: Windows session event hooks unavailable: {exc}")

    def nativeEvent(self, event_type, message):
        if sys.platform == "win32":
            try:
                import ctypes
                from ctypes import wintypes

                msg = wintypes.MSG.from_address(int(message))
                if msg.message == self.WM_WTSSESSION_CHANGE and msg.wParam in (
                    self.WTS_CONSOLE_DISCONNECT,
                    self.WTS_REMOTE_DISCONNECT,
                    self.WTS_SESSION_LOGOFF,
                    self.WTS_SESSION_LOCK,
                ):
                    self.close_timer_for_system_event("the Windows session was locked or disconnected")
                elif msg.message == self.WM_POWERBROADCAST and msg.wParam in (self.PBT_APMQUERYSUSPEND, self.PBT_APMSUSPEND):
                    self.close_timer_for_system_event("the computer is going to sleep")
                elif msg.message == self.WM_QUERYENDSESSION:
                    self.close_timer_for_system_event("Windows is shutting down or restarting")
                elif msg.message == self.WM_ENDSESSION and msg.wParam:
                    self.close_timer_for_system_event("Windows is shutting down or restarting")
            except Exception as exc:  # noqa: BLE001
                print(f"Odoo Companion: Windows system event handling failed: {exc}")
        return False, 0

    def _mark_service_seen(self):
        now = time.monotonic()
        if now - self._last_seen_write_at < 5:
            return
        self._last_seen_write_at = now
        now_ms = int(time.time() * 1000)
        state_store.update(lambda state: state.__setitem__("last_service_seen_at", now_ms))

    def recover_timer_after_restart(self):
        state = state_store.read()
        active = state.get("active_timer")
        last_seen = state.get("last_service_seen_at")
        if not active or not last_seen:
            return
        try:
            last_seen = int(last_seen)
        except (TypeError, ValueError):
            return
        now_ms = int(time.time() * 1000)
        if now_ms - last_seen < 60 * 1000:
            return
        pending = {
            **active,
            "stopped_at": last_seen,
            "stop_reason": "the computer or companion app was stopped",
            "notify": True,
        }

        def mark(saved):
            saved["active_timer"] = None
            saved["timer_stop_pending"] = pending

        state_store.update(mark)

    def close_timer_for_system_event(self, reason):
        try:
            FeatureRunner().close_task_timer_for_system_event(reason, notify=True, flush=False)
        except Exception as exc:  # noqa: BLE001
            print(f"Odoo Companion: could not mark timer stopped for {reason}: {exc}")
            return

        def done(_result, error):
            if error:
                print(f"Odoo Companion: pending timer stop will be retried later: {error}")
            self.timer_page.refresh_state()
            if self.floating.isVisible():
                self.floating.update_state()

        run_async(lambda: FeatureRunner().flush_pending_task_timer_stop(), done)

    def _add_page(self, name, title, widget):
        item = QListWidgetItem(title)
        self.nav.addItem(item)
        self.stack.addWidget(widget)
        self.pages[name] = {"item": item, "widget": widget, "index": self.nav.count() - 1}

    def _on_nav(self, row):
        if row < 0:
            return
        self.stack.setCurrentIndex(row)
        widget = self.stack.widget(row)
        if hasattr(widget, "on_show"):
            widget.on_show()

    def reload_all(self):
        for info in self.pages.values():
            widget = info["widget"]
            if hasattr(widget, "loaded"):
                widget.loaded = False
        current = self.stack.currentWidget()
        if hasattr(current, "on_show"):
            current.on_show()

    def load_module_access(self):
        def done(access, error):
            if error or not access:
                return
            for name, module_key in PAGE_MODULE.items():
                info = self.pages.get(name)
                if info:
                    info["item"].setHidden(not access.get(module_key, True))

        run_async(lambda: OdooClient().check_module_access(), done)

    def check_lunch_availability(self):
        def done(state, error):
            info = self.pages.get("lunch")
            if info:
                info["item"].setHidden(not (bool(state) and not error))

        run_async(lambda: FeatureRunner().fetch_lunch_vote(), done)

    def note_received(self, _entry):
        self.notifications_page.render()
        if self.floating.isVisible():
            self.floating.update_state()

    def _tick(self):
        self._mark_service_seen()
        self.timer_page.tick()
        if self.floating.isVisible():
            self.floating.update_state()
        if self.tray:
            state = state_store.read()
            att = state.get("attendance_self") or {}
            active = state.get("active_timer")
            tip = APP_NAME
            if att.get("checked_in") and att.get("current_start_epoch"):
                worked = (att.get("worked_seconds_completed") or 0) + max(0, time.time() - att["current_start_epoch"])
                tip = f"Checked in {att.get('check_in_local') or ''} · Working {format_clock(worked)}"
            elif active:
                tip = f"Timer: {active.get('task_name') or ''} ({format_clock(elapsed_hours(active['started_at']) * 3600)})"
            elif att.get("last_check_out_local"):
                tip = f"Last check-out {att.get('last_check_out_local')}"
            self.tray.setToolTip(tip)

    def closeEvent(self, event):
        # Keep running in the background (tray) instead of quitting.
        if self.tray and self.tray.isVisible():
            event.ignore()
            self.hide()
            if not getattr(self, "_close_hint_shown", False):
                self._close_hint_shown = True
                try:
                    self.tray.showMessage(
                        APP_NAME,
                        "Still running in the system tray. Right-click the tray icon for options or to quit.",
                        self.windowIcon(),
                        5000,
                    )
                except Exception:
                    pass
        else:
            event.accept()
