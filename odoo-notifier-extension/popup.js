const lastCheck = document.getElementById("lastCheck");
const tabNavEl = document.getElementById("tabNav");
const statsCardEl = document.getElementById("statsCard");
const logEl = document.getElementById("log");
const approvalsEl = document.getElementById("approvals");

function round(n, d = 1) {
  return Math.round(n * 10 ** d) / 10 ** d;
}

// Odoo displays durations as H:MM (e.g. "6:27"), not decimal hours — "6.45"
// reads like 6h45m to a human but is actually 6h27m (0.45 * 60 = 27).
function formatHoursMinutes(decimalHours) {
  const totalMinutes = Math.round(decimalHours * 60);
  const h = Math.floor(totalMinutes / 60);
  const m = totalMinutes % 60;
  return `${h}:${String(m).padStart(2, "0")}`;
}

const HTML_ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => HTML_ESCAPES[c]);
}

// The MV3 service worker can be asleep when the popup opens and fires
// several messages at once; give it one chance to wake up and respond.
async function safeSendMessage(message, allowRetry = true) {
  let res;
  try {
    res = await chrome.runtime.sendMessage(message);
  } catch {
    res = undefined;
  }
  if (!res) {
    if (allowRetry) {
      await new Promise((r) => setTimeout(r, 300));
      return safeSendMessage(message, false);
    }
    return { ok: false, error: "Could not reach the extension background script." };
  }
  return res;
}

// --- Live "hours worked today" ticker, derived from check-in/check-out —
// purely a display computed in the browser, never written back to Odoo. ---
let hoursTickInterval = null;

// hoursWorkedTodaySeconds is the sum of every COMPLETED check-in/check-out
// session today (handles multiple sessions, e.g. a lunch break, correctly —
// it's not just "now minus the latest check-in"). If currently clocked in,
// the open session's elapsed time is added live on top of that base.
function hoursWorkedRow(d) {
  if (d.hoursWorkedTodaySeconds == null) {
    return null;
  }
  if (d.isCheckedIn) {
    return ["Hours worked today", `<span id="liveHoursTicker">0:00:00</span>`];
  }
  return ["Hours worked today", formatClock(d.hoursWorkedTodaySeconds)];
}

// Only present when dotbd_hr_zk_attendance_suite is installed.
function lateStatusRow(d) {
  if (d.isLateToday == null) {
    return null;
  }
  if (!d.isLateToday) {
    return ["Today's status", `<span style="color:#2e7d32;font-weight:600;">On time</span>`];
  }
  return ["Today's status", `<span style="color:#c62828;font-weight:600;">Late ${Number(d.lateMinutesToday) || 0}m</span>`];
}

function startHoursTicker(baseSeconds, currentSessionStartIso) {
  clearInterval(hoursTickInterval);
  const startedAt = new Date(currentSessionStartIso.replace(" ", "T") + "Z").getTime();
  const tick = () => {
    const el = document.getElementById("liveHoursTicker");
    if (!el) {
      clearInterval(hoursTickInterval);
      return;
    }
    el.textContent = formatClock(baseSeconds + (Date.now() - startedAt) / 1000);
  };
  tick();
  hoursTickInterval = setInterval(tick, 1000);
}

// --- Task timer ---
let timerTickInterval = null;

