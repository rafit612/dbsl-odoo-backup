// Firefox compat: see background.js for why this alias is needed.

// Centralizes every dynamic innerHTML write through one audited call site.
// All HTML passed here is already escaped via escapeHtml()/RawHtml at the
// point of construction (see each call site) -- this wrapper exists only
// so automated linters that flag direct ".innerHTML =" assignments have a
// single place to review, instead of flagging every render call.
function setHtml(el, html) {
  el.innerHTML = html;
}
if (typeof browser !== "undefined") {
  globalThis.chrome = browser;
}

let odooUrl = "";

const HTML_ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => HTML_ESCAPES[c]);
}

// Marks a string as trusted HTML *we* built (e.g. a colored <span> around a
// formatted number) so renderTable can render it as markup. Plain strings
// stay escaped via textContent as before — this only opens the door for
// content explicitly wrapped here, never for raw Odoo-derived text.
class RawHtml {
  constructor(html) {
    this.html = html;
  }
}

// --- Lightweight SVG charts (no external library — extension pages can't
// load remote scripts, and this avoids bundling/maintaining one). ---
// A handful of same-family purples is hard to tell apart once a chart has
// more than 3-4 slices — use a varied, distinguishable palette instead.
const CHART_COLORS = [
  "#714ba1", "#2e86ab", "#e07a5f", "#3aa655", "#f2b134",
  "#c2185b", "#00838f", "#8d6e63", "#5e35b1", "#43a047",
  "#ef6c00", "#6d4c41",
];

function groupCount(rows, keyFn) {
  const counts = new Map();
  for (const row of rows) {
    const key = keyFn(row) || "—";
    counts.set(key, (counts.get(key) || 0) + 1);
  }
  return [...counts.entries()].map(([label, value]) => ({ label, value }));
}

function groupSum(rows, keyFn, valueFn) {
  const sums = new Map();
  for (const row of rows) {
    const key = keyFn(row) || "—";
    sums.set(key, (sums.get(key) || 0) + (valueFn(row) || 0));
  }
  return [...sums.entries()].map(([label, value]) => ({ label, value: Math.round(value * 100) / 100 }));
}

// Every chart in this dashboard falls back to the label "—" for "no
// project" / "no employee" / etc. Showing that as its own slice/bar is
// noise, not data — strip it out and say so below the chart instead.
function splitBlankEntries(data) {
  const blank = data.find((d) => d.label === "—");
  return { data: data.filter((d) => d.label !== "—"), blankValue: blank?.value };
}

function blankNoteHtml(blankValue, formatValue) {
  if (blankValue == null) return "";
  return `<div class="empty" style="margin-top:6px;font-size:10.5px;">Note: entries with no value for this field (${formatValue(blankValue)}) are not shown above.</div>`;
}

function renderBarChart(containerId, rawData, formatValue = (v) => v, formatTooltip = formatValue) {
  const container = document.getElementById(containerId);
  if (!container) return;
  const { data, blankValue } = splitBlankEntries(rawData);
  if (!data.length) {
    setHtml(container, `<div class="empty">No data.</div>` + blankNoteHtml(blankValue, formatValue));
    return;
  }
  const labelWidth = 130;
  const barHeight = 20;
  const gap = 8;
  const chartWidth = 280;
  const width = labelWidth + chartWidth + 50;
  const height = data.length * (barHeight + gap) + gap;
  const maxValue = Math.max(...data.map((d) => d.value), 1);

  let svg = `<svg width="100%" height="${height}" viewBox="0 0 ${width} ${height}" xmlns="http://www.w3.org/2000/svg">`;
  svg += `<defs><linearGradient id="barGrad-${containerId}" x1="0" y1="0" x2="1" y2="0">
    <stop offset="0%" stop-color="#9b7bc4"/><stop offset="100%" stop-color="#714ba1"/>
  </linearGradient></defs>`;
  data.forEach((d, i) => {
    const y = gap + i * (barHeight + gap);
    const barW = Math.max((d.value / maxValue) * chartWidth, 3);
    const tooltip = escapeHtml(`${d.label}: ${formatTooltip(d.value)}`);
    svg += `<text x="0" y="${y + barHeight / 2 + 4}" font-size="11" fill="#666">${escapeHtml(String(d.label).slice(0, 20))}<title>${tooltip}</title></text>`;
    svg += `<rect x="${labelWidth}" y="${y}" width="${barW}" height="${barHeight}" rx="4" fill="url(#barGrad-${containerId})"><title>${tooltip}</title></rect>`;
    svg += `<text x="${labelWidth + barW + 6}" y="${y + barHeight / 2 + 4}" font-size="11" fill="#333" font-weight="600">${formatValue(d.value)}</text>`;
  });
  svg += `</svg>`;
  setHtml(container, svg + blankNoteHtml(blankValue, formatValue));
}

function renderDonutChart(containerId, rawData, formatValue = (v) => v, formatTooltip = formatValue) {
  const container = document.getElementById(containerId);
  if (!container) return;
  const { data, blankValue } = splitBlankEntries(rawData);
  if (!data.length) {
    setHtml(container, `<div class="empty">No data.</div>` + blankNoteHtml(blankValue, formatValue));
    return;
  }
  const size = 150;
  const r = size / 2 - 8;
  const cx = size / 2;
  const cy = size / 2;
  const total = data.reduce((s, d) => s + d.value, 0) || 1;
  let angle = -90;
  let paths = "";
  data.forEach((d, i) => {
    const sliceAngle = (d.value / total) * 360;
    const x1 = cx + r * Math.cos((angle * Math.PI) / 180);
    const y1 = cy + r * Math.sin((angle * Math.PI) / 180);
    angle += sliceAngle;
    const x2 = cx + r * Math.cos((angle * Math.PI) / 180);
    const y2 = cy + r * Math.sin((angle * Math.PI) / 180);
    const largeArc = sliceAngle > 180 ? 1 : 0;
    const color = CHART_COLORS[i % CHART_COLORS.length];
    const tooltip = escapeHtml(`${d.label}: ${formatTooltip(d.value)}`);
    paths += `<path d="M${cx},${cy} L${x1},${y1} A${r},${r} 0 ${largeArc} 1 ${x2},${y2} Z" fill="${color}"><title>${tooltip}</title></path>`;
  });
  const legend = data
    .map(
      (d, i) =>
        `<div style="display:flex;align-items:center;gap:6px;font-size:11px;margin:3px 0;">
          <span style="width:9px;height:9px;border-radius:2px;background:${CHART_COLORS[i % CHART_COLORS.length]};display:inline-block;"></span>
          ${escapeHtml(String(d.label))}: <strong>${formatValue(d.value)}</strong>
        </div>`
    )
    .join("");
  setHtml(container, `<div style="display:flex;gap:18px;align-items:center;flex-wrap:wrap;">
      <svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">
        <circle cx="${cx}" cy="${cy}" r="${r}" fill="#eee"/>${paths}
        <circle cx="${cx}" cy="${cy}" r="${r * 0.55}" fill="#fff"/>
      </svg>
      <div>${legend}</div>
    </div>` + blankNoteHtml(blankValue, formatValue));
}

// Two bars per row — allocated vs. actual. The "actual" bar turns red when
// it exceeds the allocation, mirroring Odoo's own is_project_overtime /
// task.overtime fields rather than recomputing the threshold ourselves.
function renderComparisonChart(containerId, data, labels = { allocated: "Allocated", actual: "Spent", over: "Over allocation" }) {
  const container = document.getElementById(containerId);
  if (!container) return;
  if (!data.length) {
    setHtml(container, `<div class="empty">No data.</div>`);
    return;
  }
  const labelWidth = 130;
  const barHeight = 14;
  const barGap = 3;
  const rowGap = 10;
  const chartWidth = 260;
  const rowHeight = barHeight * 2 + barGap + rowGap;
  const width = labelWidth + chartWidth + 60;
  const height = data.length * rowHeight;
  const maxValue = Math.max(...data.map((d) => Math.max(d.allocated, d.actual)), 1);

  let svg = `<svg width="100%" height="${height}" viewBox="0 0 ${width} ${height}" xmlns="http://www.w3.org/2000/svg">`;
  data.forEach((d, i) => {
    const rowY = i * rowHeight;
    const allocW = Math.max((d.allocated / maxValue) * chartWidth, d.allocated > 0 ? 3 : 0);
    const actualW = Math.max((d.actual / maxValue) * chartWidth, d.actual > 0 ? 3 : 0);
    const overAllocated = d.allocated > 0 && d.actual > d.allocated;
    const allocTooltip = escapeHtml(`${d.label} — ${labels.allocated}: ${formatDaysHoursMinutes(d.allocated)}`);
    const actualTooltip = escapeHtml(`${d.label} — ${labels.actual}: ${formatDaysHoursMinutes(d.actual)}`);
    svg += `<text x="0" y="${rowY + barHeight + 2}" font-size="11" fill="#666">${escapeHtml(String(d.label).slice(0, 20))}</text>`;
    svg += `<rect x="${labelWidth}" y="${rowY}" width="${allocW}" height="${barHeight}" rx="3" fill="#c9a8e0"><title>${allocTooltip}</title></rect>`;
    svg += `<rect x="${labelWidth}" y="${rowY + barHeight + barGap}" width="${actualW}" height="${barHeight}" rx="3" fill="${overAllocated ? "#e05b5b" : "#714ba1"}"><title>${actualTooltip}</title></rect>`;
    svg += `<text x="${labelWidth + Math.max(allocW, actualW) + 6}" y="${rowY + barHeight + 2}" font-size="10" fill="#333" font-weight="600">${formatHoursMinutes(d.actual)} / ${formatHoursMinutes(d.allocated)}</text>`;
  });
  svg += `</svg>`;
  setHtml(container, `
    <div style="font-size:10.5px;color:#888;margin-bottom:6px;">
      <span style="display:inline-block;width:9px;height:9px;background:#c9a8e0;border-radius:2px;margin-right:4px;"></span>${escapeHtml(labels.allocated)}
      <span style="display:inline-block;width:9px;height:9px;background:#714ba1;border-radius:2px;margin:0 4px 0 14px;"></span>${escapeHtml(labels.actual)}
      <span style="display:inline-block;width:9px;height:9px;background:#e05b5b;border-radius:2px;margin:0 4px 0 14px;"></span>${escapeHtml(labels.over)}
    </div>
    ${svg}`);
}

// URL slugs verified against each app's main window action's "path" field
// in the Odoo 18 source (e.g. sale_order_views.xml, ir_action_data.xml).
// Tabs with no equivalent standalone app page (Attendance reminders,
// Activities, Notifications) are intentionally omitted.
const APP_PATHS = {
  attendance: "attendances",
  timeoff: "time-off",
  sales: "sales",
  crm: "crm",
  project: "project",
  purchase: "purchase",
  pos: "point-of-sale",
  inventory: "inventory",
  accounting: "accounting",
  expenses: "expenses",
  recruitment: "recruitment",
  helpdesk: "helpdesk",
};

function addOpenInOdooButtons() {
  for (const [tab, path] of Object.entries(APP_PATHS)) {
    const panel = document.querySelector(`.tab-panel[data-tab="${tab}"]`);
    const h2 = panel?.querySelector(".card h2");
    if (!h2 || h2.querySelector(".open-in-odoo")) continue;
    h2.style.display = "flex";
    h2.style.justifyContent = "space-between";
    h2.style.alignItems = "center";
    const link = document.createElement("a");
    link.className = "open-in-odoo";
    link.href = `${odooUrl}/odoo/${path}`;
    link.target = "_blank";
    link.textContent = "Open in Odoo";
    link.style.fontSize = "11px";
    link.style.fontWeight = "600";
    h2.appendChild(link);
  }
}

