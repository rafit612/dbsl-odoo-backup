/** @odoo-module **/
// ---------------------------------------------------------------------------
//  Dot BD Solutions Limited – Attendance Main Dashboard
//  OWL 2 Component for Odoo 18
// ---------------------------------------------------------------------------
import { Component, useState, onMounted } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";

export class AttendanceDashboard extends Component {
    static template = "dotbd_hr_zk_attendance_suite.AttendanceDashboard";
    static props = ["*"];

    setup() {
        this.action = useService("action");
        this.notification = useService("notification");

        const now = new Date();
        this.state = useState({
            loading: true,
            month: now.getMonth() + 1,   // 1-based
            year:  now.getFullYear(),
            device_id: false,
            work_location_id: false,
            department_id: false,
            employee_id:   false,

            devices: [],
            workLocations: [],
            departments:   [],
            allDepartments: [],  // full list, never filtered after init
            allEmployees:  [],   // full list, never filtered after init
            employees:     [],   // filtered list shown in dropdown

            empSearchText: '',
            empDropdownOpen: false,

            today: { total: 0, present: 0, absent: 0, on_leave: 0, late: 0, total_fine: 0.0, currency_symbol: '', late_enabled: false },
            roster: { enabled: false, rostered: 0, on_shift: 0, present: 0, missing: 0, off_schedule: 0, night: 0, flexible: 0 },
            review: { enabled: false, pending: 0 },
            days: [],
            month_name: "",
            calendar: [],

            today_holiday: '',
            upcoming_holidays: [],
            weekend_days: [4, 5],
            tolerance_minutes: 0,

            selected_employee: null,
            status_filter: null,   // 'present' | 'absent' | 'late' | 'leave' | null
            sort_by: null,         // 'top_present' | 'top_absent' | 'top_late' | 'top_leave' | null
            downloading: false,
            popup: null,           // active cell detail popup
        });

        onMounted(() => this._init());
    }

    // ── Lifecycle ─────────────────────────────────────────────────────────────
    async _init() {
        const filters = await rpc("/attendance/main/dashboard/filters", {});
        this.state.devices       = filters.devices        || [];
        this.state.workLocations = filters.work_locations || [];
        this.state.allDepartments = filters.departments   || [];
        this.state.departments    = filters.departments   || [];
        this.state.allEmployees   = filters.employees     || [];
        this.state.employees      = filters.employees     || [];
        await this._loadData();
    }

    async _loadData() {
        this.state.loading = true;
        try {
            const data = await rpc("/attendance/main/dashboard/data", {
                month:            this.state.month,
                year:             this.state.year,
                department_id:    this.state.department_id,
                employee_id:      this.state.employee_id,
                device_id:        this.state.device_id,
                work_location_id: this.state.work_location_id,
            });
            this.state.today      = data.today;
            this.state.roster     = data.roster || { enabled: false };
            this.state.review     = data.review || { enabled: false };
            this.state.days       = data.days;
            this.state.month_name = data.month_name;
            this.state.calendar   = data.calendar;
            this.state.today_holiday    = data.today_holiday    || '';
            this.state.upcoming_holidays = data.upcoming_holidays || [];
            this.state.weekend_days     = data.weekend_days     || [4, 5];
            this.state.tolerance_minutes = data.tolerance_minutes || 0;
        } finally {
            this.state.loading = false;
        }
    }

    // ── Greeting ──────────────────────────────────────────────────────────────
    get greeting() {
        const h = new Date().getHours();
        if (h < 12) return "Good Morning";
        if (h < 17) return "Good Afternoon";
        return "Good Evening";
    }