function formatClock(totalSeconds) {
  const h = Math.floor(totalSeconds / 3600);
  const m = Math.floor((totalSeconds % 3600) / 60);
  const s = Math.floor(totalSeconds % 60);
  return `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function showTimerRunning(activeTimer) {
  document.getElementById("timerIdle").style.display = "none";
  document.getElementById("timerRunning").style.display = "";
  document.getElementById("timerTaskName").textContent = activeTimer.taskName;
  clearInterval(timerTickInterval);
  const clockEl = document.getElementById("timerClock");
  const tick = () => {
    clockEl.textContent = formatClock((Date.now() - activeTimer.startedAt) / 1000);
  };
  tick();
  timerTickInterval = setInterval(tick, 1000);
}

function showTimerIdle() {
  clearInterval(timerTickInterval);
  document.getElementById("timerIdle").style.display = "";
  document.getElementById("timerRunning").style.display = "none";
}

function showTimerError(message) {
  const el = document.getElementById("timerError");
  el.textContent = message;
  el.style.display = "";
}

function clearTimerError() {
  const el = document.getElementById("timerError");
  el.textContent = "";
  el.style.display = "none";
}

let allTimerTasks = [];

function renderTimerTaskOptions(filterText = "") {
  const select = document.getElementById("timerTaskSelect");
  const search = filterText.trim().toLowerCase();
  const previousValue = select.value;
  const filtered = !search
    ? allTimerTasks
    : allTimerTasks.filter(
        (t) =>
          (t.name || "").toLowerCase().includes(search) ||
          (t.project_id ? t.project_id[1] : "").toLowerCase().includes(search)
      );
  if (filtered.length === 0) {
    select.innerHTML = `<option value="">No matching tasks</option>`;
    return;
  }
  select.innerHTML = filtered
    .map(
      (t) =>
        `<option value="${t.id}" data-project="${t.project_id ? t.project_id[0] : ""}">${escapeHtml(t.name)}${t.project_id ? ` (${escapeHtml(t.project_id[1])})` : ""}</option>`
    )
    .join("");
  // Keep the same task selected across a filter keystroke, if it still matches.
  if (filtered.some((t) => String(t.id) === previousValue)) {
    select.value = previousValue;
  }
}

async function loadTimerTasks() {
  const select = document.getElementById("timerTaskSelect");
  const { uid } = await chrome.storage.local.get("uid");
  if (!uid) {
    select.innerHTML = `<option value="">Log in first (see Settings)</option>`;
    return;
  }
  const res = await safeSendMessage({
    type: "call-kw",
    payload: {
      model: "project.task",
      method: "search_read",
      args: [
        [
          ["user_ids", "in", [uid]],
          ["state", "not in", ["1_done", "1_canceled"]],
        ],
        ["name", "project_id"],
      ],
      kwargs: { order: "name asc", limit: 200 },
    },
  });
  if (!res.ok) {
    select.innerHTML = `<option value="">Couldn't load tasks</option>`;
    return;
  }
  // Defensive dedupe by id — a many2many "in" domain (user_ids) can in rare
  // cases hand back the same task id more than once depending on the
  // underlying join; if the same id shows up twice it's the same record,
  // so only the first copy is kept. Two DIFFERENT ids that happen to share
  // a name (e.g. a duplicated/recurring task in Odoo itself) are left as-is
  // since they're genuinely separate records — that's a data issue in
  // Odoo's Project app to clean up there, not something to hide here.
  const seen = new Set();
  allTimerTasks = (res.result || []).filter((t) => {
    if (seen.has(t.id)) return false;
    seen.add(t.id);
    return true;
  });
  renderTimerTaskOptions(document.getElementById("timerTaskSearch").value);
}

async function loadMyTimesheet() {
  const listEl = document.getElementById("myTimesheetList");
  const { uid } = await chrome.storage.local.get("uid");
  if (!uid) {
    listEl.innerHTML = `<div class="empty">Log in first (see Settings)</div>`;
    return;
  }
  const today = new Date();
  const todayStr = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  const res = await safeSendMessage({
    type: "call-kw",
    payload: {
      model: "account.analytic.line",
      method: "search_read",
      args: [
        [
          ["user_id", "=", uid],
          ["date", "=", todayStr],
        ],
        ["task_id", "project_id", "name", "unit_amount"],
      ],
      kwargs: { order: "id desc", limit: 20 },
    },
  });
  if (!res.ok) {
    listEl.innerHTML = `<div class="empty">Couldn't load: ${escapeHtml(res.error)}</div>`;
    return;
  }
  const rows = res.result || [];
  if (!rows.length) {
    listEl.innerHTML = `<div class="empty">No timesheet entries logged today.</div>`;
    return;
  }
  const total = rows.reduce((sum, r) => sum + r.unit_amount, 0);
  listEl.innerHTML =
    rows
      .map(
        (r) => `
        <div class="log-item">
          <div class="log-title">${escapeHtml(r.task_id ? r.task_id[1] : r.project_id ? r.project_id[1] : "—")}</div>
          <div class="log-body">${escapeHtml(r.name || "")}</div>
          <div class="log-time">${formatHoursMinutes(r.unit_amount)}</div>
        </div>`
      )
      .join("") + `<div class="log-time" style="text-align:right;font-weight:700;margin-top:4px;">Total: ${formatHoursMinutes(total)}</div>`;
}