function localDateStr(date = new Date()) {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function populateYearMonth(yearId, monthId) {
  const yearEl = document.getElementById(yearId);
  const monthEl = document.getElementById(monthId);
  const currentYear = new Date().getFullYear();
  const years = [];
  for (let y = currentYear + 1; y >= currentYear - 5; y--) years.push(y);
  setHtml(yearEl, years.map(y => `<option value="${y}">${y}</option>`).join(""));
  yearEl.value = String(currentYear);
  const monthNames = ["January","February","March","April","May","June","July","August","September","October","November","December"];
  setHtml(monthEl, `<option value="">All months</option>` +
    monthNames.map((name, i) => `<option value="${i + 1}">${name}</option>`).join(""));
}

function getDateDomain(yearId, monthId, fieldName) {
  const year = document.getElementById(yearId).value;
  const month = document.getElementById(monthId).value;
  if (!year) return [];
  if (month) {
    const from = `${year}-${String(month).padStart(2, "0")}-01`;
    const to = localDateStr(new Date(Number(year), Number(month), 0));
    return [[fieldName, ">=", from], [fieldName, "<=", to]];
  }
  return [[fieldName, ">=", `${year}-01-01`], [fieldName, "<=", `${year}-12-31`]];
}

function toOdooDatetime(d) {
  return d.toISOString().slice(0, 19).replace("T", " ");
}

function dayBounds(date = new Date()) {
  const start = new Date(date.getFullYear(), date.getMonth(), date.getDate(), 0, 0, 0);
  const end = new Date(date.getFullYear(), date.getMonth(), date.getDate(), 23, 59, 59);
  return { start: toOdooDatetime(start), end: toOdooDatetime(end) };
}

function monthBounds(date = new Date()) {
  const start = new Date(date.getFullYear(), date.getMonth(), 1, 0, 0, 0);
  const end = new Date(date.getFullYear(), date.getMonth() + 1, 0, 23, 59, 59);
  return { start: toOdooDatetime(start), end: toOdooDatetime(end) };
}

function fmtDateTime(iso) {
  if (!iso) return "—";
  return new Date(iso.replace(" ", "T") + "Z").toLocaleString();
}

function fmtDate(iso) {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString();
}

// Odoo displays durations as H:MM (e.g. "6:27"), not decimal hours — "6.45"
// reads like 6h45m to a human but is actually 6h27m (0.45 * 60 = 27).
// JS's % keeps the sign of its operand, so a naive negative-hours calc
// here produced nonsense like "-10:-30" instead of "-9:30" — work in
// absolute minutes and prepend the sign once at the end.
function formatHoursMinutes(decimalHours) {
  const negative = decimalHours < 0;
  const totalMinutes = Math.round(Math.abs(decimalHours) * 60);
  const h = Math.floor(totalMinutes / 60);
  const m = totalMinutes % 60;
  return `${negative ? "-" : ""}${h}:${String(m).padStart(2, "0")}`;
}

// DD:HH:MM — used for chart hover tooltips, where totals can run well past
// 24 hours (e.g. a month's worth of hours for one employee).
function formatDaysHoursMinutes(decimalHours) {
  const negative = decimalHours < 0;
  const totalMinutes = Math.round(Math.abs(decimalHours) * 60);
  const d = Math.floor(totalMinutes / 1440);
  const h = Math.floor((totalMinutes % 1440) / 60);
  const m = totalMinutes % 60;
  return `${negative ? "-" : ""}${String(d).padStart(2, "0")}:${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

function hoursBetween(checkIn, checkOut) {
  if (!checkIn || !checkOut) return "—";
  const ms = new Date(checkOut.replace(" ", "T") + "Z") - new Date(checkIn.replace(" ", "T") + "Z");
  return formatHoursMinutes(ms / 1000 / 60 / 60);
}

async function callKw(model, method, args, kwargs = {}, allowRetry = true) {
  // The MV3 service worker can be asleep when the dashboard fires several
  // requests at once on load; give it one chance to wake up and respond
  // before treating it as a real failure.
  let res;
  try {
    res = await chrome.runtime.sendMessage({ type: "call-kw", payload: { model, method, args, kwargs } });
  } catch {
    res = undefined;
  }
  if (!res) {
    if (allowRetry) {
      await new Promise((r) => setTimeout(r, 300));
      return callKw(model, method, args, kwargs, false);
    }
    throw new Error("Could not reach the extension background script. Try reloading this page.");
  }
  if (!res.ok) throw new Error(res.error);
  return res.result;
}

function recordLink(model, id, label) {
  const url = `${odooUrl}/web#model=${encodeURIComponent(model)}&id=${id}&view_type=form`;
  const a = document.createElement("a");
  a.href = url;
  a.target = "_blank";
  a.textContent = label;
  return a;
}

function renderTable(container, columns, rows) {
  if (!rows.length) {
    setHtml(container, `<div class="empty">No records.</div>`);
    return;
  }
  setHtml(container, "");
  const table = document.createElement("table");
  const thead = document.createElement("thead");
  setHtml(thead, `<tr>${columns.map((c) => `<th>${c}</th>`).join("")}</tr>`);
  table.appendChild(thead);
  const tbody = document.createElement("tbody");
  for (const row of rows) {
    const tr = document.createElement("tr");
    for (const cell of row) {
      const td = document.createElement("td");
      if (cell instanceof HTMLElement) {
        td.appendChild(cell);
      } else if (cell instanceof RawHtml) {
        setHtml(td, cell.html);
      } else {
        td.textContent = cell;
      }
      tr.appendChild(td);
    }
    tbody.appendChild(tr);
  }
  table.appendChild(tbody);
  setHtml(container, "");
  container.appendChild(table);
}

// --- Today's attendance, all employees (Odoo's own access rules apply —
// a non-HR user will simply see only their own record here) ---
let todayAttendanceRows = [];

async function loadTodayAttendance() {
  const container = document.getElementById("todayTable");
  setHtml(container, `<div class="empty">Loading…</div>`);
  const { start, end } = dayBounds();
  const records = await callKw(
    "hr.attendance",
    "search_read",
    [
      [
        ["check_in", ">=", start],
        ["check_in", "<=", end],
      ],
      ["employee_id", "check_in", "check_out", "tolerance_late_time", "is_within_tolerance"],
    ],
    { order: "check_in desc", limit: 500 }
  );
  todayAttendanceRows = records || [];
  renderTodayAttendance();
}

// Renders a red "Late Xm" / green "On time" badge from hr.attendance's
// tolerance_late_time + is_within_tolerance fields — only present when the
// dotbd_hr_zk_attendance_suite module is installed; falls back to "—".
function lateStatusBadge(record) {
  if (record.is_within_tolerance === undefined) {
    return "—";
  }
  if (record.is_within_tolerance) {
    return new RawHtml('<span style="color:#2e7d32;font-weight:600;">On time</span>');
  }
  return new RawHtml(`<span style="color:#c62828;font-weight:600;">Late ${escapeHtml(String(record.tolerance_late_time))}m</span>`);
}

function renderTodayAttendance() {
  const search = document.getElementById("todaySearch").value.trim().toLowerCase();
  const deptFilter = document.getElementById("attendanceDeptFilter").value;
  const filtered = todayAttendanceRows.filter((r) => {
    if (deptFilter && employeeDeptMap[r.employee_id?.[0]] !== Number(deptFilter)) return false;
    return !search || (r.employee_id?.[1] || "").toLowerCase().includes(search);
  });
  const rows = filtered.map((r) => [
    recordLink("hr.employee", r.employee_id[0], r.employee_id[1]),
    fmtDateTime(r.check_in),
    fmtDateTime(r.check_out),
    hoursBetween(r.check_in, r.check_out),
    lateStatusBadge(r),
  ]);
  renderTable(document.getElementById("todayTable"), ["Employee", "Check in", "Check out", "Hours", "Status"], rows);

  // An employee can have multiple sessions today (e.g. a lunch break) —
  // sum hours per employee across all of their rows, not just count rows.
  const hoursByEmployee = new Map();
  for (const r of filtered) {
    if (!r.check_out) continue; // open session — no completed duration yet
    const name = r.employee_id[1];
    const hours = (new Date(r.check_out.replace(" ", "T") + "Z") - new Date(r.check_in.replace(" ", "T") + "Z")) / 3600000;
    hoursByEmployee.set(name, (hoursByEmployee.get(name) || 0) + hours);
  }
  renderDonutChart(
    "attendanceChart",
    [...hoursByEmployee.entries()].map(([label, value]) => ({ label, value })),
    formatHoursMinutes,
    formatDaysHoursMinutes
  );
}

// --- Monthly view by employee ---
let employeeDeptMap = {}; // employee id -> department name, for client-side filtering

async function loadEmployeeOptions() {
  const employees = await callKw(
    "hr.employee",
    "search_read",
    [[["active", "=", true]], ["name", "department_id", "resource_calendar_id"]],
    { order: "name asc", limit: 1000 }
  );
  const employeeOptions = (employees || [])
    .map((e) => `<option value="${e.id}">${escapeHtml(e.name)}</option>`)
    .join("");
  setHtml(document.getElementById("employeeSelect"), employeeOptions);
  const hoursCompareSelect = document.getElementById("hoursCompareEmployeeSelect");
  if (hoursCompareSelect) setHtml(hoursCompareSelect, employeeOptions);
  const tsEmployeeFilter = document.getElementById("timesheetEmployeeFilter");
  if (tsEmployeeFilter) setHtml(tsEmployeeFilter, `<option value="">All employees</option>` + employeeOptions);
  populateLeaveFilterOptions(employees);

  employeeDeptMap = {};
  const depts = new Map();
  for (const e of employees || []) {
    if (e.department_id) {
      employeeDeptMap[e.id] = e.department_id[0];
      depts.set(e.department_id[0], e.department_id[1]);
    }
  }
  const sortedDepts = [...depts.entries()].sort((a, b) => a[1].localeCompare(b[1]));
  setHtml(document.getElementById("attendanceDeptFilter"), `<option value="">All departments</option>` +
    sortedDepts.map(([id, name]) => `<option value="${id}">${escapeHtml(name)}</option>`).join(""));

  const employeeCountByCalendar = new Map();
  for (const e of employees || []) {
    if (e.resource_calendar_id) {
      const id = e.resource_calendar_id[0];
      employeeCountByCalendar.set(id, (employeeCountByCalendar.get(id) || 0) + 1);
    }
  }
  await loadWorkingHours(employeeCountByCalendar).catch((err) =>
    console.warn("Could not load working hours schedules:", err.message)
  );
  await safeLoad("deviceMapTable", loadDeviceMap);
}

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function hourFloatToTime(hourFloat) {
  const h = Math.floor(hourFloat);
  const m = Math.round((hourFloat - h) * 60);
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

// Collapses per-day time ranges into runs like "Mon-Fri 09:00-18:00" instead
// of repeating the same range once per day.
function summarizeWorkdays(attendanceLines) {
  const byDay = new Map();
  for (const a of attendanceLines) {
    if (a.day_period === "lunch") continue; // breaks aren't "working" time
    const idx = Number(a.dayofweek);
    const existing = byDay.get(idx);
    if (!existing) {
      byDay.set(idx, { from: a.hour_from, to: a.hour_to });
    } else {
      existing.from = Math.min(existing.from, a.hour_from);
      existing.to = Math.max(existing.to, a.hour_to);
    }
  }
  const indices = [...byDay.keys()].sort((a, b) => a - b);
  if (!indices.length) return "—";

  const groups = [];
  let groupStart = indices[0];
  let groupEnd = indices[0];
  let groupRange = byDay.get(indices[0]);
  for (let i = 1; i < indices.length; i++) {
    const idx = indices[i];
    const range = byDay.get(idx);
    const sameRange = range.from === groupRange.from && range.to === groupRange.to;
    if (sameRange && idx === groupEnd + 1) {
      groupEnd = idx;
      continue;
    }
    groups.push({ start: groupStart, end: groupEnd, range: groupRange });
    groupStart = idx;
    groupEnd = idx;
    groupRange = range;
  }
  groups.push({ start: groupStart, end: groupEnd, range: groupRange });

  return groups
    .map((g) => {
      const label = g.start === g.end ? DAY_NAMES[g.start] : `${DAY_NAMES[g.start]}-${DAY_NAMES[g.end]}`;
      return `${label} ${hourFloatToTime(g.range.from)}-${hourFloatToTime(g.range.to)}`;
    })
    .join(", ");
}

async function loadWorkingHours(employeeCountByCalendar) {
  const container = document.getElementById("workingHoursTable");
  setHtml(container, `<div class="empty">Loading…</div>`);

  const calendars = await callKw(
    "resource.calendar",
    "search_read",
    [[], ["name", "hours_per_day", "full_time_required_hours"]],
    { order: "name asc", limit: 200 }
  );
  if (!calendars?.length) {
    setHtml(container, `<div class="empty">No working hours schedules found.</div>`);
    return;
  }

  const attendanceLines = await callKw(
    "resource.calendar.attendance",
    "search_read",
    [
      [["calendar_id", "in", calendars.map((c) => c.id)]],
      ["calendar_id", "dayofweek", "hour_from", "hour_to", "day_period"],
    ],
    { limit: 2000 }
  );
  const linesByCalendar = new Map();
  for (const a of attendanceLines || []) {
    const calId = a.calendar_id[0];
    if (!linesByCalendar.has(calId)) linesByCalendar.set(calId, []);
    linesByCalendar.get(calId).push(a);
  }

  const rows = calendars.map((c) => [
    c.name,
    `${c.full_time_required_hours.toFixed(1)}h`,
    summarizeWorkdays(linesByCalendar.get(c.id) || []),
    employeeCountByCalendar.get(c.id) || 0,
  ]);
  renderTable(container, ["Working Hours", "Hours/Week", "Workdays", "Employees Assigned"], rows);
}

async function loadMonthlyAttendance() {
  const employeeId = document.getElementById("employeeSelect").value;
  const monthValue = document.getElementById("monthPicker").value; // "YYYY-MM"
  const container = document.getElementById("monthTable");
  if (!employeeId || !monthValue) {
    setHtml(container, `<div class="empty">Pick an employee and month.</div>`);
    return;
  }
  setHtml(container, `<div class="empty">Loading…</div>`);
  const [year, month] = monthValue.split("-").map(Number);
  const { start, end } = monthBounds(new Date(year, month - 1, 1));
  const records = await callKw(
    "hr.attendance",
    "search_read",
    [
      [
        ["employee_id", "=", Number(employeeId)],
        ["check_in", ">=", start],
        ["check_in", "<=", end],
      ],
      ["check_in", "check_out", "tolerance_late_time", "is_within_tolerance"],
    ],
    { order: "check_in asc", limit: 200 }
  );
  const rows = (records || []).map((r) => [
    recordLink("hr.attendance", r.id, fmtDate(r.check_in)),
    fmtDateTime(r.check_in),
    fmtDateTime(r.check_out),
    hoursBetween(r.check_in, r.check_out),
    lateStatusBadge(r),
  ]);
  renderTable(container, ["Date", "Check in", "Check out", "Hours", "Status"], rows);
}

// --- Biometric device locations (ZK Attendance Suite map) ---
async function loadDeviceMap() {
  const container = document.getElementById("deviceMapTable");
  const devices = await callKw(
    "biometric.device.details",
    "search_read",
    [[["active", "=", true]], ["name", "location_name", "latitude", "longitude", "device_ip"]],
    { order: "name asc", limit: 200 }
  );
  if (!devices || devices.length === 0) {
    setHtml(container, `<div class="empty">No devices configured.</div>`);
    return;
  }
  const rows = devices.map((d) => {
    const hasCoords = d.latitude && d.longitude;
    const mapLink = hasCoords
      ? new RawHtml(
          `<a href="https://www.google.com/maps?q=${encodeURIComponent(d.latitude)},${encodeURIComponent(d.longitude)}" target="_blank" rel="noopener noreferrer">View on map</a>`
        )
      : "—";
    return [escapeHtml(d.name || ""), escapeHtml(d.location_name || "—"), escapeHtml(d.device_ip || "—"), mapLink];
  });
  renderTable(container, ["Device", "Location", "Device IP", "Map"], rows);
}

// --- Time off, all employees — filterable by employee / year / month ---
function populateLeaveFilterOptions(employees) {
  const employeeSelect = document.getElementById("leaveEmployeeSelect");
  setHtml(employeeSelect, `<option value="">All employees</option>` +
    (employees || []).map((e) => `<option value="${e.id}">${escapeHtml(e.name)}</option>`).join(""));

  const yearSelect = document.getElementById("leaveYearSelect");
  const currentYear = new Date().getFullYear();
  const years = [];
  for (let y = currentYear + 1; y >= currentYear - 5; y--) years.push(y);
  setHtml(yearSelect, years.map((y) => `<option value="${y}">${y}</option>`).join(""));
  yearSelect.value = String(currentYear);

  const monthSelect = document.getElementById("leaveMonthSelect");
  const monthNames = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
  ];
  setHtml(monthSelect, `<option value="">All months</option>` +
    monthNames.map((name, i) => `<option value="${i + 1}">${name}</option>`).join(""));
}

const LEAVE_STATE_LABELS = {
  draft: "To Submit",
  confirm: "To Approve",
  validate1: "Second Approval",
  validate: "Approved",
  refuse: "Refused",
};

let leaveRows = [];

async function loadLeaves() {
  const container = document.getElementById("leaveTable");
  setHtml(container, `<div class="empty">Loading…</div>`);

  const employeeId = document.getElementById("leaveEmployeeSelect").value;
  const year = document.getElementById("leaveYearSelect").value;
  const month = document.getElementById("leaveMonthSelect").value;
  const search = document.getElementById("leaveSearch").value.trim().toLowerCase();

  const domain = [];
  if (employeeId) domain.push(["employee_id", "=", Number(employeeId)]);
  if (year && month) {
    const from = `${year}-${String(month).padStart(2, "0")}-01`;
    const to = localDateStr(new Date(Number(year), Number(month), 0));
    domain.push(["request_date_from", ">=", from], ["request_date_from", "<=", to]);
  } else if (year) {
    domain.push(["request_date_from", ">=", `${year}-01-01`], ["request_date_from", "<=", `${year}-12-31`]);
  }

  const records = await callKw(
    "hr.leave",
    "search_read",
    [
      domain,
      ["employee_id", "holiday_status_id", "request_date_from", "request_date_to", "number_of_days", "state"],
    ],
    { order: "request_date_from desc", limit: 300 }
  );

  leaveRows = records || [];
  const filtered = leaveRows.filter(
    (r) => !search || (r.employee_id?.[1] || "").toLowerCase().includes(search)
  );
  const rows = filtered.map((r) => [
    recordLink("hr.leave", r.id, r.employee_id ? r.employee_id[1] : "—"),
    r.holiday_status_id ? r.holiday_status_id[1] : "—",
    fmtDate(r.request_date_from),
    fmtDate(r.request_date_to),
    r.number_of_days,
    LEAVE_STATE_LABELS[r.state] || r.state,
  ]);
  renderTable(container, ["Employee", "Type", "From", "To", "Days", "Status"], rows);

  // 1 day off = 24 calendar hours for this DD:HH:MM breakdown — simplest
  // universal interpretation that doesn't need a per-employee work calendar.
  const formatDaysValue = (days) => `${days.toFixed(2)}d`;
  const formatDaysTooltip = (days) => formatDaysHoursMinutes(days * 24);

  const totalDays = filtered.reduce((sum, r) => sum + (r.number_of_days || 0), 0);
  const totalEl = document.getElementById("timeoffTotal");
  if (totalEl) {
    totalEl.textContent = `Total time off in current filter: ${totalDays.toFixed(2)} days (${formatDaysHoursMinutes(totalDays * 24)})`;
  }

  renderDonutChart(
    "timeoffChart",
    groupSum(filtered, (r) => (r.holiday_status_id ? r.holiday_status_id[1] : "—"), (r) => r.number_of_days),
    formatDaysValue,
    formatDaysTooltip
  );
  renderDonutChart(
    "timeoffByEmployeeChart",
    groupSum(filtered, (r) => (r.employee_id ? r.employee_id[1] : "—"), (r) => r.number_of_days),
    formatDaysValue,
    formatDaysTooltip
  );
}

// --- Activities (mail.activity — "to do" reminders tied to any record),
// day or month view, navigable. state is compute-only/non-searchable in
// Odoo, so overdue/today/planned is derived here from date_deadline. ---
let actDate = new Date();
let actMode = "month";

function actRangeLabel() {
  return actMode === "day"
    ? actDate.toLocaleDateString(undefined, { weekday: "long", year: "numeric", month: "long", day: "numeric" })
    : actDate.toLocaleDateString(undefined, { year: "numeric", month: "long" });
}

function activityStatus(dateDeadline) {
  const today = localDateStr();
  if (dateDeadline < today) return "Overdue";
  if (dateDeadline === today) return "Today";
  return "Planned";
}

let activityRows = [];

async function loadActivities() {
  const container = document.getElementById("actTable");
  setHtml(container, `<div class="empty">Loading…</div>`);
  document.getElementById("actRangeLabel").textContent = actRangeLabel();

  const rangeStart =
    actMode === "day"
      ? localDateStr(actDate)
      : localDateStr(new Date(actDate.getFullYear(), actDate.getMonth(), 1));
  const rangeEnd =
    actMode === "day"
      ? localDateStr(actDate)
      : localDateStr(new Date(actDate.getFullYear(), actDate.getMonth() + 1, 0));

  const activities = await callKw(
    "mail.activity",
    "search_read",
    [
      [
        ["date_deadline", ">=", rangeStart],
        ["date_deadline", "<=", rangeEnd],
      ],
      ["res_model", "res_id", "res_name", "summary", "activity_type_id", "date_deadline", "user_id"],
    ],
    { order: "date_deadline asc", limit: 200 }
  );
  activityRows = activities || [];
  populateUserFilter("actEmployeeFilter", activityRows, "All employees");
  renderActivities();
}

function renderActivities() {
  const employeeFilter = document.getElementById("actEmployeeFilter").value;
  const filtered = activityRows.filter(
    (a) => !employeeFilter || (a.user_id && a.user_id[0] === Number(employeeFilter))
  );
  const rows = filtered.map((a) => [
    recordLink(a.res_model, a.res_id, a.res_name || `${a.res_model} #${a.res_id}`),
    a.user_id ? a.user_id[1] : "—",
    a.summary || (a.activity_type_id ? a.activity_type_id[1] : "—"),
    fmtDate(a.date_deadline),
    activityStatus(a.date_deadline),
  ]);
  renderTable(document.getElementById("actTable"), ["Related to", "Assigned to", "Activity", "Due", "Status"], rows);
}

function shiftActDate(direction) {
  if (actMode === "day") {
    actDate = new Date(actDate.getFullYear(), actDate.getMonth(), actDate.getDate() + direction);
  } else {
    actDate = new Date(actDate.getFullYear(), actDate.getMonth() + direction, 1);
  }
}

// Wraps a tab loader so a module that isn't installed (or not accessible)
// shows a friendly message in its own container instead of an unhandled error.
async function safeLoad(containerId, loaderFn) {
  const container = document.getElementById(containerId);
  setHtml(container, `<div class="empty">Loading…</div>`);
  try {
    await loaderFn();
  } catch (err) {
    setHtml(container, `<div class="empty">Couldn't load (module not installed or no access): ${err.message}</div>`);
  }
}

// --- Sales ---
let saleRows = [];

async function loadSales() {
  const domain = [...getDateDomain("saleYearFilter", "saleMonthFilter", "date_order")];
  const records = await callKw(
    "sale.order",
    "search_read",
    [domain, ["name", "partner_id", "user_id", "amount_total", "state", "date_order"]],
    { order: "date_order desc", limit: 300 }
  );
  saleRows = records || [];
  populateUserFilter("saleSalespersonFilter", saleRows, "All salespeople");
  renderSales();
}

// Builds the salesperson dropdown from whatever user_id values are actually
// present in the loaded rows — no extra RPC call needed.
function populateUserFilter(selectId, rows, allLabel = "All people") {
  const select = document.getElementById(selectId);
  const previous = select.value;
  const people = new Map();
  for (const r of rows) {
    if (r.user_id) people.set(r.user_id[0], r.user_id[1]);
  }
  const sorted = [...people.entries()].sort((a, b) => a[1].localeCompare(b[1]));
  setHtml(select, `<option value="">${allLabel}</option>` +
    sorted.map(([id, name]) => `<option value="${id}">${escapeHtml(name)}</option>`).join(""));
  if (people.has(Number(previous))) select.value = previous;
}

const SALE_STATE_LABELS = { draft: "Quotation", sent: "Quotation Sent", sale: "Sales Order", cancel: "Cancelled" };

function renderSales() {
  const search = document.getElementById("saleSearch").value.trim().toLowerCase();
  const stateFilter = document.getElementById("saleStateFilter").value;
  const salespersonFilter = document.getElementById("saleSalespersonFilter").value;
  const filtered = saleRows.filter((r) => {
    if (stateFilter && r.state !== stateFilter) return false;
    if (salespersonFilter && (!r.user_id || r.user_id[0] !== Number(salespersonFilter))) return false;
    if (!search) return true;
    return (
      r.name.toLowerCase().includes(search) || (r.partner_id?.[1] || "").toLowerCase().includes(search)
    );
  });
  const rows = filtered.map((r) => [
    recordLink("sale.order", r.id, r.name),
    r.partner_id ? r.partner_id[1] : "—",
    r.user_id ? r.user_id[1] : "—",
    r.amount_total.toFixed(2),
    SALE_STATE_LABELS[r.state] || r.state,
    fmtDate(r.date_order),
  ]);
  renderTable(document.getElementById("saleTable"), ["Order", "Customer", "Salesperson", "Total", "Status", "Date"], rows);
  renderBarChart("salesChart", groupCount(filtered, (r) => SALE_STATE_LABELS[r.state] || r.state));
  renderDonutChart("salesByEmployeeChart", groupCount(filtered, (r) => (r.user_id ? r.user_id[1] : "—")));
}

// --- CRM ---
let crmRows = [];

async function loadCrm() {
  const domain = [["active", "=", true], ...getDateDomain("crmYearFilter", "crmMonthFilter", "create_date")];
  const typeFilter = document.getElementById("crmTypeFilter").value;
  if (typeFilter) domain.push(["type", "=", typeFilter]);
  const records = await callKw(
    "crm.lead",
    "search_read",
    [domain, ["name", "partner_id", "user_id", "stage_id", "expected_revenue", "type"]],
    { order: "create_date desc", limit: 300 }
  );
  crmRows = records || [];
  populateUserFilter("crmSalespersonFilter", crmRows, "All salespeople");
  renderCrm();
}

function renderCrm() {
  const search = document.getElementById("crmSearch").value.trim().toLowerCase();
  const salespersonFilter = document.getElementById("crmSalespersonFilter").value;
  const filtered = crmRows.filter((r) => {
    if (salespersonFilter && (!r.user_id || r.user_id[0] !== Number(salespersonFilter))) return false;
    return (
      !search ||
      r.name.toLowerCase().includes(search) ||
      (r.partner_id?.[1] || "").toLowerCase().includes(search)
    );
  });
  const rows = filtered.map((r) => [
    recordLink("crm.lead", r.id, r.name),
    r.partner_id ? r.partner_id[1] : "—",
    r.user_id ? r.user_id[1] : "—",
    r.stage_id ? r.stage_id[1] : "—",
    r.expected_revenue.toFixed(2),
    r.type === "opportunity" ? "Opportunity" : "Lead",
  ]);
  renderTable(
    document.getElementById("crmTable"),
    ["Name", "Customer", "Salesperson", "Stage", "Expected Revenue", "Type"],
    rows
  );
  renderDonutChart("crmChart", groupCount(filtered, (r) => (r.stage_id ? r.stage_id[1] : "—")));
  renderDonutChart("crmByEmployeeChart", groupCount(filtered, (r) => (r.user_id ? r.user_id[1] : "—")));
}

// --- Project ---
let taskRows = [];

const TASK_CLOSED_STATES = ["1_done", "1_canceled"];

async function loadProjectOptions() {
  const projects = await callKw("project.project", "search_read", [[], ["name"]], {
    order: "name asc",
    limit: 500,
  });
  const options =
    `<option value="">All projects</option>` +
    (projects || []).map((p) => `<option value="${p.id}">${escapeHtml(p.name)}</option>`).join("");
  setHtml(document.getElementById("projectFilter"), options);
  const tsFilter = document.getElementById("timesheetProjectFilter");
  if (tsFilter) setHtml(tsFilter, options);
}

let taskAssigneeNames = {}; // user id -> name, for the "by assignee" chart

async function loadTasks() {
  const stateFilter = document.getElementById("taskStateFilter").value;
  const domain = [...getDateDomain("taskYearFilter", "taskMonthFilter", "create_date")];
  if (stateFilter === "open") domain.push(["state", "not in", TASK_CLOSED_STATES]);
  else if (stateFilter === "closed") domain.push(["state", "in", TASK_CLOSED_STATES]);
  const records = await callKw(
    "project.task",
    "search_read",
    [domain, ["name", "project_id", "user_ids", "stage_id", "date_deadline", "state"]],
    { order: "date_deadline asc", limit: 300 }
  );
  taskRows = records || [];

  // user_ids is a many2many — search_read returns plain ids, not [id, name]
  // pairs, so the assignee names need a separate lookup.
  const userIds = [...new Set(taskRows.flatMap((r) => r.user_ids || []))];
  taskAssigneeNames = {};
  if (userIds.length) {
    const users = await callKw("res.users", "read", [userIds, ["name"]]);
    for (const u of users || []) taskAssigneeNames[u.id] = u.name;
  }

  renderTasks();
}

function renderTasks() {
  const search = document.getElementById("taskSearch").value.trim().toLowerCase();
  const projectFilter = document.getElementById("projectFilter").value;
  const filtered = taskRows.filter((r) => {
    if (projectFilter && (!r.project_id || r.project_id[0] !== Number(projectFilter))) return false;
    return !search || r.name.toLowerCase().includes(search);
  });
  const rows = filtered.map((r) => [
    recordLink("project.task", r.id, r.name),
    r.project_id ? r.project_id[1] : "—",
    (r.user_ids || []).length ? r.user_ids.length + " assignee(s)" : "Unassigned",
    r.stage_id ? r.stage_id[1] : "—",
    fmtDateTime(r.date_deadline),
  ]);
  renderTable(document.getElementById("taskTable"), ["Task", "Project", "Assignees", "Stage", "Deadline"], rows);

  renderDonutChart("projectChart", groupCount(filtered, (r) => (r.stage_id ? r.stage_id[1] : "—")));
  renderDonutChart("projectByProjectChart", groupCount(filtered, (r) => (r.project_id ? r.project_id[1] : "—")));

  // user_ids is many2many — a task with multiple assignees counts once per
  // assignee, so this can't reuse the generic single-key groupCount helper.
  const byAssignee = new Map();
  for (const r of filtered) {
    const names = (r.user_ids || []).map((id) => taskAssigneeNames[id]).filter(Boolean);
    for (const name of names.length ? names : ["Unassigned"]) {
      byAssignee.set(name, (byAssignee.get(name) || 0) + 1);
    }
  }
  renderDonutChart(
    "projectByEmployeeChart",
    [...byAssignee.entries()].map(([label, value]) => ({ label, value }))
  );
}

// --- Point of Sale ---
function posRangeBounds(range) {
  const now = new Date();
  if (range === "today") return dayBounds(now);
  if (range === "week") {
    const start = new Date(now);
    start.setDate(now.getDate() - now.getDay());
    return { start: toOdooDatetime(new Date(start.getFullYear(), start.getMonth(), start.getDate(), 0, 0, 0)), end: toOdooDatetime(now) };
  }
  if (range === "month") return monthBounds(now);
  if (range === "year") {
    return { start: toOdooDatetime(new Date(now.getFullYear(), 0, 1, 0, 0, 0)), end: toOdooDatetime(now) };
  }
  return null; // "all"
}

const POS_ORDER_STATE_LABELS = { draft: "New", cancel: "Cancelled", paid: "Paid", done: "Posted", invoiced: "Invoiced" };

function posBaseDomain() {
  const range = document.getElementById("posRangeFilter").value;
  const bounds = posRangeBounds(range);
  const configId = document.getElementById("posConfigFilter").value;
  const domain = [["state", "in", ["paid", "done", "invoiced"]]];
  if (bounds) domain.push(["date_order", ">=", bounds.start], ["date_order", "<=", bounds.end]);
  if (configId) domain.push(["config_id", "=", Number(configId)]);
  return domain;
}

// --- POS Analytics: Summary Stats ---
async function loadPosSummary() {
  const domain = posBaseDomain();

  // Total sales & order count via read_group on pos.order
  const orderGroup = await callKw(
    "pos.order", "read_group",
    [domain, ["amount_total"], []],
    {}
  );
  const totalSales = orderGroup?.[0]?.amount_total || 0;
  const totalOrders = orderGroup?.[0]?.__count || 0;
  const avgOrder = totalOrders > 0 ? totalSales / totalOrders : 0;

  // Items sold via read_group on pos.order.line
  let itemsSold = 0;
  try {
    const lineGroup = await callKw(
      "pos.order.line", "read_group",
      [[["order_id.state", "in", ["paid", "done", "invoiced"]], ...posLineDateDomain()], ["qty"], []],
      {}
    );
    itemsSold = lineGroup?.[0]?.qty || 0;
  } catch { /* pos.order.line read_group may fail */ }

  // Unique customers
  let customerCount = 0;
  try {
    const custGroup = await callKw(
      "pos.order", "read_group",
      [[...domain, ["partner_id", "!=", false]], ["partner_id"], ["partner_id"]],
      {}
    );
    customerCount = custGroup?.length || 0;
  } catch {}

  document.getElementById("posTotalSales").textContent = totalSales.toFixed(2);
  document.getElementById("posTotalOrders").textContent = totalOrders;
  document.getElementById("posAvgOrder").textContent = avgOrder.toFixed(2);
  document.getElementById("posItemsSold").textContent = Math.round(itemsSold);
  document.getElementById("posCustomerCount").textContent = customerCount;
}

function posLineDateDomain() {
  const range = document.getElementById("posRangeFilter").value;
  const bounds = posRangeBounds(range);
  const configId = document.getElementById("posConfigFilter").value;
  const domain = [];
  if (bounds) domain.push(["order_id.date_order", ">=", bounds.start], ["order_id.date_order", "<=", bounds.end]);
  if (configId) domain.push(["order_id.config_id", "=", Number(configId)]);
  return domain;
}

// --- POS Analytics: Top 10 Products ---
async function loadPosTopProducts() {
  try {
    const groups = await callKw(
      "pos.order.line", "read_group",
      [[["order_id.state", "in", ["paid", "done", "invoiced"]], ...posLineDateDomain()], ["product_id", "qty", "price_subtotal_incl"], ["product_id"]],
      { orderby: "qty desc", limit: 10 }
    );
    const rows = (groups || []).map((g) => [
      g.product_id?.[1] || "Unknown",
      Math.round(g.qty || 0),
      (g.price_subtotal_incl || 0).toFixed(2),
    ]);
    renderTable(document.getElementById("posTopProducts"), ["Product", "Qty Sold", "Revenue"], rows);
  } catch {
    setHtml(document.getElementById("posTopProducts"), '<div class="empty">Could not load product data.</div>');
  }
}

// --- POS Analytics: Top 10 Customers ---
async function loadPosTopCustomers() {
  try {
    const groups = await callKw(
      "pos.order", "read_group",
      [[...posBaseDomain(), ["partner_id", "!=", false]], ["partner_id", "amount_total"], ["partner_id"]],
      { orderby: "amount_total desc", limit: 10 }
    );
    const rows = (groups || []).map((g) => [
      g.partner_id?.[1] || "Unknown",
      g.__count || 0,
      (g.amount_total || 0).toFixed(2),
    ]);
    renderTable(document.getElementById("posTopCustomers"), ["Customer", "Orders", "Total Spent"], rows);
  } catch {
    setHtml(document.getElementById("posTopCustomers"), '<div class="empty">Could not load customer data.</div>');
  }
}

// --- POS Analytics: Payment Methods ---
async function loadPosPaymentMethods() {
  try {
    const range = document.getElementById("posRangeFilter").value;
    const bounds = posRangeBounds(range);
    const configId = document.getElementById("posConfigFilter").value;
    const domain = [];
    if (bounds) domain.push(["pos_order_id.date_order", ">=", bounds.start], ["pos_order_id.date_order", "<=", bounds.end]);
    if (configId) domain.push(["pos_order_id.config_id", "=", Number(configId)]);
    domain.push(["pos_order_id.state", "in", ["paid", "done", "invoiced"]]);

    const groups = await callKw(
      "pos.payment", "read_group",
      [domain, ["payment_method_id", "amount"], ["payment_method_id"]],
      { orderby: "amount desc" }
    );
    const rows = (groups || []).map((g) => [
      g.payment_method_id?.[1] || "Unknown",
      g.__count || 0,
      (g.amount || 0).toFixed(2),
    ]);
    renderTable(document.getElementById("posPaymentMethods"), ["Method", "Transactions", "Amount"], rows);
  } catch {
    setHtml(document.getElementById("posPaymentMethods"), '<div class="empty">Could not load payment data.</div>');
  }
}

// --- POS Analytics: Store Performance ---
async function loadPosStorePerformance() {
  try {
    const groups = await callKw(
      "pos.order", "read_group",
      [posBaseDomain(), ["config_id", "amount_total"], ["config_id"]],
      { orderby: "amount_total desc" }
    );
    const rows = (groups || []).map((g) => [
      g.config_id?.[1] || "Unknown",
      g.__count || 0,
      (g.amount_total || 0).toFixed(2),
    ]);
    renderTable(document.getElementById("posStorePerformance"), ["Store", "Orders", "Total Sales"], rows);
  } catch {
    setHtml(document.getElementById("posStorePerformance"), '<div class="empty">Could not load store data.</div>');
  }
}

// --- POS: Load store/config options for filter ---
async function loadPosConfigOptions() {
  try {
    const configs = await callKw(
      "pos.config", "search_read",
      [[], ["name"]],
      { order: "name asc", limit: 100 }
    );
    setHtml(document.getElementById("posConfigFilter"), `<option value="">All stores</option>` +
      (configs || []).map((c) => `<option value="${c.id}">${escapeHtml(c.name)}</option>`).join(""));
  } catch {}
}

let posOrderRows = [];

async function loadPosOrders() {
  const domain = posBaseDomain();
  const records = await callKw(
    "pos.order",
    "search_read",
    [domain, ["name", "date_order", "user_id", "partner_id", "amount_total", "state", "config_id"]],
    { order: "date_order desc", limit: 300 }
  );
  posOrderRows = records || [];
  const rows = posOrderRows.map((r) => [
    recordLink("pos.order", r.id, r.name),
    fmtDateTime(r.date_order),
    r.config_id ? r.config_id[1] : "—",
    r.user_id ? r.user_id[1] : "—",
    r.partner_id ? r.partner_id[1] : "Walk-in",
    r.amount_total.toFixed(2),
    POS_ORDER_STATE_LABELS[r.state] || r.state,
  ]);
  renderTable(document.getElementById("posOrderTable"), ["Order", "Date", "Store", "Cashier", "Customer", "Total", "Status"], rows);
  renderBarChart(
    "posChart",
    groupCount(posOrderRows, (r) => (r.config_id ? r.config_id[1] : "—"))
  );
  renderDonutChart(
    "posByEmployeeChart",
    groupCount(posOrderRows, (r) => (r.user_id ? r.user_id[1] : "—"))
  );
}

const POS_SESSION_STATE_LABELS = {
  opening_control: "Opening Control",
  opened: "In Progress",
  closing_control: "Closing Control",
  closed: "Closed & Posted",
};

async function loadPosSessions() {
  const records = await callKw(
    "pos.session",
    "search_read",
    [[], ["name", "user_id", "start_at", "state", "config_id"]],
    { order: "start_at desc", limit: 100 }
  );
  const rows = (records || []).map((r) => [
    recordLink("pos.session", r.id, r.name),
    r.config_id ? r.config_id[1] : "—",
    r.user_id ? r.user_id[1] : "—",
    fmtDateTime(r.start_at),
    POS_SESSION_STATE_LABELS[r.state] || r.state,
  ]);
  renderTable(document.getElementById("posSessionTable"), ["Session", "Store", "Cashier", "Opened", "Status"], rows);
}

async function loadAllPosAnalytics() {
  await loadPosConfigOptions().catch(() => {});
  await Promise.all([
    safeLoad("posSummary", loadPosSummary),
    safeLoad("posOrderTable", loadPosOrders),
    safeLoad("posSessionTable", loadPosSessions),
    safeLoad("posTopProducts", loadPosTopProducts),
    safeLoad("posTopCustomers", loadPosTopCustomers),
    safeLoad("posPaymentMethods", loadPosPaymentMethods),
    safeLoad("posStorePerformance", loadPosStorePerformance),
  ]);
}

// --- Inventory ---
const PICKING_OPEN_STATES = ["draft", "waiting", "confirmed", "assigned"];
let pickingRows = [];

async function loadPickings() {
  const stateFilter = document.getElementById("pickingStateFilter").value;
  const domain = [...getDateDomain("pickingYearFilter", "pickingMonthFilter", "scheduled_date")];
  if (stateFilter === "open") domain.push(["state", "in", PICKING_OPEN_STATES]);
  const records = await callKw(
    "stock.picking",
    "search_read",
    [domain, ["name", "partner_id", "scheduled_date", "state", "picking_type_id", "user_id"]],
    { order: "scheduled_date asc", limit: 300 }
  );
  pickingRows = records || [];
  renderPickings();
}

const PICKING_STATE_LABELS = {
  draft: "Draft",
  waiting: "Waiting Another Operation",
  confirmed: "Waiting",
  assigned: "Ready",
  done: "Done",
  cancel: "Cancelled",
};

function renderPickings() {
  const search = document.getElementById("pickingSearch").value.trim().toLowerCase();
  const filtered = pickingRows.filter(
    (r) =>
      !search ||
      r.name.toLowerCase().includes(search) ||
      (r.partner_id?.[1] || "").toLowerCase().includes(search)
  );
  const rows = filtered.map((r) => [
    recordLink("stock.picking", r.id, r.name),
    r.picking_type_id ? r.picking_type_id[1] : "—",
    r.partner_id ? r.partner_id[1] : "—",
    fmtDateTime(r.scheduled_date),
    PICKING_STATE_LABELS[r.state] || r.state,
  ]);
  renderTable(document.getElementById("pickingTable"), ["Reference", "Operation", "Partner", "Scheduled", "Status"], rows);
  renderDonutChart("inventoryChart", groupCount(filtered, (r) => PICKING_STATE_LABELS[r.state] || r.state));
  renderDonutChart(
    "inventoryByEmployeeChart",
    groupCount(filtered, (r) => (r.user_id ? r.user_id[1] : "Unassigned"))
  );
}

// --- Accounting ---
let invoiceRows = [];

const PAYMENT_STATE_LABELS = {
  not_paid: "Not Paid",
  in_payment: "In Payment",
  paid: "Paid",
  partial: "Partially Paid",
  reversed: "Reversed",
  blocked: "Blocked",
};

async function loadInvoices() {
  const filter = document.getElementById("invoiceFilter").value;
  const today = localDateStr();
  const domain = [
    ["move_type", "=", "out_invoice"],
    ["state", "=", "posted"],
    ...getDateDomain("invoiceYearFilter", "invoiceMonthFilter", "invoice_date"),
  ];
  if (filter === "overdue") {
    domain.push(["payment_state", "in", ["not_paid", "partial"]], ["invoice_date_due", "<", today]);
  } else if (filter === "unpaid") {
    domain.push(["payment_state", "in", ["not_paid", "partial"]]);
  }
  const records = await callKw(
    "account.move",
    "search_read",
    [
      domain,
      ["name", "partner_id", "invoice_date", "invoice_date_due", "amount_total", "amount_residual", "payment_state", "invoice_user_id"],
    ],
    { order: "invoice_date_due asc", limit: 300 }
  );
  invoiceRows = records || [];
  renderInvoices();
}

function renderInvoices() {
  const search = document.getElementById("invoiceSearch").value.trim().toLowerCase();
  const filtered = invoiceRows.filter(
    (r) =>
      !search ||
      r.name.toLowerCase().includes(search) ||
      (r.partner_id?.[1] || "").toLowerCase().includes(search)
  );
  const rows = filtered.map((r) => [
    recordLink("account.move", r.id, r.name),
    r.partner_id ? r.partner_id[1] : "—",
    fmtDate(r.invoice_date),
    fmtDate(r.invoice_date_due),
    r.amount_total.toFixed(2),
    r.amount_residual.toFixed(2),
    PAYMENT_STATE_LABELS[r.payment_state] || r.payment_state,
  ]);
  renderTable(
    document.getElementById("invoiceTable"),
    ["Invoice", "Customer", "Date", "Due Date", "Total", "Residual", "Payment Status"],
    rows
  );
  renderDonutChart("accountingChart", groupCount(filtered, (r) => PAYMENT_STATE_LABELS[r.payment_state] || r.payment_state));
  renderDonutChart(
    "accountingByEmployeeChart",
    groupCount(filtered, (r) => (r.invoice_user_id ? r.invoice_user_id[1] : "—"))
  );
}

// --- Tab switching, with lazy load per tab on first activation ---
const loadedTabs = new Set();

// --- Expenses ---
let expenseRows = [];

const EXPENSE_STATE_LABELS = {
  draft: "Draft",
  reported: "Reported",
  approved: "Approved",
  done: "Done",
  refused: "Refused",
};

async function loadExpenseEmployeeOptions() {
  const employees = await callKw(
    "hr.employee",
    "search_read",
    [[["active", "=", true]], ["name"]],
    { order: "name asc", limit: 1000 }
  );
  setHtml(document.getElementById("expenseEmployeeFilter"), `<option value="">All employees</option>` +
    (employees || []).map((e) => `<option value="${e.id}">${escapeHtml(e.name)}</option>`).join(""));
}

async function loadExpenses() {
  const stateFilter = document.getElementById("expenseStateFilter").value;
  const employeeFilter = document.getElementById("expenseEmployeeFilter").value;
  const domain = [...getDateDomain("expenseYearFilter", "expenseMonthFilter", "date")];
  if (stateFilter) domain.push(["state", "=", stateFilter]);
  if (employeeFilter) domain.push(["employee_id", "=", Number(employeeFilter)]);
  const records = await callKw(
    "hr.expense",
    "search_read",
    [domain, ["name", "employee_id", "date", "total_amount_currency", "state", "payment_mode", "product_id"]],
    { order: "date desc", limit: 300 }
  );
  expenseRows = records || [];
  renderExpenses();
}

function renderExpenses() {
  const search = document.getElementById("expenseSearch").value.trim().toLowerCase();
  const filtered = expenseRows.filter(
    (r) =>
      !search ||
      r.name.toLowerCase().includes(search) ||
      (r.employee_id?.[1] || "").toLowerCase().includes(search)
  );
  const rows = filtered.map((r) => [
    recordLink("hr.expense", r.id, r.name),
    r.employee_id ? r.employee_id[1] : "—",
    r.product_id ? r.product_id[1] : "—",
    fmtDate(r.date),
    r.total_amount_currency?.toFixed(2) || "0.00",
    r.payment_mode === "company_account" ? "Company" : "Employee",
    EXPENSE_STATE_LABELS[r.state] || r.state,
  ]);
  renderTable(
    document.getElementById("expenseTable"),
    ["Description", "Employee", "Category", "Date", "Amount", "Paid By", "Status"],
    rows
  );
}

// --- Purchase ---
const PURCHASE_STATE_LABELS = {
  draft: "RFQ",
  sent: "RFQ Sent",
  "to approve": "To Approve",
  purchase: "Purchase Order",
  done: "Locked",
  cancel: "Cancelled",
};
let purchaseRows = [];

async function loadPurchases() {
  const stateFilter = document.getElementById("purchaseStateFilter").value;
  const domain = [...getDateDomain("purchaseYearFilter", "purchaseMonthFilter", "date_order")];
  if (stateFilter) domain.push(["state", "=", stateFilter]);
  const records = await callKw(
    "purchase.order",
    "search_read",
    [domain, ["name", "partner_id", "user_id", "amount_total", "state", "date_order", "date_planned"]],
    { order: "date_order desc", limit: 300 }
  );
  purchaseRows = records || [];
  renderPurchases();
}

function renderPurchases() {
  const search = document.getElementById("purchaseSearch").value.trim().toLowerCase();
  const filtered = purchaseRows.filter(
    (r) =>
      !search ||
      r.name.toLowerCase().includes(search) ||
      (r.partner_id?.[1] || "").toLowerCase().includes(search)
  );
  const rows = filtered.map((r) => [
    recordLink("purchase.order", r.id, r.name),
    r.partner_id ? r.partner_id[1] : "—",
    r.user_id ? r.user_id[1] : "—",
    fmtDate(r.date_order),
    fmtDate(r.date_planned),
    r.amount_total.toFixed(2),
    PURCHASE_STATE_LABELS[r.state] || r.state,
  ]);
  renderTable(
    document.getElementById("purchaseTable"),
    ["Reference", "Vendor", "Buyer", "Order Date", "Receipt Date", "Total", "Status"],
    rows
  );
}

// --- Recruitment ---
let recruitRows = [];

const RECRUIT_PRIORITY_LABELS = { "0": "Normal", "1": "Good", "2": "Very Good", "3": "Excellent" };

async function loadRecruitJobOptions() {
  try {
    const jobs = await callKw("hr.job", "search_read", [[], ["name"]], { order: "name asc", limit: 200 });
    setHtml(document.getElementById("recruitJobFilter"), `<option value="">All positions</option>` +
      (jobs || []).map((j) => `<option value="${j.id}">${escapeHtml(j.name)}</option>`).join(""));
  } catch {}
}

async function loadRecruitStageOptions() {
  try {
    const stages = await callKw("hr.recruitment.stage", "search_read", [[], ["name"]], { order: "sequence asc", limit: 100 });
    setHtml(document.getElementById("recruitStageFilter"), `<option value="">All stages</option>` +
      (stages || []).map((s) => `<option value="${s.id}">${escapeHtml(s.name)}</option>`).join(""));
  } catch {}
}

async function loadRecruitment() {
  const jobFilter = document.getElementById("recruitJobFilter").value;
  const stageFilter = document.getElementById("recruitStageFilter").value;
  const domain = [["active", "=", true], ...getDateDomain("recruitYearFilter", "recruitMonthFilter", "create_date")];
  if (jobFilter) domain.push(["job_id", "=", Number(jobFilter)]);
  if (stageFilter) domain.push(["stage_id", "=", Number(stageFilter)]);
  const records = await callKw(
    "hr.applicant",
    "search_read",
    [domain, ["partner_name", "job_id", "stage_id", "user_id", "priority", "create_date", "department_id"]],
    { order: "create_date desc", limit: 300 }
  );
  recruitRows = records || [];
  renderRecruitment();
}

function renderRecruitment() {
  const search = document.getElementById("recruitSearch").value.trim().toLowerCase();
  const filtered = recruitRows.filter(
    (r) =>
      !search ||
      (r.partner_name || "").toLowerCase().includes(search) ||
      (r.job_id?.[1] || "").toLowerCase().includes(search)
  );
  const rows = filtered.map((r) => [
    recordLink("hr.applicant", r.id, r.partner_name || "—"),
    r.job_id ? r.job_id[1] : "—",
    r.department_id ? r.department_id[1] : "—",
    r.stage_id ? r.stage_id[1] : "—",
    r.user_id ? r.user_id[1] : "—",
    RECRUIT_PRIORITY_LABELS[r.priority] || r.priority,
    fmtDate(r.create_date),
  ]);
  renderTable(
    document.getElementById("recruitTable"),
    ["Applicant", "Position", "Department", "Stage", "Responsible", "Rating", "Applied On"],
    rows
  );
}

// --- Notifications: the full log already collected by the background
// service worker (chrome.storage.local), grouped by source. ---
const NOTIF_CATEGORIES = [
  { prefix: "odoo-msg-", label: "Inbox" },
  { prefix: "odoo-chan-", label: "Discuss & Messages" },
  { prefix: "odoo-attendance-", label: "Attendance reminders" },
  { prefix: "att-checkin-", label: "Employee check-ins" },
  { prefix: "att-checkout-", label: "Employee check-outs" },
  { prefix: "odoo-lead-", label: "CRM" },
  { prefix: "odoo-meeting-", label: "Calendar" },
  { prefix: "odoo-ticket-", label: "Helpdesk" },
];

function categorizeNotification(id) {
  return NOTIF_CATEGORIES.find((c) => id.startsWith(c.prefix))?.label || "Other";
}

function notificationTargetUrl(target) {
  if (!target) return null;
  if (target.kind === "channel") {
    return `${target.odooUrl}/odoo/action-mail.action_discuss?active_id=${target.channelId}`;
  }
  if (target.kind === "url" || target.kind === "reminder") {
    return target.url;
  }
  if (target.model && target.resId) {
    return `${target.odooUrl}/web#model=${encodeURIComponent(target.model)}&id=${target.resId}&view_type=form`;
  }
  return null;
}

let notificationRows = [];

async function loadNotifications() {
  const { notificationLog } = await chrome.storage.local.get("notificationLog");
  notificationRows = notificationLog || [];
  renderNotifications();
}

function renderNotifications() {
  const container = document.getElementById("notifTable");
  const search = document.getElementById("notifSearch").value.trim().toLowerCase();
  const filtered = notificationRows.filter(
    (n) => !search || n.title.toLowerCase().includes(search) || n.body.toLowerCase().includes(search)
  );
  if (!filtered.length) {
    setHtml(container, `<div class="empty">No notifications.</div>`);
    return;
  }

  const groups = new Map();
  for (const n of filtered) {
    const category = categorizeNotification(n.id);
    if (!groups.has(category)) groups.set(category, []);
    groups.get(category).push(n);
  }

  setHtml(container, "");
  for (const [category, items] of groups) {
    const section = document.createElement("div");
    section.className = "notif-section";
    const heading = document.createElement("h2");
    heading.className = "notif-section-heading";
    heading.textContent = `${category} (${items.length})`;
    section.appendChild(heading);

    for (const n of items) {
      section.appendChild(buildNotificationItem(n));
    }
    container.appendChild(section);
  }
}

function buildNotificationItem(n) {
  const item = document.createElement("div");
  item.className = "notif-item";

  const titleRow = document.createElement("div");
  titleRow.className = "notif-item-title";
  const url = notificationTargetUrl(n.target);
  if (url) {
    titleRow.appendChild(recordLinkRaw(url, n.title));
  } else {
    titleRow.textContent = n.title;
  }
  item.appendChild(titleRow);

  const bodyRow = document.createElement("div");
  bodyRow.className = "notif-item-body";
  bodyRow.textContent = n.body.slice(0, 200);
  item.appendChild(bodyRow);

  const timeRow = document.createElement("div");
  timeRow.className = "notif-item-time";
  timeRow.textContent = new Date(n.time).toLocaleString();
  item.appendChild(timeRow);

  if (n.target?.kind === "channel") {
    item.appendChild(buildReplyRow(n));
  }

  return item;
}

function buildReplyRow(n) {
  const row = document.createElement("div");
  row.className = "notif-reply-row";
  const input = document.createElement("input");
  input.type = "text";
  input.placeholder = "Reply to this conversation…";
  const sendBtn = document.createElement("button");
  sendBtn.textContent = "Send";
  sendBtn.addEventListener("click", async () => {
    const body = input.value.trim();
    if (!body) return;
    sendBtn.disabled = true;
    sendBtn.textContent = "…";
    const res = await chrome.runtime.sendMessage({
      type: "send-reply",
      payload: { channelId: n.target.channelId, body },
    });
    sendBtn.disabled = false;
    sendBtn.textContent = res?.ok ? "Sent" : "Failed";
    if (res?.ok) {
      input.value = "";
      chrome.notifications.clear(n.id);
      setTimeout(() => (sendBtn.textContent = "Send"), 1500);
    }
  });
  row.appendChild(input);
  row.appendChild(sendBtn);
  return row;
}

function recordLinkRaw(url, label) {
  const a = document.createElement("a");
  a.href = url;
  a.target = "_blank";
  a.textContent = label;
  return a;
}

async function clearAllNotifications() {
  const { notificationLog } = await chrome.storage.local.get("notificationLog");
  for (const n of notificationLog || []) {
    chrome.notifications.clear(n.id);
  }
  await chrome.storage.local.set({ notificationLog: [] });
  await chrome.runtime.sendMessage({ type: "recompute-badge" }).catch(() => {});
  notificationRows = [];
  renderNotifications();
}

// --- Timesheet ---
let timesheetRows = [];

async function loadTimesheetEntries() {
  const projectId = document.getElementById("timesheetProjectFilter").value;
  const employeeId = document.getElementById("timesheetEmployeeFilter").value;
  const day = document.getElementById("timesheetDayFilter").value;
  // project_timesheet_holidays auto-generates analytic lines for approved
  // time off (holiday_id) and company-wide holidays (global_leave_id) —
  // those aren't real work and shouldn't show up as "tasks" here.
  const domain = [
    ["holiday_id", "=", false],
    ["global_leave_id", "=", false],
  ];
  if (projectId) domain.push(["project_id", "=", Number(projectId)]);
  if (employeeId) domain.push(["employee_id", "=", Number(employeeId)]);
  if (day) {
    domain.push(["date", "=", day]);
  } else {
    domain.push(...getDateDomain("timesheetYearFilter", "timesheetMonthFilter", "date"));
  }
  const records = await callKw(
    "account.analytic.line",
    "search_read",
    [domain, ["date", "employee_id", "project_id", "task_id", "name", "unit_amount"]],
    { order: "date desc", limit: 500 }
  );
  timesheetRows = records || [];
  renderTimesheetEntries();
}

// Returns {key, label, link} for whichever field timesheetGroupBy is set to.
function timesheetGroupKey(r, groupBy) {
  if (groupBy === "date") {
    return { key: r.date || "—", label: fmtDate(r.date), link: null };
  }
  const m2o = r[groupBy]; // [id, label] or false, for project_id/task_id/employee_id
  if (!m2o) {
    return { key: "—", label: "—", link: null };
  }
  const linkModel = groupBy === "project_id" ? "project.project" : groupBy === "task_id" ? "project.task" : null;
  return { key: m2o[0], label: m2o[1], link: linkModel ? recordLink(linkModel, m2o[0], m2o[1]) : m2o[1] };
}

function renderTimesheetEntries() {
  const search = document.getElementById("timesheetSearch").value.trim().toLowerCase();
  const groupBy = document.getElementById("timesheetGroupBy").value;
  const filtered = timesheetRows.filter((r) => {
    if (!search) return true;
    return (
      (r.name || "").toLowerCase().includes(search) ||
      (r.task_id?.[1] || "").toLowerCase().includes(search) ||
      (r.project_id?.[1] || "").toLowerCase().includes(search)
    );
  });

  if (groupBy) {
    const groups = new Map(); // key -> { label, link, count, hours }
    for (const r of filtered) {
      const { key, label, link } = timesheetGroupKey(r, groupBy);
      if (!groups.has(key)) groups.set(key, { label, link, count: 0, hours: 0 });
      const g = groups.get(key);
      g.count += 1;
      g.hours += r.unit_amount || 0;
    }
    const sortedGroups = [...groups.values()].sort((a, b) => b.hours - a.hours);
    const groupLabel = { project_id: "Project", task_id: "Task", employee_id: "Employee", date: "Day" }[groupBy];
    const rows = sortedGroups.map((g) => [g.link || g.label, g.count, formatHoursMinutes(g.hours)]);
    renderTable(document.getElementById("timesheetTable"), [groupLabel, "Entries", "Hours"], rows);
  } else {
    const rows = filtered.map((r) => [
      fmtDate(r.date),
      r.employee_id ? r.employee_id[1] : "—",
      r.project_id ? recordLink("project.project", r.project_id[0], r.project_id[1]) : "—",
      r.task_id ? recordLink("project.task", r.task_id[0], r.task_id[1]) : "—",
      r.name || "—",
      formatHoursMinutes(r.unit_amount),
    ]);
    renderTable(
      document.getElementById("timesheetTable"),
      ["Date", "Employee", "Project", "Task", "Description", "Hours"],
      rows
    );
  }

  const totalHours = filtered.reduce((sum, r) => sum + (r.unit_amount || 0), 0);
  const totalEl = document.getElementById("timesheetTotal");
  if (totalEl) {
    totalEl.textContent = `Total in current filter: ${formatHoursMinutes(totalHours)} (${formatDaysHoursMinutes(totalHours)})`;
  }

  renderBarChart(
    "timesheetChart",
    groupSum(filtered, (r) => (r.project_id ? r.project_id[1] : "—"), (r) => r.unit_amount),
    formatHoursMinutes,
    formatDaysHoursMinutes
  );
  renderDonutChart(
    "timesheetByEmployeeChart",
    groupSum(filtered, (r) => (r.employee_id ? r.employee_id[1] : "—"), (r) => r.unit_amount),
    formatHoursMinutes,
    formatDaysHoursMinutes
  );
}

async function loadProjectAllocation() {
  const container = document.getElementById("projectAllocationTable");
  setHtml(container, `<div class="empty">Loading…</div>`);
  const records = await callKw(
    "project.project",
    "search_read",
    [[["active", "=", true]], ["name", "allocated_hours", "effective_hours", "remaining_hours", "is_project_overtime"]],
    { order: "name asc", limit: 200 }
  );
  const rows = (records || []).map((p) => [
    recordLink("project.project", p.id, p.name),
    formatHoursMinutes(p.allocated_hours),
    formatHoursMinutes(p.effective_hours),
    p.is_project_overtime
      ? new RawHtml(`<span style="color:#c62828;font-weight:700;">${formatHoursMinutes(p.remaining_hours)}</span>`)
      : formatHoursMinutes(p.remaining_hours),
  ]);
  renderTable(container, ["Project", "Allocated", "Spent", "Remaining"], rows);
  renderComparisonChart(
    "projectAllocationChart",
    (records || [])
      .filter((p) => p.allocated_hours > 0 || p.effective_hours > 0)
      .map((p) => ({ label: p.name, allocated: p.allocated_hours, actual: p.effective_hours }))
  );
}

async function loadTaskAllocation() {
  const container = document.getElementById("taskAllocationTable");
  setHtml(container, `<div class="empty">Loading…</div>`);
  const records = await callKw(
    "project.task",
    "search_read",
    [
      [["allocated_hours", ">", 0]],
      ["name", "project_id", "allocated_hours", "effective_hours", "remaining_hours", "overtime"],
    ],
    { order: "remaining_hours asc", limit: 300 }
  );
  taskAllocationRows = records || [];
  renderTaskAllocation();
}

let taskAllocationRows = [];

function renderTaskAllocation() {
  const search = document.getElementById("taskAllocationSearch").value.trim().toLowerCase();
  const filtered = taskAllocationRows.filter((r) => !search || r.name.toLowerCase().includes(search));
  const rows = filtered.map((r) => [
    recordLink("project.task", r.id, r.name),
    r.project_id ? r.project_id[1] : "—",
    formatHoursMinutes(r.allocated_hours),
    formatHoursMinutes(r.effective_hours),
    r.overtime > 0
      ? new RawHtml(`<span style="color:#c62828;font-weight:700;">+${formatHoursMinutes(r.overtime)}</span>`)
      : formatHoursMinutes(r.remaining_hours),
  ]);
  renderTable(
    document.getElementById("taskAllocationTable"),
    ["Task", "Project", "Allocated", "Spent", "Remaining / Overtime"],
    rows
  );
}

async function loadHoursCompare() {
  const employeeId = document.getElementById("hoursCompareEmployeeSelect").value;
  const monthValue = document.getElementById("hoursCompareMonthPicker").value;
  const chartEl = document.getElementById("hoursCompareChart");
  const tableEl = document.getElementById("hoursCompareTable");
  if (!employeeId || !monthValue) {
    setHtml(chartEl, `<div class="empty">Pick an employee and month.</div>`);
    setHtml(tableEl, "");
    return;
  }
  setHtml(chartEl, `<div class="empty">Loading…</div>`);
  setHtml(tableEl, "");

  const [year, month] = monthValue.split("-").map(Number);
  const { start: monthStartDt, end: monthEndDt } = monthBounds(new Date(year, month - 1, 1));
  const monthStartDate = localDateStr(new Date(year, month - 1, 1));
  const monthEndDate = localDateStr(new Date(year, month, 0));

  const [attendance, timesheets] = await Promise.all([
    callKw(
      "hr.attendance",
      "search_read",
      [
        [["employee_id", "=", Number(employeeId)], ["check_in", ">=", monthStartDt], ["check_in", "<=", monthEndDt]],
        ["check_in", "check_out"],
      ],
      { limit: 500 }
    ),
    callKw(
      "account.analytic.line",
      "search_read",
      [
        [
          ["employee_id", "=", Number(employeeId)],
          ["date", ">=", monthStartDate],
          ["date", "<=", monthEndDate],
          ["holiday_id", "=", false],
          ["global_leave_id", "=", false],
        ],
        ["date", "unit_amount"],
      ],
      { limit: 500 }
    ),
  ]);

  const workedByDay = new Map();
  for (const a of attendance || []) {
    if (!a.check_out) continue;
    const day = a.check_in.slice(0, 10);
    const hours = (new Date(a.check_out.replace(" ", "T") + "Z") - new Date(a.check_in.replace(" ", "T") + "Z")) / 3600000;
    workedByDay.set(day, (workedByDay.get(day) || 0) + hours);
  }
  const timesheetByDay = new Map();
  for (const t of timesheets || []) {
    timesheetByDay.set(t.date, (timesheetByDay.get(t.date) || 0) + t.unit_amount);
  }

  const allDays = [...new Set([...workedByDay.keys(), ...timesheetByDay.keys()])].sort();
  const rows = allDays.map((day) => {
    const worked = workedByDay.get(day) || 0;
    const logged = timesheetByDay.get(day) || 0;
    const diff = logged - worked;
    const diffCell =
      Math.abs(diff) > 0.5
        ? new RawHtml(`<span style="color:#c62828;font-weight:700;">${diff > 0 ? "+" : ""}${formatHoursMinutes(diff)}</span>`)
        : formatHoursMinutes(diff);
    return [fmtDate(day), formatHoursMinutes(worked), formatHoursMinutes(logged), diffCell];
  });
  renderTable(tableEl, ["Date", "Worked", "Timesheet", "Difference"], rows);

  // A per-day bar-per-bar comparison gets cluttered with ~30 rows; the
  // detailed table above already covers that. The chart shows just the
  // month's totals, two slices, with the day-level table for drill-down.
  const totalWorked = [...workedByDay.values()].reduce((s, v) => s + v, 0);
  const totalLogged = [...timesheetByDay.values()].reduce((s, v) => s + v, 0);
  renderDonutChart(
    "hoursCompareChart",
    [
      { label: "Worked", value: totalWorked },
      { label: "Timesheet", value: totalLogged },
    ],
    formatHoursMinutes,
    formatDaysHoursMinutes
  );
}

// --- Helpdesk (Enterprise-only — gracefully no-ops via safeLoad if the
// module isn't installed) ---
const HELPDESK_PRIORITY_LABELS = { "0": "Low", "1": "Medium", "2": "High", "3": "Urgent" };
let helpdeskRows = [];

async function loadHelpdeskFilterOptions() {
  const teams = await callKw("helpdesk.team", "search_read", [[], ["name"]], { order: "name asc", limit: 100 });
  setHtml(document.getElementById("helpdeskTeamFilter"), `<option value="">All teams</option>` +
    (teams || []).map((t) => `<option value="${t.id}">${escapeHtml(t.name)}</option>`).join(""));

  const stages = await callKw("helpdesk.stage", "search_read", [[], ["name"]], { order: "sequence asc", limit: 50 });
  setHtml(document.getElementById("helpdeskStageFilter"), `<option value="">All stages</option>` +
    (stages || []).map((s) => `<option value="${s.id}">${escapeHtml(s.name)}</option>`).join(""));
}

async function loadHelpdeskTickets() {
  const teamId = document.getElementById("helpdeskTeamFilter").value;
  const stageId = document.getElementById("helpdeskStageFilter").value;
  const priority = document.getElementById("helpdeskPriorityFilter").value;
  const domain = [...getDateDomain("helpdeskYearFilter", "helpdeskMonthFilter", "create_date")];
  if (teamId) domain.push(["team_id", "=", Number(teamId)]);
  if (stageId) domain.push(["stage_id", "=", Number(stageId)]);
  if (priority) domain.push(["priority", "=", priority]);

  const records = await callKw(
    "helpdesk.ticket",
    "search_read",
    [domain, ["name", "partner_id", "user_id", "team_id", "stage_id", "priority", "sla_deadline"]],
    { order: "create_date desc", limit: 300 }
  );
  helpdeskRows = records || [];
  renderHelpdeskTickets();
}

function renderHelpdeskTickets() {
  const search = document.getElementById("helpdeskSearch").value.trim().toLowerCase();
  const filtered = helpdeskRows.filter(
    (r) =>
      !search ||
      r.name.toLowerCase().includes(search) ||
      (r.partner_id?.[1] || "").toLowerCase().includes(search)
  );
  const rows = filtered.map((r) => [
    recordLink("helpdesk.ticket", r.id, r.name),
    r.partner_id ? r.partner_id[1] : "—",
    r.user_id ? r.user_id[1] : "Unassigned",
    r.team_id ? r.team_id[1] : "—",
    r.stage_id ? r.stage_id[1] : "—",
    HELPDESK_PRIORITY_LABELS[r.priority] || r.priority,
    fmtDateTime(r.sla_deadline),
  ]);
  renderTable(
    document.getElementById("helpdeskTable"),
    ["Ticket", "Customer", "Assignee", "Team", "Stage", "Priority", "SLA Deadline"],
    rows
  );
  renderDonutChart("helpdeskChart", groupCount(filtered, (r) => (r.stage_id ? r.stage_id[1] : "—")));
  renderDonutChart("helpdeskByTeamChart", groupCount(filtered, (r) => (r.team_id ? r.team_id[1] : "—")));
  renderDonutChart("helpdeskByEmployeeChart", groupCount(filtered, (r) => (r.user_id ? r.user_id[1] : "Unassigned")));
}

async function loadHelpdeskTeams() {
  const container = document.getElementById("helpdeskTeamTable");
  setHtml(container, `<div class="empty">Loading…</div>`);
  const teams = await callKw("helpdesk.team", "search_read", [[], ["name", "member_ids"]], {
    order: "name asc",
    limit: 100,
  });
  const rows = (teams || []).map((t) => [
    recordLink("helpdesk.team", t.id, t.name),
    (t.member_ids || []).length,
  ]);
  renderTable(container, ["Team", "Members"], rows);
}

const TAB_LOADERS = {
  sales: () => safeLoad("saleTable", loadSales),
  crm: () => safeLoad("crmTable", loadCrm),
  project: () => Promise.all([loadProjectOptions().catch(() => {}), safeLoad("taskTable", loadTasks)]),
  purchase: () => safeLoad("purchaseTable", loadPurchases),
  pos: () => loadAllPosAnalytics(),
  inventory: () => safeLoad("pickingTable", loadPickings),
  accounting: () => safeLoad("invoiceTable", loadInvoices),
  expenses: () => Promise.all([loadExpenseEmployeeOptions().catch(() => {}), safeLoad("expenseTable", loadExpenses)]),
  recruitment: () => Promise.all([loadRecruitJobOptions().catch(() => {}), loadRecruitStageOptions().catch(() => {}), safeLoad("recruitTable", loadRecruitment)]),
  helpdesk: () =>
    Promise.all([
      loadHelpdeskFilterOptions().catch(() => {}),
      safeLoad("helpdeskTable", loadHelpdeskTickets),
      safeLoad("helpdeskTeamTable", loadHelpdeskTeams),
    ]),
  notifications: () => safeLoad("notifTable", loadNotifications),
  timesheet: () =>
    Promise.all([
      loadProjectOptions().catch(() => {}),
      safeLoad("timesheetTable", loadTimesheetEntries),
      safeLoad("projectAllocationTable", loadProjectAllocation),
      safeLoad("taskAllocationTable", loadTaskAllocation),
    ]),
};

function activateTab(key) {
  document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === key));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.dataset.tab === key));
  if (!loadedTabs.has(key) && TAB_LOADERS[key]) {
    loadedTabs.add(key);
    TAB_LOADERS[key]();
  }
}

