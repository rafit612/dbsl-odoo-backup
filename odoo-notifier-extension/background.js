// Odoo Notifier — background service worker
// Logs into Odoo itself (db/login/password) and polls two notification
// sources over JSON-RPC:
//   1. "Inbox" messages (mentions, assignments, followed-record updates —
//      anything with needaction=True, on any model).
//   2. Discuss channel / direct-message messages (chats, group channels,
//      OdooBot, system channels like "Administrators").
// A desktop notification is raised for each new one; clicking it opens the
// right place in Odoo.

const ALARM_NAME = "odoo-notifier-poll";
const SERVER_STATUS_ALARM_NAME = "odoo-notifier-server-status";
const SERVER_STATUS_INTERVAL_MINUTES = 10;
const DEFAULT_INTERVAL_MINUTES = 1;
const NOTIFICATION_LOG_LIMIT = 30;

async function getSettings() {
  const stored = await chrome.storage.local.get([
    "odooUrl",
    "db",
    "login",
    "password",
    "pollMinutes",
    "lastMessageId",
    "lastChannelMessageId",
    "partnerId",
    "uid",
    "mute",
  ]);
  return {
    odooUrl: (stored.odooUrl || "").replace(/\/+$/, ""),
    db: stored.db || "",
    login: stored.login || "",
    password: stored.password || "",
    pollMinutes: stored.pollMinutes || DEFAULT_INTERVAL_MINUTES,
    lastMessageId: stored.lastMessageId || 0,
    lastChannelMessageId: stored.lastChannelMessageId || 0,
    partnerId: stored.partnerId || null,
    uid: stored.uid || null,
    mute: stored.mute || {},
  };
}

// --- RPC layer ---
// Uses Odoo's stateless external API (/jsonrpc -> common.authenticate +
// object.execute_kw) instead of the cookie-based /web/session/authenticate +
// /web/dataset/call_kw. This is the same mechanism Odoo's own XML-RPC/JSON-RPC
// integrations use, and — critically — it's the only auth path that accepts
// an Odoo API key in place of the real account password (api keys are
// rejected by the cookie-based login because Odoo treats that as an
// "interactive" login; the external API path is explicitly non-interactive).
// It also means 2FA-enabled accounts can be used here via an API key, since
// API keys bypass the 2FA challenge by design.

async function jsonRpc(odooUrl, route, params) {
  // Odoo 19 renamed type='json' to type='jsonrpc' and added a new Json2Dispatcher.
  // Sending 'application/json-rpc' Content-Type for v19+ ensures the request is
  // unambiguously routed to JsonRPCDispatcher instead of Json2Dispatcher.
  const { odooVersion } = await chrome.storage.local.get("odooVersion");
  const majorVersion = parseInt(String(odooVersion || "").split(".")[0], 10) || 0;
  const contentType = majorVersion >= 19 ? "application/json-rpc" : "application/json";

  const res = await fetch(`${odooUrl}${route}`, {
    method: "POST",
    headers: { "Content-Type": contentType },
    body: JSON.stringify({ jsonrpc: "2.0", method: "call", params }),
  });
  // A reverse proxy timeout, a 500 error page, or a redirect to an HTML
  // login page all come back with HTTP 200-ish bodies that aren't JSON —
  // res.json() then throws a cryptic "Unexpected token '<'", which is
  // meaningless to a user. Surface the real HTTP status instead.
  const rawText = await res.text();
  let data;
  try {
    data = JSON.parse(rawText);
  } catch {
    throw new Error(
      `Odoo returned a non-JSON response (HTTP ${res.status}). The server may be down, behind a login wall, or returning an error page.`
    );
  }
  if (data.error) {
    const err = new Error(data.error.data?.message || data.error.message || "Odoo RPC error");
    err.code = data.error.code;
    err.name2 = data.error.data?.name || ""; // e.g. "odoo.exceptions.AccessDenied"
    throw err;
  }
  return data.result;
}

async function fetchOdooVersion(odooUrl) {
  try {
    const version = await jsonRpc(odooUrl, "/jsonrpc", { service: "common", method: "version", args: [] });
    await chrome.storage.local.set({ odooVersion: version?.server_version || null });
  } catch {
    // Non-fatal — version is only used to pick a Content-Type header.
  }
}

async function authenticate(odooUrl, db, login, secret) {
  await fetchOdooVersion(odooUrl);
  const uid = await jsonRpc(odooUrl, "/jsonrpc", {
    service: "common",
    method: "authenticate",
    args: [db, login, secret, {}],
  });
  if (!uid) {
    throw new Error("Invalid database, username, or password/API key");
  }
  const [userRow] = await execObjectKw(odooUrl, db, uid, secret, "res.users", "read", [[uid], ["partner_id"]]);
  const partnerId = userRow?.partner_id ? userRow.partner_id[0] : null;
  await chrome.storage.local.set({ partnerId, uid });
  return { uid, partner_id: partnerId };
}

async function execObjectKw(odooUrl, db, uid, secret, model, method, args, kwargs = {}) {
  return jsonRpc(odooUrl, "/jsonrpc", {
    service: "object",
    method: "execute_kw",
    args: [db, uid, secret, model, method, args, kwargs],
  });
}

async function ensureLoggedIn(settings) {
  if (settings.uid) {
    return settings;
  }
  const auth = await authenticate(settings.odooUrl, settings.db, settings.login, settings.password);
  settings.partnerId = auth.partner_id;
  settings.uid = auth.uid;
  return settings;
}

// Models known to ship without a proper per-employee ir.rule in some
// installed third-party HR modules (e.g. dotbd_hr_zk_attendance_suite's
// "attendance.summary.analysis" has read access for regular employees but
// no record rule restricting it to their own data — a server-side gap).
// Odoo's own access rules are the real fix, but since we don't control
// that module, the extension refuses to ever query these models itself,
// as a hard client-side safety net against ever surfacing this kind of
// cross-employee data through the dashboard/popup.
const UNSAFE_MODELS = new Set(["attendance.summary.analysis"]);

async function callKwWithLogin(settings, model, method, args, kwargs = {}) {
  if (UNSAFE_MODELS.has(model)) {
    throw new Error(`Refusing to query "${model}" — known to lack per-employee access restrictions.`);
  }
  await ensureLoggedIn(settings);
  try {
    return await execObjectKw(settings.odooUrl, settings.db, settings.uid, settings.password, model, method, args, kwargs);
  } catch (err) {
    if (!err.name2?.endsWith("AccessDenied") || !settings.db || !settings.login) {
      throw err;
    }
    // The cached uid no longer matches the current secret (e.g. the
    // password/API key was changed, or revoked) — re-authenticate and retry once.
    settings.uid = null;
    await ensureLoggedIn(settings);
    return await execObjectKw(settings.odooUrl, settings.db, settings.uid, settings.password, model, method, args, kwargs);
  }
}

// --- Module access detection: probes each optional model to check if the
// user has read access. Results are cached in chrome.storage.local. ---
const MODULE_MODELS = {
  crm: "crm.lead",
  sale: "sale.order",
  helpdesk: "helpdesk.ticket",
  calendar: "calendar.event",
  stock: "stock.picking",
  account: "account.move",
  timesheet: "account.analytic.line",
  approval: "approval.approver",
  pos: "pos.session",
  expense: "hr.expense",
  project: "project.task",
  hr: "hr.employee",
  attendance: "hr.attendance",
  leave: "hr.leave",
  purchase: "purchase.order",
  recruitment: "hr.applicant",
  zkAttendance: "biometric.device.details",
};

async function checkModuleAccess(settings) {
  settings = await ensureLoggedIn(settings);
  const access = {};
  for (const [key, model] of Object.entries(MODULE_MODELS)) {
    try {
      await callKwWithLogin(settings, model, "check_access_rights", ["read"], { raise_exception: false });
      access[key] = true;
    } catch {
      access[key] = false;
    }
  }
  await chrome.storage.local.set({ moduleAccess: access });
  return access;
}