async function initTimer() {
  const statusRes = await safeSendMessage({ type: "get-timer-status" });
  if (statusRes.ok && statusRes.activeTimer) {
    showTimerRunning(statusRes.activeTimer);
  } else {
    showTimerIdle();
    await loadTimerTasks();
  }

  document.getElementById("timerTaskSearch").addEventListener("input", (e) => {
    renderTimerTaskOptions(e.target.value);
  });

  document.getElementById("timerStart").addEventListener("click", async () => {
    const select = document.getElementById("timerTaskSelect");
    const taskId = Number(select.value);
    if (!taskId) return;
    const option = select.selectedOptions[0];
    const taskName = option.textContent;
    const projectId = option.dataset.project ? Number(option.dataset.project) : null;
    const btn = document.getElementById("timerStart");
    btn.disabled = true;
    clearTimerError();
    const res = await safeSendMessage({
      type: "start-timer",
      payload: { taskId, taskName, projectId },
    });
    btn.disabled = false;
    if (res.ok) {
      showTimerRunning(res.activeTimer);
    } else {
      // Most common real-world cause: the task's project has "Timesheets"
      // turned off (Project > Settings > Time Management), so Odoo refuses
      // to create the account.analytic.line this timer writes to. Showing
      // Odoo's own error message (rather than failing silently) is what
      // actually tells the user that, instead of the button just doing
      // nothing and leaving them guessing.
      showTimerError(`Could not start timer: ${res.error || "unknown error"}`);
    }
  });

  document.getElementById("timerStop").addEventListener("click", async () => {
    const btn = document.getElementById("timerStop");
    const description = document.getElementById("timerDescription").value.trim();
    btn.disabled = true;
    clearTimerError();
    const res = await safeSendMessage({ type: "stop-timer", payload: { description } });
    btn.disabled = false;
    if (res.ok) {
      showTimerIdle();
      await loadTimerTasks();
      await loadMyTimesheet();
    } else {
      showTimerError(`Could not stop timer: ${res.error || "unknown error"}`);
    }
  });
}

async function refreshStatus() {
  const { odooUrl } = await chrome.storage.local.get("odooUrl");
  lastCheck.textContent = odooUrl ? `Watching: ${odooUrl}` : "No Odoo URL configured yet.";
}

async function loadServerStatus() {
  const dot = document.getElementById("serverStatusDot");
  const text = document.getElementById("serverStatusText");
  const { status, checkedAt } = await safeSendMessage({ type: "get-server-status" });
  if (!status) {
    dot.style.background = "#999";
    text.textContent = "Server status not checked yet";
    return;
  }
  const when = checkedAt ? new Date(checkedAt).toLocaleTimeString() : "";
  if (status === "online") {
    dot.style.background = "#2e7d32";
    text.textContent = `Server online (checked ${when})`;
  } else {
    dot.style.background = "#c62828";
    text.textContent = `Server offline (checked ${when})`;
  }
}

function fmtTime(iso) {
  if (!iso) return "—";
  return new Date(iso.replace(" ", "T") + "Z").toLocaleString();
}

function fmtDate(iso) {
  if (!iso) return "—";
  return new Date(iso).toLocaleDateString();
}