    // ── Open the Roster list filtered to today ─────────────────────────────────
    openRoster() {
        const today = new Date();
        const iso = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
        this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("Today's Roster"),
            res_model: "dotbd.roster.line",
            views: [[false, "list"], [false, "calendar"], [false, "form"]],
            domain: [["date", "=", iso]],
            target: "current",
        });
    }

    // ── Open the Missing-Punch Attendance Review page ──────────────────────────
    openReview() {
        this.action.doAction("dotbd_hr_zk_attendance_suite.action_hr_attendance_review");
    }

    get todayLabel() {
        return new Date().toLocaleDateString("en-US", {
            weekday: "long", year: "numeric", month: "long", day: "numeric",
        });
    }

    get monthlyPresentCount() {
        return this.state.calendar.filter(r => r.summary.P > 0).length;
    }
    get monthlyAbsentCount() {
        return this.state.calendar.filter(r => r.summary.A > 0).length;
    }
    get monthlyLateCount() {
        return this.state.calendar.filter(r => r.summary.Late > 0).length;
    }
    get monthlyLeaveCount() {
        return this.state.calendar.filter(r => r.summary.L > 0).length;
    }

    // ── Filter handlers ───────────────────────────────────────────────────────
    // Device and Work Location are two INDEPENDENT, combinable filters (some
    // companies use a biometric device per site, others use Odoo's standard
    // hr.work.location, some use both) — either or both can be active at
    // once, and Department/Employee narrow further underneath both.
    // Unlike Department, "device" isn't a static employee attribute — an
    // employee's device_ids is the list of devices they have EVER punched at
    // (from the filters payload), so that part of the cascade is based on
    // punch history rather than a fixed field.
    _employeeMatchesDevice(emp, deviceId) {
        if (!deviceId) return true;
        return !!(emp.device_ids && emp.device_ids.includes(deviceId));
    }

    _employeeMatchesWorkLocation(emp, locId) {
        if (!locId) return true;
        if (locId === -1) return !emp.work_location_id;
        return !!(emp.work_location_id && emp.work_location_id[0] === locId);
    }

    _employeeMatchesDept(emp, deptId) {
        if (!deptId) return true;
        if (deptId === -1) return !emp.department_id;
        return !!(emp.department_id && emp.department_id[0] === deptId);
    }

    _employeeMatchesBroaderFilters(emp) {
        return this._employeeMatchesDevice(emp, this.state.device_id)
            && this._employeeMatchesWorkLocation(emp, this.state.work_location_id);
    }

    _recomputeEmployeeOptions() {
        const deptId = this.state.department_id;
        this.state.employees = this.state.allEmployees.filter(
            e => this._employeeMatchesBroaderFilters(e) && this._employeeMatchesDept(e, deptId)
        );
    }

    _recomputeDepartmentOptions() {
        if (!this.state.device_id && !this.state.work_location_id) {
            this.state.departments = this.state.allDepartments;
            return;
        }
        // Departments that have at least one employee matching the current
        // Device/Work Location selection.
        const deptIdsAvailable = new Set(
            this.state.allEmployees
                .filter(e => this._employeeMatchesBroaderFilters(e))
                .map(e => (e.department_id ? e.department_id[0] : -1))
        );
        this.state.departments = this.state.allDepartments.filter(
            d => deptIdsAvailable.has(d.id)
        );
    }

    onDeviceChange(ev) {
        const val = ev.target.value;
        this.state.device_id = val ? parseInt(val) : false;
        // A broader selection resets the narrower filters below it (Device
        // and Work Location are siblings, so this does not reset the other).
        this.state.department_id = false;
        this.state.employee_id = false;
        this.state.empSearchText = '';
        this._recomputeDepartmentOptions();
        this._recomputeEmployeeOptions();
        this._loadData();
    }

    onWorkLocationChange(ev) {
        const val = ev.target.value;
        this.state.work_location_id = val ? parseInt(val) : false;
        this.state.department_id = false;
        this.state.employee_id = false;
        this.state.empSearchText = '';
        this._recomputeDepartmentOptions();
        this._recomputeEmployeeOptions();
        this._loadData();
    }

    onDeptChange(ev) {
        const val = ev.target.value;
        this.state.department_id = val ? parseInt(val) : false;
        this.state.employee_id = false;
        this.state.empSearchText = '';
        this._recomputeEmployeeOptions();
        this._loadData();
    }

    onEmpChange(ev) {
        this.state.employee_id = ev.target.value ? parseInt(ev.target.value) : false;
        this._loadData();
    }

    // ── Employee searchable dropdown ────────────────────────────────────────
    get filteredEmployeeOptions() {
        const q = (this.state.empSearchText || '').trim().toLowerCase();
        if (!q) return this.state.employees;
        return this.state.employees.filter(e => {
            const name = (e.name || '').toLowerCase();
            const code = (e.device_id_num || '').toLowerCase();
            return name.includes(q) || code.includes(q);
        });
    }

    get selectedEmployeeLabel() {
        if (!this.state.employee_id) return 'All Employees';
        const emp = this.state.allEmployees.find(e => e.id === this.state.employee_id);
        if (!emp) return 'All Employees';
        return emp.device_id_num ? `${emp.name} [ID: ${emp.device_id_num}]` : emp.name;
    }

    onEmpSearchFocus() {
        this.state.empDropdownOpen = true;
    }

    onEmpSearchInput(ev) {
        this.state.empSearchText = ev.target.value;
        this.state.empDropdownOpen = true;
    }

    onEmpSearchBlur() {
        // Delay so a click on a dropdown option registers before it closes.
        setTimeout(() => { this.state.empDropdownOpen = false; }, 200);
    }

    onEmpPick(empId) {
        this.state.employee_id = empId || false;
        this.state.empSearchText = '';
        this.state.empDropdownOpen = false;
        this._loadData();
    }

    onMonthChange(ev) {
        this.state.month = parseInt(ev.target.value);
        this._loadData();
    }

    onYearChange(ev) {
        this.state.year = parseInt(ev.target.value);
        this._loadData();
    }

    // ── Status filter + sort ──────────────────────────────────────────────────
    get filteredCalendar() {
        let rows = this.state.calendar;

        // Filter by today's status chip
        const f = this.state.status_filter;
        if (f) {
            rows = rows.filter(row => {
                if (f === 'present') return row.summary.P > 0;
                if (f === 'absent')  return row.summary.A > 0;
                if (f === 'late')    return row.summary.Late > 0;
                if (f === 'leave')   return row.summary.L > 0;
                return true;
            });
        }

        // Sort by top ranking
        const s = this.state.sort_by;
        if (s) {
            const key = s === 'top_present' ? 'P'
                      : s === 'top_absent'  ? 'A'
                      : s === 'top_late'    ? 'Late'
                      : s === 'top_leave'   ? 'L' : null;
            if (key) {
                rows = [...rows].sort((a, b) => b.summary[key] - a.summary[key]);
            }
        }

        return rows;
    }

    onStatusFilter(status) {
        this.state.status_filter = this.state.status_filter === status ? null : status;
        this.state.selected_employee = null;
    }

    onSortBy(sort) {
        this.state.sort_by = this.state.sort_by === sort ? null : sort;
        this.state.selected_employee = null;
    }

    // ── Employee selection ────────────────────────────────────────────────────
    onEmployeeSelect(empRow) {
        if (this.state.selected_employee &&
            this.state.selected_employee.employee_id === empRow.employee_id) {
            this.state.selected_employee = null;  // deselect on second click
        } else {
            this.state.selected_employee = empRow;
        }
    }

    // ── Cell Popup ────────────────────────────────────────────────────────────
    onCellClick(empRow, dayObj) {
        // Skip future/weekend/holiday cells with no data
        if (!dayObj.cell_text) return;
        const d = dayObj;
        const workedH = Math.floor(d.worked_hours || 0);
        const workedM = Math.round(((d.worked_hours || 0) - workedH) * 60);
        const cellLabels = { 'A': 'Absent', 'W': 'Weekend', 'H': 'Public Holiday' };
        this.state.popup = {
            employee_name: empRow.employee_name,
            date_label: `${d.day_name} ${d.day}`,
            cell_text: d.cell_text,
            check_in: d.check_in || '',
            check_out: d.check_out || '',
            worked_label: d.worked_hours ? `${workedH}h ${workedM.toString().padStart(2, '0')}m` : '—',
            late_minutes: d.late_minutes || 0,
            tolerance: this.state.tolerance_minutes || 0,
            leave_type: d.leave_type || '',
            leave_desc: d.leave_desc || '',
            cell_text_label: cellLabels[d.cell_text] || d.cell_text,
        };
    }

    onPopupClose() {
        this.state.popup = null;
    }

    // ── Download ──────────────────────────────────────────────────────────────
    async onDownloadExcel() {
        // Check if a report generation is already running for this user
        try {
            const status = await rpc("/attendance/export/status", {});
            if (status && status.running) {
                this.notification.add(
                    _t("Your attendance report is being processed in the background. Please wait for it to complete before starting a new download."),
                    { type: "warning", title: _t("Download In Progress"), sticky: false }
                );
                return;
            }
        } catch (_e) {
            // If status check fails, allow the user to proceed normally
        }

        // Open the sheet wizard pre-filled with the filters on screen, so the
        // downloaded file matches what the dashboard is showing.
        const context = {
            default_month: String(this.state.month),
            default_year:  this.state.year,
        };
        if (this.state.device_id) {
            context.default_device_ids = [this.state.device_id];
        }
        if (this.state.work_location_id && this.state.work_location_id > 0) {
            context.default_work_location_ids = [this.state.work_location_id];
        }
        if (this.state.department_id) {
            context.default_department_ids = [this.state.department_id];
        }
        if (this.state.employee_id) {
            context.default_employee_ids = [this.state.employee_id];
        }

        this.state.downloading = true;
        try {
            await this.action.doAction({
                type:      "ir.actions.act_window",
                res_model: "employee.attendance.sheet.wizard",
                views:     [[false, "form"]],
                target:    "new",
                context,
            });
        } finally {
            this.state.downloading = false;
        }
    }
}

registry.category("actions").add("attendance_main_dashboard", AttendanceDashboard);