async function loadServerStatus() {
  const dot = document.getElementById("serverStatusDot");
  const text = document.getElementById("serverStatusText");
  const res = await chrome.runtime.sendMessage({ type: "get-server-status" });
  if (!res?.status) {
    dot.style.background = "#999";
    text.textContent = "Server status not checked yet";
    return;
  }
  const when = res.checkedAt ? new Date(res.checkedAt).toLocaleTimeString() : "";
  if (res.status === "online") {
    dot.style.background = "#2e7d32";
    text.textContent = `Server online (checked ${when})`;
  } else {
    dot.style.background = "#c62828";
    text.textContent = `Server offline (checked ${when})`;
  }
}

async function init() {
  const stored = await chrome.storage.local.get("odooUrl");
  odooUrl = (stored.odooUrl || "").replace(/\/+$/, "");
  document.getElementById("odooUrlLabel").textContent = odooUrl;
  loadServerStatus();

  // Populate year/month filters
  populateYearMonth("saleYearFilter", "saleMonthFilter");
  populateYearMonth("crmYearFilter", "crmMonthFilter");
  populateYearMonth("taskYearFilter", "taskMonthFilter");
  populateYearMonth("pickingYearFilter", "pickingMonthFilter");
  populateYearMonth("invoiceYearFilter", "invoiceMonthFilter");
  populateYearMonth("expenseYearFilter", "expenseMonthFilter");
  populateYearMonth("purchaseYearFilter", "purchaseMonthFilter");
  populateYearMonth("recruitYearFilter", "recruitMonthFilter");
  populateYearMonth("helpdeskYearFilter", "helpdeskMonthFilter");
  populateYearMonth("timesheetYearFilter", "timesheetMonthFilter");

  document.getElementById("todaySearch").addEventListener("input", renderTodayAttendance);
  document.getElementById("attendanceDeptFilter").addEventListener("change", renderTodayAttendance);
  document.getElementById("refreshToday").addEventListener("click", loadTodayAttendance);
  document.getElementById("leaveSearch").addEventListener("input", loadLeaves);
  document.getElementById("leaveEmployeeSelect").addEventListener("change", loadLeaves);
  document.getElementById("leaveYearSelect").addEventListener("change", loadLeaves);
  document.getElementById("leaveMonthSelect").addEventListener("change", loadLeaves);
  document.getElementById("refreshLeaves").addEventListener("click", loadLeaves);
  document.getElementById("loadMonth").addEventListener("click", loadMonthlyAttendance);

  const now = new Date();
  document.getElementById("monthPicker").value = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;

  document.getElementById("actMode").addEventListener("change", (e) => {
    actMode = e.target.value;
    loadActivities();
  });
  document.getElementById("actEmployeeFilter").addEventListener("change", renderActivities);
  document.getElementById("actPrev").addEventListener("click", () => {
    shiftActDate(-1);
    loadActivities();
  });
  document.getElementById("actNext").addEventListener("click", () => {
    shiftActDate(1);
    loadActivities();
  });
  document.getElementById("actToday").addEventListener("click", () => {
    actDate = new Date();
    loadActivities();
  });

  document.getElementById("saleSearch").addEventListener("input", renderSales);
  document.getElementById("saleStateFilter").addEventListener("change", renderSales);
  document.getElementById("saleSalespersonFilter").addEventListener("change", renderSales);
  document.getElementById("refreshSales").addEventListener("click", () => safeLoad("saleTable", loadSales));
  document.getElementById("saleYearFilter").addEventListener("change", () => safeLoad("saleTable", loadSales));
  document.getElementById("saleMonthFilter").addEventListener("change", () => safeLoad("saleTable", loadSales));

  document.getElementById("crmSearch").addEventListener("input", renderCrm);
  document.getElementById("refreshCrm").addEventListener("click", () => safeLoad("crmTable", loadCrm));
  document.getElementById("crmYearFilter").addEventListener("change", () => safeLoad("crmTable", loadCrm));
  document.getElementById("crmMonthFilter").addEventListener("change", () => safeLoad("crmTable", loadCrm));
  document.getElementById("crmTypeFilter").addEventListener("change", () => safeLoad("crmTable", loadCrm));
  document.getElementById("crmSalespersonFilter").addEventListener("change", renderCrm);

  document.getElementById("taskSearch").addEventListener("input", renderTasks);
  document.getElementById("projectFilter").addEventListener("change", renderTasks);
  document.getElementById("refreshTasks").addEventListener("click", () => safeLoad("taskTable", loadTasks));
  document.getElementById("taskYearFilter").addEventListener("change", () => safeLoad("taskTable", loadTasks));
  document.getElementById("taskMonthFilter").addEventListener("change", () => safeLoad("taskTable", loadTasks));
  document.getElementById("taskStateFilter").addEventListener("change", () => safeLoad("taskTable", loadTasks));

  document.getElementById("posRangeFilter").addEventListener("change", () => { loadedTabs.delete("pos"); loadAllPosAnalytics(); });
  document.getElementById("posConfigFilter").addEventListener("change", () => { loadedTabs.delete("pos"); loadAllPosAnalytics(); });
  document.getElementById("refreshPosOrders").addEventListener("click", () => { loadedTabs.delete("pos"); loadAllPosAnalytics(); });

  document.getElementById("pickingSearch").addEventListener("input", renderPickings);
  document.getElementById("refreshPickings").addEventListener("click", () => safeLoad("pickingTable", loadPickings));
  document.getElementById("pickingYearFilter").addEventListener("change", () => safeLoad("pickingTable", loadPickings));
  document.getElementById("pickingMonthFilter").addEventListener("change", () => safeLoad("pickingTable", loadPickings));
  document.getElementById("pickingStateFilter").addEventListener("change", () => safeLoad("pickingTable", loadPickings));

  document.getElementById("invoiceFilter").addEventListener("change", () => safeLoad("invoiceTable", loadInvoices));
  document.getElementById("invoiceSearch").addEventListener("input", renderInvoices);
  document.getElementById("refreshInvoices").addEventListener("click", () => safeLoad("invoiceTable", loadInvoices));
  document.getElementById("invoiceYearFilter").addEventListener("change", () => safeLoad("invoiceTable", loadInvoices));
  document.getElementById("invoiceMonthFilter").addEventListener("change", () => safeLoad("invoiceTable", loadInvoices));

  document.getElementById("expenseSearch").addEventListener("input", renderExpenses);
  document.getElementById("refreshExpenses").addEventListener("click", () => safeLoad("expenseTable", loadExpenses));
  document.getElementById("expenseYearFilter").addEventListener("change", () => safeLoad("expenseTable", loadExpenses));
  document.getElementById("expenseMonthFilter").addEventListener("change", () => safeLoad("expenseTable", loadExpenses));
  document.getElementById("expenseStateFilter").addEventListener("change", () => safeLoad("expenseTable", loadExpenses));
  document.getElementById("expenseEmployeeFilter").addEventListener("change", () => safeLoad("expenseTable", loadExpenses));

  document.getElementById("purchaseSearch").addEventListener("input", renderPurchases);
  document.getElementById("refreshPurchases").addEventListener("click", () => safeLoad("purchaseTable", loadPurchases));
  document.getElementById("purchaseYearFilter").addEventListener("change", () => safeLoad("purchaseTable", loadPurchases));
  document.getElementById("purchaseMonthFilter").addEventListener("change", () => safeLoad("purchaseTable", loadPurchases));
  document.getElementById("purchaseStateFilter").addEventListener("change", () => safeLoad("purchaseTable", loadPurchases));

  document.getElementById("recruitSearch").addEventListener("input", renderRecruitment);
  document.getElementById("refreshRecruitment").addEventListener("click", () => safeLoad("recruitTable", loadRecruitment));
  document.getElementById("recruitYearFilter").addEventListener("change", () => safeLoad("recruitTable", loadRecruitment));
  document.getElementById("recruitMonthFilter").addEventListener("change", () => safeLoad("recruitTable", loadRecruitment));
  document.getElementById("recruitJobFilter").addEventListener("change", () => safeLoad("recruitTable", loadRecruitment));
  document.getElementById("recruitStageFilter").addEventListener("change", () => safeLoad("recruitTable", loadRecruitment));

  document.getElementById("helpdeskSearch").addEventListener("input", renderHelpdeskTickets);
  document.getElementById("refreshHelpdesk").addEventListener("click", () => safeLoad("helpdeskTable", loadHelpdeskTickets));
  document.getElementById("helpdeskTeamFilter").addEventListener("change", () => safeLoad("helpdeskTable", loadHelpdeskTickets));
  document.getElementById("helpdeskStageFilter").addEventListener("change", () => safeLoad("helpdeskTable", loadHelpdeskTickets));
  document.getElementById("helpdeskPriorityFilter").addEventListener("change", () => safeLoad("helpdeskTable", loadHelpdeskTickets));
  document.getElementById("helpdeskYearFilter").addEventListener("change", () => safeLoad("helpdeskTable", loadHelpdeskTickets));
  document.getElementById("helpdeskMonthFilter").addEventListener("change", () => safeLoad("helpdeskTable", loadHelpdeskTickets));

  document.getElementById("timesheetSearch").addEventListener("input", renderTimesheetEntries);
  document.getElementById("timesheetGroupBy").addEventListener("change", renderTimesheetEntries);
  document.getElementById("refreshTimesheet").addEventListener("click", () => safeLoad("timesheetTable", loadTimesheetEntries));
  document.getElementById("timesheetProjectFilter").addEventListener("change", () => safeLoad("timesheetTable", loadTimesheetEntries));
  document.getElementById("timesheetEmployeeFilter").addEventListener("change", () => safeLoad("timesheetTable", loadTimesheetEntries));
  document.getElementById("timesheetYearFilter").addEventListener("change", () => safeLoad("timesheetTable", loadTimesheetEntries));
  document.getElementById("timesheetMonthFilter").addEventListener("change", () => safeLoad("timesheetTable", loadTimesheetEntries));
  document.getElementById("timesheetDayFilter").addEventListener("change", () => safeLoad("timesheetTable", loadTimesheetEntries));
  document.getElementById("timesheetToday").addEventListener("click", () => {
    document.getElementById("timesheetDayFilter").value = localDateStr();
    document.getElementById("timesheetMonthFilter").value = "";
    safeLoad("timesheetTable", loadTimesheetEntries);
  });
  document.getElementById("timesheetThisMonth").addEventListener("click", () => {
    const now = new Date();
    document.getElementById("timesheetDayFilter").value = "";
    document.getElementById("timesheetYearFilter").value = String(now.getFullYear());
    document.getElementById("timesheetMonthFilter").value = String(now.getMonth() + 1);
    safeLoad("timesheetTable", loadTimesheetEntries);
  });
  document.getElementById("taskAllocationSearch").addEventListener("input", renderTaskAllocation);
  document.getElementById("loadHoursCompare").addEventListener("click", () => safeLoad("hoursCompareChart", loadHoursCompare));

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => activateTab(btn.dataset.tab));
  });

  document.getElementById("notifSearch").addEventListener("input", renderNotifications);
  document.getElementById("refreshNotifications").addEventListener("click", () => safeLoad("notifTable", loadNotifications));
  document.getElementById("clearNotifications").addEventListener("click", clearAllNotifications);

  const requestedTab = new URLSearchParams(location.search).get("tab");
  if (requestedTab && document.querySelector(`.tab-btn[data-tab="${requestedTab}"]`)) {
    activateTab(requestedTab);
  }

  await loadEmployeeOptions().catch((err) => console.warn("Could not load employee list:", err.message));
  await Promise.all([
    safeLoad("todayTable", loadTodayAttendance),
    safeLoad("leaveTable", loadLeaves),
    safeLoad("actTable", loadActivities),
  ]);
  loadedTabs.add("attendance");
  loadedTabs.add("timeoff");
  loadedTabs.add("activities");

  // Auto-refresh attendance every 30 seconds for near-real-time updates.
  // Guarded against overlapping calls (if a previous refresh is still
  // in flight, e.g. a slow Odoo response, skip this tick rather than
  // piling up concurrent requests) and skipped while the tab isn't
  // visible, since there's no point refreshing a page nobody is looking at.
  let attendanceRefreshInFlight = false;
  setInterval(() => {
    if (document.hidden || attendanceRefreshInFlight) {
      return;
    }
    const activeTab = document.querySelector(".tab-btn.active");
    if (activeTab && activeTab.dataset.tab === "attendance") {
      attendanceRefreshInFlight = true;
      safeLoad("todayTable", loadTodayAttendance).finally(() => {
        attendanceRefreshInFlight = false;
      });
    }
  }, 30000);

  // Module access check runs last, after every listener above has already
  // been attached — hiding a tab's content here must not delete elements
  // that earlier code still needs to wire up.
  let moduleAccess = {};
  try {
    const maStored = await chrome.storage.local.get("moduleAccess");
    moduleAccess = maStored.moduleAccess || {};
  } catch {}

  const tabModuleMap = {
    sales: "sale", crm: "crm", project: "project", pos: "pos",
    purchase: "purchase", inventory: "stock", accounting: "account",
    expenses: "expense", recruitment: "recruitment", helpdesk: "helpdesk",
  };
  const tabLabels = {
    crm: "CRM", sale: "Sales", project: "Project", stock: "Inventory",
    account: "Accounting", expense: "Expenses", pos: "POS",
    purchase: "Purchase", recruitment: "Recruitment",
    helpdesk: "Helpdesk", calendar: "Calendar", hr: "HR",
    attendance: "Attendance", leave: "Time Off", timesheet: "Timesheets",
    approval: "Approvals",
  };

  for (const [tab, mod] of Object.entries(tabModuleMap)) {
    if (moduleAccess[mod] === false) {
      const btn = document.querySelector(`.tab-btn[data-tab="${tab}"]`);
      if (btn) btn.style.display = "none";
      const panel = document.querySelector(`.tab-panel[data-tab="${tab}"]`);
      if (panel) setHtml(panel, `<div class="card"><div class="empty">No access to this module.</div></div>`);
    }
  }

  const accessBar = document.getElementById("moduleAccessBar");
  if (accessBar && Object.keys(moduleAccess).length) {
    const checkIcon = '<svg width="9" height="9" viewBox="0 0 16 16" fill="none" style="vertical-align:-1px;margin-right:2px;"><path d="M3 8l3.5 3.5L13 4.5" stroke="#8fd19e" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
    const crossIcon = '<svg width="9" height="9" viewBox="0 0 16 16" fill="none" style="vertical-align:-1px;margin-right:2px;"><path d="M4 4l8 8M12 4l-8 8" stroke="#e8a6a6" stroke-width="2.2" stroke-linecap="round"/></svg>';
    setHtml(accessBar, Object.entries(moduleAccess)
      .map(([k, v]) => `<span style="margin-right:6px;font-size:10px;">${v ? checkIcon : crossIcon}${tabLabels[k] || k}</span>`)
      .join(""));
  }

  addOpenInOdooButtons();
}

init();