function buildTabs(d) {
  return [
    {
      key: "work",
      label: "Work",
      rows: [
        ["Checked in", fmtTime(d.checkIn)],
        ["Checked out", fmtTime(d.checkOut)],
        hoursWorkedRow(d),
        lateStatusRow(d),
        ["Open tasks", d.tasksOpen],
        ["Projects", d.projectsCount],
        d.timesheetHoursToday != null && ["Timesheet hours today", formatHoursMinutes(d.timesheetHoursToday)],
      ],
    },
    {
      key: "timeoff",
      label: "Time Off",
      rows: [
        ["Time off pending", d.leavePending],
        ["Time off approved", d.leaveApproved],
        d.lastTimeOff !== undefined && [
          "Last time off",
          d.lastTimeOff
            ? `${fmtDate(d.lastTimeOff.date)} · ${round(d.lastTimeOff.days)}d (${escapeHtml(d.lastTimeOff.type)})`
            : "—",
        ],
        ["Time off this month", d.timeOffDaysThisMonth != null ? `${round(d.timeOffDaysThisMonth)}d` : null],
        ["Time off this year", d.timeOffDaysThisYear != null ? `${round(d.timeOffDaysThisYear)}d` : null],
        [
          "Next holiday",
          d.nextHoliday ? `${escapeHtml(d.nextHoliday.name)} (${fmtDate(d.nextHoliday.date)})` : "—",
        ],
        [
          "Next mandatory day",
          d.nextMandatoryDay ? `${escapeHtml(d.nextMandatoryDay.name)} (${fmtDate(d.nextMandatoryDay.date)})` : "—",
        ],
      ],
    },
    {
      key: "sales",
      label: "Sales/CRM",
      rows: [
        d.crmLeadsAssigned != null && ["CRM leads assigned", d.crmLeadsAssigned],
        d.quotationsSent != null && ["Quotations sent", d.quotationsSent],
        d.salesThisMonth != null && ["Sales this month", round(d.salesThisMonth, 2)],
        d.posOrdersToday != null && ["POS orders today", d.posOrdersToday],
        d.posSalesToday != null && ["POS sales today", round(d.posSalesToday, 2)],
        d.posOpenSession != null && ["Your open POS session", d.posOpenSession > 0 ? "Yes" : "No"],
        d.posOpenSessionsAll != null && ["Open POS sessions (all)", d.posOpenSessionsAll],
      ],
    },
    {
      key: "ops",
      label: "Ops",
      rows: [
        d.ticketsAssigned != null && ["Helpdesk tickets", d.ticketsAssigned],
        d.todaysMeetings != null && ["Today's meetings", d.todaysMeetings],
        d.transfersWaitingValidation != null && ["Transfers to validate", d.transfersWaitingValidation],
        d.overdueInvoicesCount != null && [
          "Overdue invoices",
          `${d.overdueInvoicesCount} (${round(d.overdueInvoicesAmount, 2)})`,
        ],
        d.pendingApprovals != null && ["Pending approvals", d.pendingApprovals],
      ],
    },
    {
      key: "expenses",
      label: "Expenses",
      rows: [
        d.myExpensesPending != null && ["My pending expenses", d.myExpensesPending],
        d.myExpensesTotal != null && ["Pending amount", round(d.myExpensesTotal, 2)],
        d.expensesPendingApproval != null && ["Awaiting my approval", d.expensesPendingApproval],
      ],
    },
    {
      key: "purchase",
      label: "Purchase",
      rows: [
        d.purchaseDraft != null && ["RFQs (Draft)", d.purchaseDraft],
        d.purchaseToApprove != null && ["To Approve", d.purchaseToApprove],
        d.purchaseTotal != null && ["Confirmed this month", round(d.purchaseTotal, 2)],
      ],
    },
    {
      key: "recruitment",
      label: "Recruitment",
      rows: [
        d.applicantsNew != null && ["New applicants", d.applicantsNew],
        d.applicantsInProgress != null && ["Total in pipeline", d.applicantsInProgress],
      ],
    },
  ]
    .map((tab) => ({ ...tab, rows: tab.rows.filter((row) => row && row[1] != null) }))
    .filter((tab) => tab.rows.length > 0);
}

let activeTab = "work";

let lastDashboardData = null;