function stripHtml(html) {
  return (html || "")
    .replace(/<[^>]*>/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function isMuted(settings, category) {
  return Boolean(settings.mute && settings.mute[category]);
}

async function notifyAndRemember(notificationId, { title, body, odooUrl, target }) {
  await chrome.notifications.create(notificationId, {
    type: "basic",
    iconUrl: "icons/icon128.png",
    title,
    message: body.slice(0, 300),
    contextMessage: odooUrl.replace(/^https?:\/\//, ""),
    // The OS renders the notification's chrome (colors, shape, font) itself —
    // an extension can't restyle that — but it can add up to two action
    // buttons, which is the one bit of "design" actually under our control.
    buttons: [{ title: "Open in Odoo" }, { title: "Dismiss" }],
  });
  // Merge odooUrl into target itself (not just the top-level field) so the
  // popup/dashboard can build an "open in Odoo"/"open this chat" link from
  // target alone — matching what's already done for the click-to-open map.
  const targetWithUrl = { odooUrl, ...target };
  await chrome.storage.local.set({ [`map_${notificationId}`]: targetWithUrl });
  await appendToLog({ id: notificationId, title, body, odooUrl, target: targetWithUrl, time: Date.now() });
}

async function appendToLog(entry) {
  const { notificationLog } = await chrome.storage.local.get("notificationLog");
  const log = [entry, ...(notificationLog || [])].slice(0, NOTIFICATION_LOG_LIMIT);
  await chrome.storage.local.set({ notificationLog: log });
  await updateBadge(log.length);
}

async function updateBadge(count) {
  await chrome.action.setBadgeBackgroundColor({ color: "#714ba1" });
  await chrome.action.setBadgeText({ text: count > 0 ? String(count) : "" });
}

// --- Source 1: Inbox / needaction messages on any model ---
async function pollInbox(settings) {
  const { odooUrl } = settings;
  let { lastMessageId } = settings;

  if (!(await chrome.storage.local.get("inboxBaselineDone")).inboxBaselineDone) {
    // First run: don't flood with the entire historical backlog, just
    // record the current high-water mark and start notifying from here on.
    const latest = await callKwWithLogin(
      settings,
      "mail.message",
      "search_read",
      [[["needaction", "=", true]], ["id"]],
      { order: "id desc", limit: 1 }
    );
    lastMessageId = latest?.[0]?.id || 0;
    await chrome.storage.local.set({ lastMessageId, inboxBaselineDone: true });
    return;
  }

  const messages = await callKwWithLogin(
    settings,
    "mail.message",
    "search_read",
    [
      [
        ["needaction", "=", true],
        ["id", ">", lastMessageId],
      ],
      ["id", "subject", "body", "record_name", "model", "res_id", "author_id", "date"],
    ],
    { order: "id asc", limit: 50 }
  );

  let maxId = lastMessageId;
  const muted = isMuted(settings, "inbox");
  for (const msg of messages || []) {
    maxId = Math.max(maxId, msg.id);
    if (muted) {
      continue; // still advance the watermark so unmuting doesn't flood the backlog
    }
    const author = msg.author_id ? msg.author_id[1] : "Odoo";
    const title = msg.record_name ? `${author} — ${msg.record_name}` : author;
    const body = stripHtml(msg.body) || msg.subject || "New notification";

    await notifyAndRemember(`odoo-msg-${msg.id}`, {
      title,
      body,
      odooUrl,
      target: { kind: "record", model: msg.model, resId: msg.res_id },
    });
  }
  if (maxId !== lastMessageId) {
    await chrome.storage.local.set({ lastMessageId: maxId });
  }
}

// --- Source 2: Discuss channel / direct messages ---
async function pollChannels(settings) {
  const { odooUrl, partnerId } = settings;
  let { lastChannelMessageId } = settings;
  if (!partnerId) {
    return; // not yet known; will be set on next successful authenticate
  }

  // Defense-in-depth: only ever look at channels the polling user is actually
  // a member of. Without this, a message_type/model filter alone is not
  // enough to guarantee privacy — depending on the account's access rights,
  // mail.message reads on discuss.channel can return messages from channels
  // (including other people's private 1:1 chats) the user was never part of.
  // We explicitly scope every query below to membership, so a private chat
  // between two other people can never surface as a notification here.
  const myMemberships = await callKwWithLogin(
    settings,
    "discuss.channel.member",
    "search_read",
    [[["partner_id", "=", partnerId]], ["channel_id"]]
  );
  const myChannelIds = [...new Set((myMemberships || []).map((m) => m.channel_id[0]))];
  if (myChannelIds.length === 0) {
    return;
  }

  if (!(await chrome.storage.local.get("channelBaselineDone")).channelBaselineDone) {
    const latest = await callKwWithLogin(
      settings,
      "mail.message",
      "search_read",
      [[["model", "=", "discuss.channel"], ["res_id", "in", myChannelIds]], ["id"]],
      { order: "id desc", limit: 1 }
    );
    lastChannelMessageId = latest?.[0]?.id || 0;
    await chrome.storage.local.set({ lastChannelMessageId, channelBaselineDone: true });
    return;
  }

  const messages = await callKwWithLogin(
    settings,
    "mail.message",
    "search_read",
    [
      [
        ["model", "=", "discuss.channel"],
        ["res_id", "in", myChannelIds],
        ["id", ">", lastChannelMessageId],
        ["author_id", "!=", partnerId],
        ["message_type", "in", ["comment", "notification"]],
      ],
      ["id", "body", "author_id", "res_id", "date", "attachment_ids"],
    ],
    { order: "id asc", limit: 50 }
  );

  let maxId = lastChannelMessageId;
  if (!messages || messages.length === 0) {
    return;
  }

  const channelIds = [...new Set(messages.map((m) => m.res_id))];
  const channels = await callKwWithLogin(
    settings,
    "discuss.channel",
    "read",
    [channelIds, ["name", "channel_type"]]
  );
  const channelById = Object.fromEntries(channels.map((c) => [c.id, c]));

  const chatChannelIds = channels.filter((c) => c.channel_type === "chat").map((c) => c.id);
  let otherMemberByChannel = {};
  if (chatChannelIds.length) {
    const members = await callKwWithLogin(
      settings,
      "discuss.channel.member",
      "search_read",
      [
        [
          ["channel_id", "in", chatChannelIds],
          ["partner_id", "!=", partnerId],
        ],
        ["channel_id", "partner_id"],
      ]
    );
    for (const m of members) {
      otherMemberByChannel[m.channel_id[0]] = m.partner_id[1];
    }
  }

  const muted = isMuted(settings, "channels");
  for (const msg of messages) {
    maxId = Math.max(maxId, msg.id);
    if (muted) {
      continue;
    }
    const channel = channelById[msg.res_id];
    const channelTitle =
      channel?.channel_type === "chat"
        ? otherMemberByChannel[msg.res_id] || msg.author_id?.[1] || "Direct message"
        : channel?.name || "Channel";
    const author = msg.author_id ? msg.author_id[1] : "Odoo";
    const title = channel?.channel_type === "chat" ? author : `${author} — ${channelTitle}`;
    const strippedBody = stripHtml(msg.body);
    const body = strippedBody || (msg.attachment_ids?.length ? "Sent an attachment" : "New message");

    await notifyAndRemember(`odoo-chan-${msg.id}`, {
      title,
      body,
      odooUrl,
      target: { kind: "channel", channelId: msg.res_id },
    });
  }

  await chrome.storage.local.set({ lastChannelMessageId: maxId });
}

// --- Source 3: Discuss voice/video calls ---
// discuss.channel.rtc.session rows persist for the duration of an active
// call (created on join, deleted on leave/disconnect — Odoo's own GC also
// cleans up stale sessions after ~75s), so polling for them detects "a call
// is currently active" reliably across both Odoo 18 and 19. This matters
// specifically on 19: starting a call used to also post a chat message
// ("X started a live conference"), which pollChannels would already catch,
// but that system message was removed in Odoo 19 — so this is the only
// cross-version way to surface a call notification.
async function pollCalls(settings) {
  const { odooUrl, partnerId } = settings;
  if (!partnerId) {
    return;
  }

  const myMemberships = await callKwWithLogin(
    settings,
    "discuss.channel.member",
    "search_read",
    [[["partner_id", "=", partnerId]], ["channel_id"]]
  );
  const myChannelIds = [...new Set((myMemberships || []).map((m) => m.channel_id[0]))];
  if (myChannelIds.length === 0) {
    return;
  }

  const sessions = await callKwWithLogin(
    settings,
    "discuss.channel.rtc.session",
    "search_read",
    [
      [
        ["channel_id", "in", myChannelIds],
        ["partner_id", "!=", partnerId],
      ],
      ["channel_id", "partner_id"],
    ]
  );

  const activeChannelIds = [...new Set((sessions || []).map((s) => s.channel_id[0]))];
  const { activeCallChannels } = await chrome.storage.local.get("activeCallChannels");
  const previouslyActive = new Set(activeCallChannels || []);
  const newlyActive = activeChannelIds.filter((id) => !previouslyActive.has(id));

  if (newlyActive.length && !isMuted(settings, "calls")) {
    const callersByChannel = new Map();
    for (const s of sessions) {
      const cid = s.channel_id[0];
      if (!callersByChannel.has(cid)) callersByChannel.set(cid, []);
      callersByChannel.get(cid).push(s.partner_id ? s.partner_id[1] : "Someone");
    }
    const channels = await callKwWithLogin(settings, "discuss.channel", "read", [
      newlyActive,
      ["name", "channel_type"],
    ]);
    const channelById = Object.fromEntries(channels.map((c) => [c.id, c]));

    for (const cid of newlyActive) {
      const callers = callersByChannel.get(cid) || [];
      const channel = channelById[cid];
      const isDirect = channel?.channel_type === "chat";
      const title = isDirect ? `${callers[0] || "Someone"} is calling` : `Call started — ${channel?.name || "Channel"}`;
      const body = isDirect ? "Incoming call" : `${callers.join(", ")} started a call`;

      await notifyAndRemember(`odoo-call-${cid}-${Date.now()}`, {
        title,
        body,
        odooUrl,
        target: { kind: "channel", channelId: cid },
      });
    }
  }

  await chrome.storage.local.set({ activeCallChannels: activeChannelIds });
}

async function getEmployeeId(settings) {
  if (settings.employeeId) {
    return settings.employeeId;
  }
  const stored = await chrome.storage.local.get("employeeId");
  if (stored.employeeId) {
    settings.employeeId = stored.employeeId;
    return stored.employeeId;
  }
  const [userRow] = await callKwWithLogin(settings, "res.users", "read", [[settings.uid], ["employee_id"]]);
  const employeeId = userRow?.employee_id?.[0] || null;
  await chrome.storage.local.set({ employeeId });
  settings.employeeId = employeeId;
  return employeeId;
}

// Local YYYY-MM-DD, without the UTC-shift that Date#toISOString() introduces
// for timezones ahead of UTC (it would silently roll "today" back a day).
function localDateStr(date = new Date()) {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, "0");
  const d = String(date.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

// --- On-demand dashboard stats for the popup ---
async function fetchDashboard(settings) {
  settings = await ensureLoggedIn(settings);
  const { odooUrl, uid } = settings;
  const today = localDateStr();

  const employeeId = await getEmployeeId(settings);

  const result = {
    checkIn: null,
    checkOut: null,
    isCheckedIn: false,
    currentSessionStart: null,
    hoursWorkedTodaySeconds: null,
    isLateToday: null,
    lateMinutesToday: null,
    tasksOpen: null,
    projectsCount: null,
    leavePending: null,
    leaveApproved: null,
    nextHoliday: null,
    nextMandatoryDay: null,
    lastTimeOff: null,
    timeOffDaysThisMonth: null,
    timeOffDaysThisYear: null,
    crmLeadsAssigned: null,
    quotationsSent: null,
    salesThisMonth: null,
    ticketsAssigned: null,
    todaysMeetings: null,
    transfersWaitingValidation: null,
    overdueInvoicesCount: null,
    overdueInvoicesAmount: null,
    timesheetHoursToday: null,
    pendingApprovals: null,
    pendingApprovalsList: null,
    posOpenSession: null,
    posOpenSessionsAll: null,
    posOrdersToday: null,
    posSalesToday: null,
    expensesPendingApproval: null,
    myExpensesPending: null,
    myExpensesTotal: null,
    purchaseDraft: null,
    purchaseToApprove: null,
    purchaseTotal: null,
    applicantsNew: null,
    applicantsInProgress: null,
    applicantsHired: null,
  };

  // Wrapped like every optional section below — a transient RPC failure
  // (e.g. the server briefly unreachable) must blank just this stat, not
  // throw and leave the whole dashboard/popup stuck on "Loading…".
  try {
  if (employeeId) {
    // An employee can clock in/out multiple times in one day (e.g. a lunch
    // break) — fetching only the single latest record silently dropped
    // earlier sessions from the day's total. Fetch every session that
    // started today instead, and sum them.
    const { start: dayStart, end: dayEnd } = localDayBoundsForOdoo();
    const todaySessions = await callKwWithLogin(
      settings,
      "hr.attendance",
      "search_read",
      [
        [
          ["employee_id", "=", employeeId],
          ["check_in", ">=", dayStart],
          ["check_in", "<=", dayEnd],
        ],
        ["check_in", "check_out", "tolerance_late_time", "is_within_tolerance"],
      ],
      { order: "check_in asc", limit: 50 }
    );
    if (todaySessions?.length) {
      const first = todaySessions[0];
      const last = todaySessions[todaySessions.length - 1];
      result.checkIn = first.check_in; // first clock-in of the day
      result.checkOut = last.check_out; // null while still clocked in
      result.isCheckedIn = !last.check_out;
      result.currentSessionStart = result.isCheckedIn ? last.check_in : null;
      result.hoursWorkedTodaySeconds = todaySessions.reduce((sum, s) => {
        if (!s.check_out) return sum; // the open session is added live client-side
        const ms = new Date(s.check_out.replace(" ", "T") + "Z") - new Date(s.check_in.replace(" ", "T") + "Z");
        return sum + ms / 1000;
      }, 0);
      // Only present when dotbd_hr_zk_attendance_suite is installed — the
      // late status is computed server-side from the FIRST check-in only.
      if (first.is_within_tolerance !== undefined) {
        result.isLateToday = !first.is_within_tolerance;
        result.lateMinutesToday = first.tolerance_late_time;
      }
    }

    result.leavePending = await callKwWithLogin(settings, "hr.leave", "search_count", [
      [
        ["employee_id", "=", employeeId],
        ["state", "in", ["confirm", "validate1"]],
      ],
    ]);
    result.leaveApproved = await callKwWithLogin(settings, "hr.leave", "search_count", [
      [
        ["employee_id", "=", employeeId],
        ["state", "=", "validate"],
      ],
    ]);

    // request_date_from/to are plain Date fields in the employee's own
    // calendar (unlike date_from/date_to, which are UTC Datetimes derived
    // from them) — comparing those avoids timezone-shift mistakes.
    const [lastLeave] = await callKwWithLogin(
      settings,
      "hr.leave",
      "search_read",
      [
        [
          ["employee_id", "=", employeeId],
          ["state", "=", "validate"],
          ["request_date_from", "<=", today],
        ],
        ["request_date_from", "number_of_days", "holiday_status_id"],
      ],
      { order: "request_date_from desc", limit: 1 }
    );
    result.lastTimeOff = lastLeave
      ? {
          date: lastLeave.request_date_from,
          days: lastLeave.number_of_days,
          type: lastLeave.holiday_status_id ? lastLeave.holiday_status_id[1] : "Time off",
        }
      : null;

    const now = new Date();
    const monthStart = localDateStr(new Date(now.getFullYear(), now.getMonth(), 1));
    const yearStart = localDateStr(new Date(now.getFullYear(), 0, 1));

    const leavesThisYear = await callKwWithLogin(
      settings,
      "hr.leave",
      "search_read",
      [
        [
          ["employee_id", "=", employeeId],
          ["state", "=", "validate"],
          ["request_date_from", ">=", yearStart],
        ],
        ["request_date_from", "number_of_days"],
      ],
      { limit: 200 }
    );
    result.timeOffDaysThisYear = (leavesThisYear || []).reduce((sum, l) => sum + (l.number_of_days || 0), 0);
    result.timeOffDaysThisMonth = (leavesThisYear || [])
      .filter((l) => l.request_date_from >= monthStart)
      .reduce((sum, l) => sum + (l.number_of_days || 0), 0);
  }
  } catch (err) {
    console.warn("fetchDashboard: attendance/time-off section failed:", err.message);
  }

  const openTaskDomain = [
    ["user_ids", "in", [uid]],
    ["state", "not in", ["1_done", "1_canceled"]],
  ];
  result.tasksOpen = await callKwWithLogin(settings, "project.task", "search_count", [openTaskDomain]);
  const tasks = await callKwWithLogin(settings, "project.task", "search_read", [openTaskDomain, ["project_id"]], {
    limit: 200,
  });
  result.projectsCount = new Set((tasks || []).filter((t) => t.project_id).map((t) => t.project_id[0])).size;

  const [holiday] = await callKwWithLogin(
    settings,
    "resource.calendar.leaves",
    "search_read",
    [[["resource_id", "=", false], ["date_to", ">=", today]], ["name", "date_from"]],
    { order: "date_from asc", limit: 1 }
  );
  result.nextHoliday = holiday ? { name: holiday.name, date: holiday.date_from } : null;

  const [mandatoryDay] = await callKwWithLogin(
    settings,
    "hr.leave.mandatory.day",
    "search_read",
    [[["end_date", ">=", today]], ["name", "start_date"]],
    { order: "start_date asc", limit: 1 }
  );
  result.nextMandatoryDay = mandatoryDay ? { name: mandatoryDay.name, date: mandatoryDay.start_date } : null;

  // Each of these touches a different optional Odoo app. Wrapped
  // individually so a module that isn't installed only blanks its own
  // stat instead of breaking the whole dashboard.
  try {
    result.crmLeadsAssigned = await callKwWithLogin(settings, "crm.lead", "search_count", [
      [
        ["user_id", "=", uid],
        ["active", "=", true],
      ],
    ]);
  } catch (err) {
    /* CRM not installed */
  }

  try {
    result.quotationsSent = await callKwWithLogin(settings, "sale.order", "search_count", [
      [
        ["user_id", "=", uid],
        ["state", "=", "sent"],
      ],
    ]);
    const monthStartSales = localDateStr(new Date(new Date().getFullYear(), new Date().getMonth(), 1));
    const ordersThisMonth = await callKwWithLogin(
      settings,
      "sale.order",
      "search_read",
      [
        [
          ["user_id", "=", uid],
          ["state", "=", "sale"],
          ["date_order", ">=", monthStartSales],
        ],
        ["amount_total"],
      ],
      { limit: 200 }
    );
    result.salesThisMonth = (ordersThisMonth || []).reduce((sum, o) => sum + (o.amount_total || 0), 0);
  } catch (err) {
    /* Sales not installed */
  }

  try {
    result.ticketsAssigned = await callKwWithLogin(settings, "helpdesk.ticket", "search_count", [
      [["user_id", "=", uid]],
    ]);
  } catch (err) {
    /* Helpdesk not installed (Enterprise-only) */
  }

  try {
    if (settings.partnerId) {
      const { start: dayStart, end: dayEnd } = localDayBoundsForOdoo();
      result.todaysMeetings = await callKwWithLogin(settings, "calendar.event", "search_count", [
        [
          ["partner_ids", "in", [settings.partnerId]],
          ["start", ">=", dayStart],
          ["start", "<=", dayEnd],
        ],
      ]);
    }
  } catch (err) {
    /* Calendar not installed */
  }

  try {
    result.transfersWaitingValidation = await callKwWithLogin(settings, "stock.picking", "search_count", [
      [
        ["user_id", "=", uid],
        ["state", "=", "assigned"],
      ],
    ]);
  } catch (err) {
    /* Inventory not installed */
  }

  try {
    const overdueInvoices = await callKwWithLogin(
      settings,
      "account.move",
      "search_read",
      [
        [
          ["invoice_user_id", "=", uid],
          ["move_type", "=", "out_invoice"],
          ["state", "=", "posted"],
          ["payment_state", "in", ["not_paid", "partial"]],
          ["invoice_date_due", "<", today],
        ],
        ["amount_residual"],
      ],
      { limit: 200 }
    );
    result.overdueInvoicesCount = (overdueInvoices || []).length;
    result.overdueInvoicesAmount = (overdueInvoices || []).reduce((sum, m) => sum + (m.amount_residual || 0), 0);
  } catch (err) {
    /* Accounting not installed */
  }

  try {
    const timesheetLines = await callKwWithLogin(
      settings,
      "account.analytic.line",
      "search_read",
      [
        [
          ["user_id", "=", uid],
          ["project_id", "!=", false],
          ["date", "=", today],
        ],
        ["unit_amount"],
      ],
      { limit: 200 }
    );
    result.timesheetHoursToday = (timesheetLines || []).reduce((sum, l) => sum + (l.unit_amount || 0), 0);
  } catch (err) {
    /* Timesheets not installed */
  }

  try {
    const approvers = await callKwWithLogin(
      settings,
      "approval.approver",
      "search_read",
      [
        [
          ["user_id", "=", uid],
          ["status", "=", "pending"],
        ],
        ["request_id"],
      ],
      { limit: 20 }
    );
    result.pendingApprovals = (approvers || []).length;
    result.pendingApprovalsList = (approvers || [])
      .filter((a) => a.request_id)
      .map((a) => ({ requestId: a.request_id[0], name: a.request_id[1] }));
  } catch (err) {
    /* Approvals not installed (Enterprise-only) */
  }

  try {
    result.posOpenSession = await callKwWithLogin(settings, "pos.session", "search_count", [
      [
        ["user_id", "=", uid],
        ["state", "=", "opened"],
      ],
    ]);
    result.posOpenSessionsAll = await callKwWithLogin(settings, "pos.session", "search_count", [
      [["state", "=", "opened"]],
    ]);
    const { start: posDayStart, end: posDayEnd } = localDayBoundsForOdoo();
    const posOrdersToday = await callKwWithLogin(
      settings,
      "pos.order",
      "search_read",
      [
        [
          ["date_order", ">=", posDayStart],
          ["date_order", "<=", posDayEnd],
          ["state", "in", ["paid", "done", "invoiced"]],
        ],
        ["amount_total"],
      ],
      { limit: 500 }
    );
    result.posOrdersToday = (posOrdersToday || []).length;
    result.posSalesToday = (posOrdersToday || []).reduce((sum, o) => sum + (o.amount_total || 0), 0);
  } catch (err) {
    /* Point of Sale not installed */
  }

  try {
    const myExpenses = await callKwWithLogin(
      settings,
      "hr.expense",
      "search_read",
      [
        [
          ["employee_id.user_id", "=", uid],
          ["state", "in", ["draft", "reported"]],
        ],
        ["total_amount_currency"],
      ],
      { limit: 200 }
    );
    result.myExpensesPending = (myExpenses || []).length;
    result.myExpensesTotal = (myExpenses || []).reduce((sum, e) => sum + (e.total_amount_currency || 0), 0);

    const employeeId = await getEmployeeId(settings);
    if (employeeId) {
      // can_approve is hr.expense.sheet's own computed field — it already
      // encodes the real approver logic (team-approver group, the
      // employee's manager/department manager, or HR admin). Filtering on
      // state alone counted every submitted sheet company-wide, regardless
      // of whether the current user could actually approve it.
      result.expensesPendingApproval = await callKwWithLogin(
        settings,
        "hr.expense.sheet",
        "search_count",
        [[["state", "=", "submit"], ["can_approve", "=", true]]]
      );
    }
  } catch (err) {
    /* hr_expense not installed */
  }

  try {
    // purchase.order has no per-buyer record rule in stock Odoo (unlike
    // sale.order's "Own Documents Only") — any purchase user can read every
    // RFQ company-wide. This popup tile sits alongside personal stats
    // ("My pending expenses", etc.), so it's scoped to user_id (Buyer) here
    // to match that "things I need to act on" framing, not Odoo's broader
    // read access.
    result.purchaseDraft = await callKwWithLogin(
      settings, "purchase.order", "search_count",
      [[["state", "=", "draft"], ["user_id", "=", uid]]]
    );
    result.purchaseToApprove = await callKwWithLogin(
      settings, "purchase.order", "search_count",
      [[["state", "=", "to approve"], ["user_id", "=", uid]]]
    );
    const purchaseMonthOrders = await callKwWithLogin(
      settings, "purchase.order", "read_group",
      [[["state", "=", "purchase"], ["user_id", "=", uid], ["date_approve", ">=", `${today.slice(0, 7)}-01`]], ["amount_total"], []],
      {}
    );
    result.purchaseTotal = purchaseMonthOrders?.[0]?.amount_total || 0;
  } catch (err) {
    /* purchase not installed */
  }

  try {
    result.applicantsNew = await callKwWithLogin(
      settings, "hr.applicant", "search_count",
      [[["active", "=", true], ["stage_id.sequence", "<=", 1]]]
    );
    result.applicantsInProgress = await callKwWithLogin(
      settings, "hr.applicant", "search_count",
      [[["active", "=", true]]]
    );
  } catch (err) {
    /* hr_recruitment not installed */
  }

  return result;
}

// --- No-check-in-yet reminder: fires immediately on first detection, then
// at most once per hour until a check-in is recorded for the day. ---
const ATTENDANCE_REMINDER_INTERVAL_MS = 60 * 60 * 1000;

function localDayBoundsForOdoo(date = new Date()) {
  const start = new Date(date.getFullYear(), date.getMonth(), date.getDate(), 0, 0, 0);
  const end = new Date(date.getFullYear(), date.getMonth(), date.getDate(), 23, 59, 59);
  const toOdoo = (d) => d.toISOString().slice(0, 19).replace("T", " ");
  return { start: toOdoo(start), end: toOdoo(end) };
}

async function pollAttendanceReminder(settings) {
  if (isMuted(settings, "attendance")) {
    return;
  }
  settings = await ensureLoggedIn(settings);
  const employeeId = await getEmployeeId(settings);
  if (!employeeId) {
    return;
  }

  const todayKey = new Date().toDateString();
  const stored = await chrome.storage.local.get(["attendanceReminderDate", "attendanceReminderAt"]);
  let lastReminderAt = stored.attendanceReminderAt;
  if (stored.attendanceReminderDate !== todayKey) {
    lastReminderAt = null;
    await chrome.storage.local.set({ attendanceReminderDate: todayKey, attendanceReminderAt: null });
  }

  const { start, end } = localDayBoundsForOdoo();
  const checkedIn = await callKwWithLogin(settings, "hr.attendance", "search_count", [
    [
      ["employee_id", "=", employeeId],
      ["check_in", ">=", start],
      ["check_in", "<=", end],
    ],
  ]);
  if (checkedIn > 0) {
    return;
  }

  if (lastReminderAt && Date.now() - lastReminderAt < ATTENDANCE_REMINDER_INTERVAL_MS) {
    return;
  }

  await chrome.storage.local.set({ attendanceReminderAt: Date.now() });
  await notifyAndRemember(`odoo-attendance-${todayKey.replace(/\s+/g, "-")}-${Date.now()}`, {
    title: "No check-in detected today",
    body: "Odoo hasn't recorded your attendance check-in yet today.",
    odooUrl: settings.odooUrl,
    target: {
      kind: "reminder",
      url: `${settings.odooUrl}/odoo/attendances`,
      snoozeKey: "attendanceReminderAt",
    },
  });
}

// --- Stale CRM lead reminder: a lead assigned to you with no stage update
// in 7+ days. Re-fires per lead at most once every 24h. ---
const STALE_LEAD_DAYS = 7;
const STALE_LEAD_REMINDER_INTERVAL_MS = 24 * 60 * 60 * 1000;

async function pollStaleLeads(settings) {
  if (isMuted(settings, "crm")) {
    return;
  }
  settings = await ensureLoggedIn(settings);
  const cutoff = new Date(Date.now() - STALE_LEAD_DAYS * 24 * 60 * 60 * 1000);
  const cutoffStr = cutoff.toISOString().slice(0, 19).replace("T", " ");

  let leads;
  try {
    leads = await callKwWithLogin(
      settings,
      "crm.lead",
      "search_read",
      [
        [
          ["user_id", "=", settings.uid],
          ["active", "=", true],
          ["date_last_stage_update", "<=", cutoffStr],
        ],
        ["name", "date_last_stage_update"],
      ],
      { limit: 20 }
    );
  } catch (err) {
    return; // crm module not installed, or no access — nothing to do
  }
  if (!leads || leads.length === 0) {
    return;
  }

  const { staleLeadReminders } = await chrome.storage.local.get("staleLeadReminders");
  const reminders = staleLeadReminders || {};
  let changed = false;
  for (const lead of leads) {
    const lastSent = reminders[lead.id];
    if (lastSent && Date.now() - lastSent < STALE_LEAD_REMINDER_INTERVAL_MS) {
      continue;
    }
    await notifyAndRemember(`odoo-lead-${lead.id}-${Date.now()}`, {
      title: "Stale lead needs attention",
      body: `"${lead.name}" hasn't moved stage in ${STALE_LEAD_DAYS}+ days.`,
      odooUrl: settings.odooUrl,
      target: { kind: "record", model: "crm.lead", resId: lead.id },
    });
    reminders[lead.id] = Date.now();
    changed = true;
  }
  if (changed) {
    await chrome.storage.local.set({ staleLeadReminders: reminders });
  }
}

// --- Meeting-starting-soon reminder: notifies once per event, ~10 minutes
// before it starts. ---
const MEETING_LOOKAHEAD_MINUTES = 10;

async function pollMeetingsStartingSoon(settings) {
  if (isMuted(settings, "calendar")) {
    return;
  }
  settings = await ensureLoggedIn(settings);
  if (!settings.partnerId) {
    return;
  }
  const now = new Date();
  const windowEnd = new Date(now.getTime() + MEETING_LOOKAHEAD_MINUTES * 60 * 1000);
  const toOdoo = (d) => d.toISOString().slice(0, 19).replace("T", " ");

  let events;
  try {
    events = await callKwWithLogin(
      settings,
      "calendar.event",
      "search_read",
      [
        [
          ["partner_ids", "in", [settings.partnerId]],
          ["start", ">=", toOdoo(now)],
          ["start", "<=", toOdoo(windowEnd)],
        ],
        ["name", "start"],
      ],
      { limit: 20 }
    );
  } catch (err) {
    return; // calendar module not installed, or no access
  }
  if (!events || events.length === 0) {
    return;
  }

  const { remindedMeetingIds } = await chrome.storage.local.get("remindedMeetingIds");
  const reminded = new Set(remindedMeetingIds || []);
  let changed = false;
  for (const ev of events) {
    if (reminded.has(ev.id)) {
      continue;
    }
    await notifyAndRemember(`odoo-meeting-${ev.id}`, {
      title: "Meeting starting soon",
      body: `"${ev.name}" starts at ${ev.start}.`,
      odooUrl: settings.odooUrl,
      target: { kind: "record", model: "calendar.event", resId: ev.id },
    });
    reminded.add(ev.id);
    changed = true;
  }
  if (changed) {
    await chrome.storage.local.set({ remindedMeetingIds: [...reminded].slice(-200) });
  }
}

// --- Helpdesk SLA reminder (Enterprise only — silently no-ops if the
// helpdesk module isn't installed). Re-fires per ticket at most hourly. ---
async function pollHelpdeskSla(settings) {
  if (isMuted(settings, "helpdesk")) {
    return;
  }
  settings = await ensureLoggedIn(settings);
  const nowOdoo = new Date().toISOString().slice(0, 19).replace("T", " ");

  let tickets;
  try {
    tickets = await callKwWithLogin(
      settings,
      "helpdesk.ticket",
      "search_read",
      [
        [
          ["user_id", "=", settings.uid],
          ["sla_deadline", "!=", false],
          ["sla_deadline", "<=", nowOdoo],
        ],
        ["name", "sla_deadline"],
      ],
      { limit: 20 }
    );
  } catch (err) {
    return; // helpdesk module not installed (Community), or no access
  }
  if (!tickets || tickets.length === 0) {
    return;
  }

  const { helpdeskSlaReminders } = await chrome.storage.local.get("helpdeskSlaReminders");
  const reminders = helpdeskSlaReminders || {};
  let changed = false;
  for (const ticket of tickets) {
    const lastSent = reminders[ticket.id];
    if (lastSent && Date.now() - lastSent < ATTENDANCE_REMINDER_INTERVAL_MS) {
      continue;
    }
    await notifyAndRemember(`odoo-ticket-${ticket.id}-${Date.now()}`, {
      title: "Helpdesk ticket SLA breached",
      body: `"${ticket.name}" has passed its SLA deadline.`,
      odooUrl: settings.odooUrl,
      target: { kind: "record", model: "helpdesk.ticket", resId: ticket.id },
    });
    reminders[ticket.id] = Date.now();
    changed = true;
  }
  if (changed) {
    await chrome.storage.local.set({ helpdeskSlaReminders: reminders });
  }
}

async function postReply(settings, channelId, body) {
  // Posted via execute_kw (discuss.channel.message_post) rather than the
  // /mail/message/post controller, since that controller identifies the
  // user via the session cookie — which we no longer send.
  return callKwWithLogin(settings, "discuss.channel", "message_post", [[channelId]], {
    body,
    message_type: "comment",
  });
}

// --- Employee check-in / check-out notifications (admin-facing) ---
async function pollAttendanceEvents(settings) {
  if (isMuted(settings, "attendanceEvents")) return;

  // Get last poll timestamp (or default to 2 minutes ago)
  const { lastAttendancePollAt } = await chrome.storage.local.get("lastAttendancePollAt");
  const since = lastAttendancePollAt || toOdooDatetime(new Date(Date.now() - 2 * 60 * 1000));
  const now = toOdooDatetime(new Date());

  // Find new check-ins since last poll
  try {
    const newCheckIns = await callKwWithLogin(
      settings,
      "hr.attendance",
      "search_read",
      [
        [["check_in", ">=", since], ["check_in", "<=", now]],
        ["employee_id", "check_in"],
      ],
      { order: "check_in desc", limit: 20 }
    );
    const { notifiedAttendanceIds } = await chrome.storage.local.get("notifiedAttendanceIds");
    const notified = new Set(notifiedAttendanceIds || []);

    for (const rec of (newCheckIns || [])) {
      const checkInKey = `att_in_${rec.id}`;
      if (notified.has(checkInKey)) continue;
      notified.add(checkInKey);
      const empName = rec.employee_id?.[1] || "Employee";
      const time = new Date(rec.check_in + "Z").toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
      await notifyAndRemember(`att-checkin-${rec.id}`, {
        title: `${empName} checked in`,
        body: `Checked in at ${time}`,
        odooUrl: settings.odooUrl,
        target: { model: "hr.attendance", id: rec.id },
      });
    }

    // Find new check-outs since last poll
    const newCheckOuts = await callKwWithLogin(
      settings,
      "hr.attendance",
      "search_read",
      [
        [["check_out", ">=", since], ["check_out", "<=", now], ["check_out", "!=", false]],
        ["employee_id", "check_out"],
      ],
      { order: "check_out desc", limit: 20 }
    );

    for (const rec of (newCheckOuts || [])) {
      const checkOutKey = `att_out_${rec.id}`;
      if (notified.has(checkOutKey)) continue;
      notified.add(checkOutKey);
      const empName = rec.employee_id?.[1] || "Employee";
      const time = new Date(rec.check_out + "Z").toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
      await notifyAndRemember(`att-checkout-${rec.id}`, {
        title: `${empName} checked out`,
        body: `Checked out at ${time}`,
        odooUrl: settings.odooUrl,
        target: { model: "hr.attendance", id: rec.id },
      });
    }

    // Keep only the last 500 IDs to prevent unbounded growth
    const trimmed = [...notified].slice(-500);
    await chrome.storage.local.set({
      notifiedAttendanceIds: trimmed,
      lastAttendancePollAt: now,
    });
  } catch (err) {
    /* hr.attendance not available */
  }
}

// Odoo datetime helper used for attendance polling
function toOdooDatetime(d) {
  return d.toISOString().slice(0, 19).replace("T", " ");
}

// --- Task timer ---
// Built entirely client-side (start timestamp in storage + a plain
// account.analytic.line record) rather than using Odoo's timer.timer model,
// because that model only exists in Enterprise's timesheet_grid addon — this
// way the feature works identically on Community and Enterprise.
//
// The browser can't run anything once it's fully quit (no extension API for
// that, on any browser), so instead of trying to prevent closing, the
// elapsed time is checkpointed to Odoo every poll cycle (~1 min by default).
// Worst case on an abrupt close: you lose at most one checkpoint interval of
// unsaved time, never the whole session.
function elapsedHours(startedAt) {
  return (Date.now() - startedAt) / 1000 / 60 / 60;
}

async function startTaskTimer(settings, { taskId, taskName, projectId }) {
  settings = await ensureLoggedIn(settings);
  const lineId = await callKwWithLogin(settings, "account.analytic.line", "create", [
    {
      project_id: projectId,
      task_id: taskId,
      user_id: settings.uid,
      unit_amount: 0,
      name: `Timer — ${taskName}`,
      date: localDateStr(),
    },
  ]);
  const activeTimer = { taskId, taskName, projectId, lineId, startedAt: Date.now() };
  await chrome.storage.local.set({ activeTimer });
  return activeTimer;
}

const TIMER_REMINDER_INTERVAL_MS = 15 * 60 * 1000;

async function checkpointTaskTimer(settings) {
  const { activeTimer } = await chrome.storage.local.get("activeTimer");
  if (!activeTimer) {
    return;
  }
  const hours = elapsedHours(activeTimer.startedAt);
  await callKwWithLogin(settings, "account.analytic.line", "write", [[activeTimer.lineId], { unit_amount: hours }]);

  // Every 15 minutes, remind the user the timer is still running — easy to
  // forget about and leave running while idle or switched to another task.
  const lastReminderAt = activeTimer.lastReminderAt || activeTimer.startedAt;
  if (Date.now() - lastReminderAt >= TIMER_REMINDER_INTERVAL_MS) {
    if (!isMuted(settings, "timesheetReminder")) {
      const h = Math.floor(hours);
      const m = Math.round((hours - h) * 60);
      await notifyAndRemember(`timer-reminder-${activeTimer.lineId}-${Date.now()}`, {
        title: "Timer still running",
        body: `${activeTimer.taskName} — ${h}h ${m}m so far. Still working on this, or time to stop the timer?`,
        odooUrl: settings.odooUrl,
        target: { kind: "record", model: "account.analytic.line", resId: activeTimer.lineId },
      });
    }
    await chrome.storage.local.set({ activeTimer: { ...activeTimer, lastReminderAt: Date.now() } });
  }
}

async function stopTaskTimer(settings, description) {
  const { activeTimer } = await chrome.storage.local.get("activeTimer");
  if (!activeTimer) {
    return null;
  }
  const finalHours = elapsedHours(activeTimer.startedAt);
  const values = { unit_amount: finalHours };
  if (description) {
    values.name = description; // overwrite the "Timer — <task>" placeholder with what was actually worked on
  }
  await callKwWithLogin(settings, "account.analytic.line", "write", [[activeTimer.lineId], values]);
  await chrome.storage.local.remove("activeTimer");
  return { ...activeTimer, finalHours };
}

// --- Lunch vote (dbsl_info_board, Odoo 18). Read-only integration via the
// external API; no module change. Two reminders: before the window closes and
// when the employee's work hours end / they check out (only if not yet voted
// and they ARE checked in - you can't vote without checking in). ---
const LUNCH_OFF_WEEKDAY = 4; // Friday
const DEFAULT_LUNCH_REMINDER_MINUTES = 15;

function lunchTodayStr(d = new Date()) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function hourToHm(value) {
  value = Number(value) || 0;
  return `${String(Math.floor(value)).padStart(2, "0")}:${String(Math.round((value - Math.floor(value)) * 60)).padStart(2, "0")}`;
}

async function getUserCompanyId(settings) {
  const uid = settings.uid || (await chrome.storage.local.get("uid")).uid;
  if (!uid) return null;
  const rows = await callKwWithLogin(settings, "res.users", "read", [[uid], ["company_id"]]);
  return rows?.[0]?.company_id?.[0] || null;
}

async function isCheckedInToday(settings, employeeId) {
  const { start, end } = localDayBoundsForOdoo();
  const count = await callKwWithLogin(settings, "hr.attendance", "search_count", [
    [["employee_id", "=", employeeId], ["check_in", ">=", start], ["check_in", "<=", end]],
  ]);
  return count > 0;
}

async function getTodayWorkEndHour(settings, employeeId) {
  const emp = await callKwWithLogin(settings, "hr.employee", "read", [[employeeId], ["resource_calendar_id"]]);
  const calId = emp?.[0]?.resource_calendar_id?.[0];
  if (!calId) return null;
  const weekday = (new Date().getDay() + 6) % 7; // JS Sun=0 -> Mon=0 (Odoo)
  const slots = await callKwWithLogin(settings, "resource.calendar.attendance", "search_read", [
    [["calendar_id", "=", calId], ["dayofweek", "=", String(weekday)]], ["hour_to"],
  ], { limit: 20 });
  if (!slots?.length) return null;
  return Math.max(...slots.map((s) => s.hour_to || 0));
}

async function fetchLunchState(settings) {
  settings = await ensureLoggedIn(settings);
  const uid = settings.uid || (await chrome.storage.local.get("uid")).uid;
  let company;
  try {
    const companyId = await getUserCompanyId(settings);
    if (!companyId) return null;
    company = (await callKwWithLogin(settings, "res.company", "read", [[companyId], [
      "name", "lunch_voting_enabled", "lunch_vote_open_time", "lunch_vote_close_time",
      "lunch_voting_user_ids", "lunch_subsidy_user_ids", "lunch_full_amount",
    ]]))?.[0];
    if (!company) return null;
    company.id = companyId;
  } catch (err) {
    return null; // module not installed (model/fields absent)
  }
  if (!company.lunch_voting_enabled) return null;
  if (!(company.lunch_voting_user_ids || []).includes(uid)) return null;

  const now = new Date();
  if (((now.getDay() + 6) % 7) === LUNCH_OFF_WEEKDAY) {
    return { eligible: true, offDay: true, companyName: company.name, companyId: company.id };
  }
  const openTime = company.lunch_vote_open_time || 0;
  const closeTime = company.lunch_vote_close_time || 0;
  const nowF = now.getHours() + now.getMinutes() / 60 + now.getSeconds() / 3600;
  const isOpen = closeTime > openTime ? openTime <= nowF && nowF < closeTime : false;
  const notYet = nowF < openTime;
  const today = lunchTodayStr();
  const mine = await callKwWithLogin(settings, "dbsl.lunch.vote", "search_read", [
    [["user_id", "=", uid], ["date", "=", today], ["company_id", "=", company.id]], ["choice"],
  ], { limit: 1});
  const yes = await callKwWithLogin(settings, "dbsl.lunch.vote", "search_count", [
    [["company_id", "=", company.id], ["date", "=", today], ["choice", "=", "yes"]]]);
  const no = await callKwWithLogin(settings, "dbsl.lunch.vote", "search_count", [
    [["company_id", "=", company.id], ["date", "=", today], ["choice", "=", "no"]]]);
  const employeeId = await getEmployeeId(settings);
  const checkedIn = employeeId ? await isCheckedInToday(settings, employeeId) : false;
  const isSubsidized = (company.lunch_subsidy_user_ids || []).includes(uid);
  const fullAmount = company.lunch_full_amount || 0;
  let payNote = null;
  if (!isSubsidized && fullAmount) {
    const amt = Number.isInteger(fullAmount) ? fullAmount : fullAmount;
    payNote = `You have to pay ${amt} Taka for lunch.`;
  }
  return {
    eligible: true, offDay: false, companyId: company.id, companyName: company.name,
    openTime, closeTime, openHm: hourToHm(openTime), closeHm: hourToHm(closeTime),
    isOpen, notYet, closed: !isOpen && !notYet, checkedIn,
    myChoice: mine?.[0]?.choice || null, yesCount: yes, noCount: no, totalCount: yes + no, payNote,
  };
}

async function fetchLunchOverview(settings) {
  settings = await ensureLoggedIn(settings);
  const companyId = await getUserCompanyId(settings);
  if (!companyId) return null;
  let eligibleIds = [];
  try {
    const company = (await callKwWithLogin(settings, "res.company", "read", [[companyId], ["lunch_voting_user_ids"]]))?.[0];
    eligibleIds = company?.lunch_voting_user_ids || [];
  } catch (err) {
    return null;
  }
  if (!eligibleIds.length) return { yes: [], no: [], notVoted: [] };
  const users = await callKwWithLogin(settings, "res.users", "read", [eligibleIds, ["name"]]);
  const nameById = {};
  (users || []).forEach((u) => { nameById[u.id] = u.name; });
  const today = lunchTodayStr();
  const votes = await callKwWithLogin(settings, "dbsl.lunch.vote", "search_read", [
    [["date", "=", today], ["company_id", "=", companyId], ["user_id", "in", eligibleIds]], ["user_id", "choice"],
  ], { limit: 500 });
  const choiceByUid = {};
  (votes || []).forEach((v) => { if (v.user_id) choiceByUid[v.user_id[0]] = v.choice; });
  const yes = [], no = [], notVoted = [];
  eligibleIds.forEach((eid) => {
    const name = nameById[eid] || "User";
    const c = choiceByUid[eid];
    (c === "yes" ? yes : c === "no" ? no : notVoted).push(name);
  });
  return { yes: yes.sort(), no: no.sort(), notVoted: notVoted.sort() };
}

async function castLunchVote(settings, choice) {
  if (choice !== "yes" && choice !== "no") throw new Error("Invalid lunch choice");
  settings = await ensureLoggedIn(settings);
  const uid = settings.uid || (await chrome.storage.local.get("uid")).uid;
  const employeeId = await getEmployeeId(settings);
  if (!employeeId || !(await isCheckedInToday(settings, employeeId))) {
    throw new Error("You must check in today before voting for lunch.");
  }
  const companyId = await getUserCompanyId(settings);
  const today = lunchTodayStr();
  const existing = await callKwWithLogin(settings, "dbsl.lunch.vote", "search", [
    [["user_id", "=", uid], ["date", "=", today], ["company_id", "=", companyId]]], { limit: 1 });
  if (existing?.length) {
    await callKwWithLogin(settings, "dbsl.lunch.vote", "write", [[existing[0]], { choice }]);
  } else {
    await callKwWithLogin(settings, "dbsl.lunch.vote", "create", [
      { user_id: uid, date: today, choice, company_id: companyId }]);
  }
  return true;
}

async function pollLunchVote(settings) {
  if (isMuted(settings, "lunch")) return;
  let state;
  try {
    state = await fetchLunchState(settings);
  } catch (err) {
    return;
  }
  if (!state || !state.eligible || state.offDay) return;
  if (state.myChoice) return;          // already voted
  if (!state.isOpen) return;           // can only usefully remind while open
  if (!state.checkedIn) return;        // can't vote without checking in

  const now = new Date();
  const nowF = now.getHours() + now.getMinutes() / 60 + now.getSeconds() / 3600;
  const todayKey = now.toDateString();
  const stored = await chrome.storage.local.get(["lunchCloseRemindedDate", "lunchWorkendRemindedDate"]);
  const target = { kind: "url", url: `${settings.odooUrl}/odoo` };

  // Reminder #1 - a lead time before the window closes.
  const lead = Number(settings.lunchVoteReminderMinutes) || DEFAULT_LUNCH_REMINDER_MINUTES;
  const minutesToClose = (state.closeTime - nowF) * 60;
  if (minutesToClose > 0 && minutesToClose <= lead && stored.lunchCloseRemindedDate !== todayKey) {
    await chrome.storage.local.set({ lunchCloseRemindedDate: todayKey });
    await notifyAndRemember(`lunch-close-${todayKey.replace(/\s+/g, "-")}`, {
      title: "Vote for lunch",
      body: `Lunch voting closes at ${state.closeHm} - you haven't voted yet.`,
      odooUrl: settings.odooUrl, target,
    });
  }

  // Reminder #2 - when the employee's work hours end / they've checked out.
  if (stored.lunchWorkendRemindedDate !== todayKey) {
    let ended = false;
    const employeeId = await getEmployeeId(settings);
    if (employeeId) {
      try {
        const endHour = await getTodayWorkEndHour(settings, employeeId);
        if (endHour && nowF >= endHour) ended = true;
      } catch (err) { /* ignore */ }
    }
    if (ended) {
      await chrome.storage.local.set({ lunchWorkendRemindedDate: todayKey });
      await notifyAndRemember(`lunch-workend-${todayKey.replace(/\s+/g, "-")}`, {
        title: "Vote for lunch before you leave",
        body: "Your work hours are over and you haven't voted for lunch yet.",
        odooUrl: settings.odooUrl, target,
      });
    }
  }
}

async function poll() {
  const settings = await getSettings();
  if (!settings.odooUrl) {
    return;
  }
  try {
    await checkpointTaskTimer(settings);
  } catch (err) {
    console.warn("Odoo Notifier: timer checkpoint failed", err.message);
  }
  try {
    await pollInbox(settings);
  } catch (err) {
    console.warn("Odoo Notifier: inbox poll failed", err.message);
  }
  try {
    if (!settings.partnerId) {
      const { partnerId } = await chrome.storage.local.get("partnerId");
      settings.partnerId = partnerId || null;
    }
    await pollChannels(settings);
  } catch (err) {
    console.warn("Odoo Notifier: channel poll failed", err.message);
  }
  try {
    if (!settings.partnerId) {
      const { partnerId } = await chrome.storage.local.get("partnerId");
      settings.partnerId = partnerId || null;
    }
    await pollCalls(settings);
  } catch (err) {
    console.warn("Odoo Notifier: call poll failed", err.message);
  }
  try {
    await pollAttendanceReminder(settings);
  } catch (err) {
    console.warn("Odoo Notifier: attendance reminder failed", err.message);
  }
  try {
    await pollStaleLeads(settings);
  } catch (err) {
    console.warn("Odoo Notifier: stale lead poll failed", err.message);
  }
  try {
    await pollMeetingsStartingSoon(settings);
  } catch (err) {
    console.warn("Odoo Notifier: meeting reminder failed", err.message);
  }
  try {
    await pollHelpdeskSla(settings);
  } catch (err) {
    console.warn("Odoo Notifier: helpdesk SLA poll failed", err.message);
  }
  try {
    await pollAttendanceEvents(settings);
  } catch (err) {
    console.warn("Odoo Notifier: attendance events poll failed", err.message);
  }
  try {
    await pollLunchVote(settings);
  } catch (err) {
    console.warn("Odoo Notifier: lunch vote poll failed", err.message);
  }
}

function notificationTargetUrl(target) {
  const { odooUrl, kind } = target;
  if (kind === "channel") {
    return `${odooUrl}/odoo/action-mail.action_discuss?active_id=${target.channelId}`;
  }
  if (kind === "url" || kind === "reminder") {
    return target.url;
  }
  return `${odooUrl}/web#model=${encodeURIComponent(target.model)}&id=${target.resId}&view_type=form`;
}

async function openNotificationTarget(notificationId) {
  const key = `map_${notificationId}`;
  const stored = await chrome.storage.local.get(key);
  const target = stored[key];
  chrome.notifications.clear(notificationId);
  if (!target) {
    return;
  }
  chrome.tabs.create({ url: notificationTargetUrl(target) });
  chrome.storage.local.remove(key);
}

chrome.notifications.onClicked.addListener(openNotificationTarget);

chrome.notifications.onButtonClicked.addListener((notificationId, buttonIndex) => {
  if (buttonIndex === 0) {
    openNotificationTarget(notificationId);
  } else {
    chrome.notifications.clear(notificationId);
  }
});

async function snoozeReminder(snoozeKey) {
  await chrome.storage.local.set({ [snoozeKey]: Date.now() });
}

async function approveRequest(settings, requestId, approve) {
  settings = await ensureLoggedIn(settings);
  return callKwWithLogin(settings, "approval.request", approve ? "action_approve" : "action_refuse", [[requestId]]);
}

// --- Server status: independent of the regular poll cycle (which the user
// can set as low as 0.5 min) — this always runs every 10 minutes, since
// hammering the server with an unauthenticated ping every 30 seconds would
// be pointless. Uses common.version — public, no login required, so it
// still works even if the stored credentials are wrong or expired. ---
async function checkServerStatus() {
  const { odooUrl } = await getSettings();
  if (!odooUrl) {
    return;
  }
  let isOnline = false;
  try {
    const version = await jsonRpc(odooUrl, "/jsonrpc", { service: "common", method: "version", args: [] });
    isOnline = !!version;
  } catch {
    isOnline = false;
  }
  const newStatus = isOnline ? "online" : "offline";
  const { serverStatus: previousStatus } = await chrome.storage.local.get("serverStatus");
  await chrome.storage.local.set({ serverStatus: newStatus, serverStatusCheckedAt: Date.now() });

  if (previousStatus && previousStatus !== newStatus) {
    const settings = await getSettings();
    if (newStatus === "offline" && !isMuted(settings, "serverStatus")) {
      await notifyAndRemember(`server-status-${Date.now()}`, {
        title: "Odoo server unreachable",
        body: `Could not reach ${odooUrl}. Checking again in ${SERVER_STATUS_INTERVAL_MINUTES} minutes.`,
        odooUrl,
        target: { kind: "url", url: odooUrl },
      });
    } else if (newStatus === "online" && !isMuted(settings, "serverStatus")) {
      await notifyAndRemember(`server-status-${Date.now()}`, {
        title: "Odoo server is back online",
        body: `${odooUrl} is reachable again.`,
        odooUrl,
        target: { kind: "url", url: odooUrl },
      });
    }
  }
}

async function setupAlarm() {
  const { pollMinutes } = await getSettings();
  chrome.alarms.clear(ALARM_NAME, () => {
    chrome.alarms.create(ALARM_NAME, { periodInMinutes: pollMinutes });
  });
  chrome.alarms.clear(SERVER_STATUS_ALARM_NAME, () => {
    chrome.alarms.create(SERVER_STATUS_ALARM_NAME, { periodInMinutes: SERVER_STATUS_INTERVAL_MINUTES });
  });
}

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === ALARM_NAME) {
    poll();
  } else if (alarm.name === SERVER_STATUS_ALARM_NAME) {
    checkServerStatus();
  }
});

// On install/browser-start, set up the recurring alarm AND poll immediately —
// otherwise the first check would only happen after a full pollMinutes delay,
// so reopening the browser wouldn't surface anything new until then.
chrome.runtime.onInstalled.addListener(() => {
  setupAlarm();
  poll();
  checkServerStatus();
});
chrome.runtime.onStartup.addListener(() => {
  setupAlarm();
  poll();
  checkServerStatus();
});

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type === "poll-now") {
    poll().then(() => sendResponse({ ok: true }));
    return true;
  }
  if (message?.type === "test-login") {
    const { odooUrl, db, login, password } = message.payload;
    authenticate(odooUrl.replace(/\/+$/, ""), db, login, password)
      .then((result) => sendResponse({ ok: true, uid: result.uid }))
      .catch((err) => sendResponse({ ok: false, error: err.message }));
    return true;
  }
  if (message?.type === "get-dashboard") {
    getSettings()
      .then((settings) => fetchDashboard(settings))
      .then((result) => sendResponse({ ok: true, result }))
      .catch((err) => sendResponse({ ok: false, error: err.message }));
    return true;
  }
  if (message?.type === "send-reply") {
    const { channelId, body } = message.payload;
    getSettings()
      .then((settings) => postReply(settings, channelId, body))
      .then(() => sendResponse({ ok: true }))
      .catch((err) => sendResponse({ ok: false, error: err.message }));
    return true;
  }
  if (message?.type === "snooze-reminder") {
    snoozeReminder(message.payload.snoozeKey).then(() => sendResponse({ ok: true }));
    return true;
  }
  if (message?.type === "approve-request" || message?.type === "refuse-request") {
    const { requestId } = message.payload;
    getSettings()
      .then((settings) => approveRequest(settings, requestId, message.type === "approve-request"))
      .then(() => sendResponse({ ok: true }))
      .catch((err) => sendResponse({ ok: false, error: err.message }));
    return true;
  }
  if (message?.type === "recompute-badge") {
    chrome.storage.local.get("notificationLog").then(({ notificationLog }) => {
      updateBadge((notificationLog || []).length).then(() => sendResponse({ ok: true }));
    });
    return true;
  }
  if (message?.type === "check-permissions") {
    getSettings()
      .then((settings) => checkModuleAccess(settings))
      .then((result) => sendResponse({ ok: true, result }))
      .catch((err) => sendResponse({ ok: false, error: err.message }));
    return true;
  }
  if (message?.type === "call-kw") {
    const { model, method, args, kwargs } = message.payload;
    getSettings()
      .then((settings) => callKwWithLogin(settings, model, method, args, kwargs || {}))
      .then((result) => sendResponse({ ok: true, result }))
      .catch((err) => sendResponse({ ok: false, error: err.message }));
    return true;
  }
  if (message?.type === "get-lunch") {
    getSettings()
      .then(async (settings) => ({
        state: await fetchLunchState(settings),
        overview: await fetchLunchOverview(settings).catch(() => null),
      }))
      .then((data) => sendResponse({ ok: true, ...data }))
      .catch((err) => sendResponse({ ok: false, error: err.message }));
    return true;
  }
  if (message?.type === "cast-lunch-vote") {
    getSettings()
      .then((settings) => castLunchVote(settings, message.payload?.choice))
      .then(() => sendResponse({ ok: true }))
      .catch((err) => sendResponse({ ok: false, error: err.message }));
    return true;
  }
  if (message?.type === "start-timer") {
    getSettings()
      .then((settings) => startTaskTimer(settings, message.payload))
      .then((activeTimer) => sendResponse({ ok: true, activeTimer }))
      .catch((err) => sendResponse({ ok: false, error: err.message }));
    return true;
  }
  if (message?.type === "stop-timer") {
    getSettings()
      .then((settings) => stopTaskTimer(settings, message.payload?.description))
      .then((result) => sendResponse({ ok: true, result }))
      .catch((err) => sendResponse({ ok: false, error: err.message }));
    return true;
  }
  if (message?.type === "get-timer-status") {
    chrome.storage.local.get("activeTimer").then(({ activeTimer }) => sendResponse({ ok: true, activeTimer: activeTimer || null }));
    return true;
  }
  if (message?.type === "get-server-status") {
    chrome.storage.local
      .get(["serverStatus", "serverStatusCheckedAt"])
      .then(({ serverStatus, serverStatusCheckedAt }) =>
        sendResponse({ ok: true, status: serverStatus || null, checkedAt: serverStatusCheckedAt || null })
      );
    return true;
  }
  if (message?.type === "check-server-status-now") {
    checkServerStatus().then(() =>
      chrome.storage.local.get(["serverStatus", "serverStatusCheckedAt"]).then(({ serverStatus, serverStatusCheckedAt }) =>
        sendResponse({ ok: true, status: serverStatus || null, checkedAt: serverStatusCheckedAt || null })
      )
    );
    return true;
  }
});

chrome.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && (changes.odooUrl || changes.pollMinutes)) {
    setupAlarm();
    poll();
    checkServerStatus();
  }
});