function renderStatsTab(tabs) {
  const current = tabs.find((t) => t.key === activeTab) || tabs[0];
  if (!current) {
    statsCardEl.innerHTML = `<div class="empty">No data.</div>`;
    return;
  }
  statsCardEl.className = "card stats tab-panel active";
  statsCardEl.innerHTML = current.rows
    .map(
      ([label, value]) =>
        `<div class="stat-tile"><div class="stat-label">${label}</div><div class="stat-value">${value}</div></div>`
    )
    .join("");

  if (current.key === "work" && lastDashboardData?.isCheckedIn) {
    startHoursTicker(lastDashboardData.hoursWorkedTodaySeconds, lastDashboardData.currentSessionStart);
  } else {
    clearInterval(hoursTickInterval);
  }

  if (current.key === "timeoff") {
    const requestBtn = document.createElement("button");
    requestBtn.style.gridColumn = "1 / -1";
    requestBtn.style.marginTop = "6px";
    requestBtn.id = "requestTimeOff";
    requestBtn.textContent = "Request time off";
    requestBtn.addEventListener("click", async () => {
      const { odooUrl } = await chrome.storage.local.get("odooUrl");
      const url = `${odooUrl}/web#action=hr_holidays.hr_leave_action_new_request&view_type=form&id=`;
      chrome.tabs.create({ url });
    });
    statsCardEl.appendChild(requestBtn);
  }
}

async function loadStats() {
  statsCardEl.innerHTML = `<div class="empty">Loading…</div>`;
  const res = await safeSendMessage({ type: "get-dashboard" });
  if (!res.ok) {
    statsCardEl.innerHTML = `<div class="empty">Couldn't load: ${res.error}</div>`;
    return;
  }
  const d = res.result;
  lastDashboardData = d;
  const tabs = buildTabs(d);
  if (!tabs.find((t) => t.key === activeTab)) {
    activeTab = tabs[0]?.key;
  }

  tabNavEl.innerHTML = "";
  for (const tab of tabs) {
    const btn = document.createElement("button");
    btn.className = "tab-btn" + (tab.key === activeTab ? " active" : "");
    btn.textContent = tab.label;
    btn.addEventListener("click", () => {
      activeTab = tab.key;
      tabNavEl.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      renderStatsTab(tabs);
    });
    tabNavEl.appendChild(btn);
  }
  renderStatsTab(tabs);

  renderApprovals(d.pendingApprovalsList || []);
}

function renderApprovals(list) {
  if (!approvalsEl) return;
  if (!list.length) {
    approvalsEl.innerHTML = "";
    approvalsEl.style.display = "none";
    return;
  }
  approvalsEl.style.display = "";
  approvalsEl.innerHTML = "";
  for (const approval of list) {
    const row = document.createElement("div");
    row.className = "approval-row";
    const name = document.createElement("span");
    name.textContent = approval.name;
    const approveBtn = document.createElement("button");
    approveBtn.textContent = "Approve";
    approveBtn.className = "approve-btn";
    const refuseBtn = document.createElement("button");
    refuseBtn.textContent = "Refuse";
    refuseBtn.className = "refuse-btn";
    const act = (type, btn) => async () => {
      approveBtn.disabled = refuseBtn.disabled = true;
      btn.textContent = "…";
      const res = await safeSendMessage({ type, payload: { requestId: approval.requestId } });
      if (res.ok) {
        row.remove();
      } else {
        btn.textContent = "Failed";
        approveBtn.disabled = refuseBtn.disabled = false;
      }
    };
    approveBtn.addEventListener("click", act("approve-request", approveBtn));
    refuseBtn.addEventListener("click", act("refuse-request", refuseBtn));
    row.appendChild(name);
    row.appendChild(approveBtn);
    row.appendChild(refuseBtn);
    approvalsEl.appendChild(row);
  }
}

// Mirrors dashboard.js's notificationTargetUrl — builds a link to open the
// exact record/chat a notification was about.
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

async function removeLogEntry(id) {
  const { notificationLog } = await chrome.storage.local.get("notificationLog");
  const updated = (notificationLog || []).filter((e) => e.id !== id);
  await chrome.storage.local.set({ notificationLog: updated });
  await chrome.storage.local.remove(`map_${id}`);
  chrome.notifications.clear(id);
  await safeSendMessage({ type: "recompute-badge" });
}

async function loadLog() {
  const { notificationLog } = await chrome.storage.local.get("notificationLog");
  if (!notificationLog || notificationLog.length === 0) {
    logEl.innerHTML = `<div class="empty">No notifications yet.</div>`;
    return;
  }
  logEl.innerHTML = "";
  for (const entry of notificationLog) {
    const item = document.createElement("div");
    item.className = "log-item";

    const header = document.createElement("div");
    header.className = "log-header";
    const titleEl = document.createElement("div");
    titleEl.className = "log-title";
    const targetUrl = notificationTargetUrl(entry.target);
    if (targetUrl) {
      const link = document.createElement("a");
      link.href = targetUrl;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = entry.title;
      link.style.color = "inherit";
      titleEl.appendChild(link);
    } else {
      titleEl.textContent = entry.title;
    }
    const removeBtn = document.createElement("button");
    removeBtn.className = "log-remove";
    removeBtn.title = "Remove";
    removeBtn.textContent = "×";
    removeBtn.addEventListener("click", async () => {
      await removeLogEntry(entry.id);
      item.remove();
      const { notificationLog: remaining } = await chrome.storage.local.get("notificationLog");
      if (!remaining || remaining.length === 0) {
        logEl.innerHTML = `<div class="empty">No notifications yet.</div>`;
      }
    });
    header.appendChild(titleEl);
    header.appendChild(removeBtn);

    const bodyEl = document.createElement("div");
    bodyEl.className = "log-body";
    bodyEl.textContent = entry.body.slice(0, 140);

    const timeEl = document.createElement("div");
    timeEl.className = "log-time";
    timeEl.textContent = new Date(entry.time).toLocaleString();

    item.appendChild(header);
    item.appendChild(bodyEl);
    item.appendChild(timeEl);

    if (entry.target?.kind === "channel") {
      const replyRow = document.createElement("div");
      replyRow.className = "reply-row";
      const input = document.createElement("input");
      input.placeholder = "Reply…";
      const sendBtn = document.createElement("button");
      sendBtn.textContent = "Send";
      sendBtn.addEventListener("click", async () => {
        const body = input.value.trim();
        if (!body) return;
        sendBtn.disabled = true;
        sendBtn.textContent = "…";
        const res = await safeSendMessage({
          type: "send-reply",
          payload: { channelId: entry.target.channelId, body },
        });
        sendBtn.disabled = false;
        sendBtn.textContent = res.ok ? "Sent" : "Failed";
        if (res.ok) {
          input.value = "";
          // Replying counts as handling it — dismiss the desktop toast and
          // remove the log entry itself, same as snooze/dismiss do, instead
          // of leaving an already-replied-to item sitting in the list.
          chrome.notifications.clear(entry.id);
          await removeLogEntry(entry.id);
          item.remove();
          const { notificationLog: remaining } = await chrome.storage.local.get("notificationLog");
          if (!remaining || remaining.length === 0) {
            logEl.innerHTML = `<div class="empty">No notifications yet.</div>`;
          }
        }
      });
      replyRow.appendChild(input);
      replyRow.appendChild(sendBtn);
      item.appendChild(replyRow);
    }
    if (entry.target?.kind === "reminder") {
      const snoozeBtn = document.createElement("button");
      snoozeBtn.className = "snooze-btn";
      snoozeBtn.textContent = "Snooze 1h";
      snoozeBtn.addEventListener("click", async () => {
        snoozeBtn.disabled = true;
        await safeSendMessage({
          type: "snooze-reminder",
          payload: { snoozeKey: entry.target.snoozeKey },
        });
        await removeLogEntry(entry.id);
        item.remove();
      });
      item.appendChild(snoozeBtn);
    }
    logEl.appendChild(item);
  }
}

document.getElementById("checkNow").addEventListener("click", async () => {
  lastCheck.textContent = "Checking…";
  await safeSendMessage({ type: "poll-now" });
  await Promise.all([refreshStatus(), loadLog(), loadServerStatus()]);
});

document.getElementById("openOptions").addEventListener("click", () => {
  chrome.runtime.openOptionsPage();
});

document.getElementById("openDashboard").addEventListener("click", () => {
  chrome.tabs.create({ url: chrome.runtime.getURL("dashboard.html") });
});

document.getElementById("viewAllNotifications").addEventListener("click", () => {
  chrome.tabs.create({ url: chrome.runtime.getURL("dashboard.html?tab=notifications") });
});

refreshStatus();
loadServerStatus();
loadStats();
loadLog();
initTimer();
loadMyTimesheet();
initLunch();

// --- Lunch vote ---
function escapeLunch(text) {
  const div = document.createElement("div");
  div.textContent = text == null ? "" : String(text);
  return div.innerHTML;
}

async function castLunch(choice) {
  const errEl = document.getElementById("lunchError");
  errEl.style.display = "none";
  const res = await chrome.runtime.sendMessage({ type: "cast-lunch-vote", payload: { choice } });
  if (!res?.ok) {
    errEl.textContent = res?.error || "Vote failed.";
    errEl.style.display = "";
    return;
  }
  loadLunch();
}

async function loadLunch() {
  const heading = document.getElementById("lunchHeading");
  const card = document.getElementById("lunchCard");
  let res;
  try {
    res = await chrome.runtime.sendMessage({ type: "get-lunch" });
  } catch (e) {
    res = null;
  }
  const state = res?.ok ? res.state : null;
  if (!state || !state.eligible) {
    heading.style.display = "none";
    card.style.display = "none";
    return; // module not installed / not an eligible voter -> hide entirely
  }
  heading.style.display = "";
  card.style.display = "";

  const statusEl = document.getElementById("lunchStatus");
  const buttonsEl = document.getElementById("lunchButtons");
  const countsEl = document.getElementById("lunchCounts");
  const overviewEl = document.getElementById("lunchOverview");

  if (state.offDay) {
    statusEl.textContent = "No lunch voting today (Friday off).";
    buttonsEl.style.display = "none";
    countsEl.textContent = "";
    overviewEl.innerHTML = "";
    return;
  }

  const window = `Voting window: ${state.openHm}–${state.closeHm}`;
  let status = state.notYet ? `${window} — not open yet.` : state.isOpen ? `${window} — open now.` : `${window} — closed.`;
  if (state.payNote) status += `\n${state.payNote}`;
  if (state.myChoice) status = `You voted: ${state.myChoice === "yes" ? "Yes 🍽️" : "No"}.\n${status}`;
  if (!state.checkedIn) status = `⚠ You must check in today before you can vote for lunch.\n${status}`;
  statusEl.textContent = status;

  const canVote = state.isOpen && state.checkedIn;
  buttonsEl.style.display = canVote ? "flex" : "none";
  document.getElementById("lunchYes").textContent = state.myChoice === "yes" ? "Yes 🍽️ ✓" : "Yes 🍽️";
  document.getElementById("lunchNo").textContent = state.myChoice === "no" ? "No ✓" : "No";
  countsEl.textContent = `Yes: ${state.yesCount}  ·  No: ${state.noCount}  ·  Total: ${state.totalCount}`;

  const overview = res.overview;
  if (overview) {
    const group = (title, names, color) =>
      `<div style="font-weight:700;${color ? `color:${color};` : ""}margin-top:4px;">${title} (${names.length})</div>` +
      `<div>${names.length ? escapeLunch(names.join(", ")) : "—"}</div>`;
    overviewEl.innerHTML =
      group("Yes", overview.yes || [], "#1e8e3e") +
      group("No", overview.no || [], "#c62828") +
      group("Not voted", overview.notVoted || [], "");
  } else {
    overviewEl.innerHTML = "";
  }
}

function initLunch() {
  document.getElementById("lunchYes").addEventListener("click", () => castLunch("yes"));
  document.getElementById("lunchNo").addEventListener("click", () => castLunch("no"));
  loadLunch();
}
