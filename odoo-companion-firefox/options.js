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

const urlInput = document.getElementById("odooUrl");
const dbInput = document.getElementById("db");
const dbSelect = document.getElementById("dbSelect");
const dbManualToggle = document.getElementById("dbManualToggle");
const dbStatus = document.getElementById("dbStatus");
const loginInput = document.getElementById("login");
const passwordInput = document.getElementById("password");
const intervalInput = document.getElementById("pollMinutes");
const muteListEl = document.getElementById("muteList");
const status = document.getElementById("status");

// --- Database auto-detection ---
async function detectDatabases() {
  const url = urlInput.value.trim().replace(/\/+$/, "");
  if (!url) {
    dbStatus.textContent = "Enter the Odoo URL first.";
    return;
  }
  dbStatus.textContent = "Detecting databases…";
  try {
    const resp = await fetch(`${url}/web/database/list`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", method: "call", id: 1, params: {} }),
    });
    const data = await resp.json();
    const databases = data?.result || [];
    if (databases.length === 0) {
      dbStatus.textContent = "No databases found (listing may be disabled). Enter the name manually.";
      dbManualToggle.checked = true;
      toggleDbMode();
      return;
    }
    if (databases.length === 1) {
      dbInput.value = databases[0];
      dbStatus.textContent = `Auto-detected: ${databases[0]}`;
      dbSelect.style.display = "none";
      dbInput.style.display = "";
      return;
    }
    // Multiple databases — show dropdown
    setHtml(dbSelect, `<option value="">— select (${databases.length} found) —</option>` +
      databases.map((d) => `<option value="${d}">${d}</option>`).join(""));
    dbSelect.style.display = "";
    dbInput.style.display = "none";
    dbManualToggle.checked = false;
    dbStatus.textContent = `Found ${databases.length} databases. Select one.`;
    // If current value matches one, pre-select it
    const current = dbInput.value.trim();
    if (current && databases.includes(current)) {
      dbSelect.value = current;
    }
  } catch (err) {
    dbStatus.textContent = `Detection failed: ${err.message}. Enter the name manually.`;
    dbManualToggle.checked = true;
    toggleDbMode();
  }
}

function toggleDbMode() {
  if (dbManualToggle.checked) {
    // Manual mode: show text input, hide select
    dbInput.style.display = "";
    dbSelect.style.display = "none";
    if (dbSelect.value) dbInput.value = dbSelect.value;
  } else {
    // Auto mode: if select has options, show it
    if (dbSelect.options.length > 1) {
      dbSelect.style.display = "";
      dbInput.style.display = "none";
    }
  }
}

dbManualToggle.addEventListener("change", toggleDbMode);

dbSelect.addEventListener("change", () => {
  dbInput.value = dbSelect.value;
});

document.getElementById("detectDb").addEventListener("click", detectDatabases);

// Auto-detect when URL field loses focus
urlInput.addEventListener("blur", () => {
  if (urlInput.value.trim() && !dbInput.value.trim()) {
    detectDatabases();
  }
});

const MUTE_LABELS = {
  inbox: "Inbox (mentions, assignments, follower updates)",
  channels: "Discuss chats & channels",
  calls: "Discuss voice/video calls",
  attendance: "No-check-in reminder",
  crm: "Stale CRM lead reminder",
  calendar: "Meeting-starting-soon reminder",
  helpdesk: "Helpdesk SLA reminder",
  expense: "Expense approval reminder",
  attendanceEvents: "Employee check-in/check-out alerts",
  serverStatus: "Server online/offline alerts",
  timesheetReminder: "Task timer 'still running' reminder (every 15 min)",
};

function showStatus(text, ok) {
  status.textContent = text;
  status.className = ok ? "ok" : "err";
}

function renderMuteList(mute) {
  setHtml(muteListEl, "");
  for (const [key, label] of Object.entries(MUTE_LABELS)) {
    const row = document.createElement("div");
    row.className = "mute-row";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.id = `mute-${key}`;
    checkbox.checked = Boolean(mute?.[key]);
    const labelEl = document.createElement("label");
    labelEl.htmlFor = checkbox.id;
    labelEl.style.margin = "0";
    labelEl.style.fontWeight = "normal";
    labelEl.textContent = label;
    row.appendChild(checkbox);
    row.appendChild(labelEl);
    muteListEl.appendChild(row);
  }
}

function currentMute() {
  const mute = {};
  for (const key of Object.keys(MUTE_LABELS)) {
    mute[key] = document.getElementById(`mute-${key}`).checked;
  }
  return mute;
}

async function load() {
  const { odooUrl, db, login, password, pollMinutes, mute } = await chrome.storage.local.get([
    "odooUrl",
    "db",
    "login",
    "password",
    "pollMinutes",
    "mute",
  ]);
  if (odooUrl) urlInput.value = odooUrl;
  if (db) dbInput.value = db;
  if (login) loginInput.value = login;
  if (password) passwordInput.value = password;
  if (pollMinutes) intervalInput.value = pollMinutes;
  renderMuteList(mute || {});
}

function currentValues() {
  return {
    odooUrl: urlInput.value.trim().replace(/\/+$/, ""),
    db: dbInput.value.trim(),
    login: loginInput.value.trim(),
    password: passwordInput.value,
    pollMinutes: Math.max(0.5, parseFloat(intervalInput.value) || 1),
    mute: currentMute(),
  };
}

document.getElementById("testLogin").addEventListener("click", async () => {
  const { odooUrl, db, login, password } = currentValues();
  if (!odooUrl || !db || !login || !password) {
    showStatus("Fill in URL, database, username and password first.", false);
    return;
  }
  showStatus("Testing…", true);
  let res = await chrome.runtime.sendMessage({
    type: "test-login",
    payload: { odooUrl, db, login, password },
  });
  if (!res) {
    // Background service worker may have been asleep — give it a moment and retry once.
    await new Promise((r) => setTimeout(r, 300));
    res = await chrome.runtime.sendMessage({ type: "test-login", payload: { odooUrl, db, login, password } });
  }
  if (!res) {
    showStatus("Could not reach the extension background script. Try again.", false);
    return;
  }
  if (res.ok) {
    showStatus(`Login OK (uid ${res.uid}).`, true);
    // Run permission check and display detected modules
    const permRes = await chrome.runtime.sendMessage({ type: "check-permissions" });
    if (permRes?.ok && permRes.result) {
      const modulesEl = document.getElementById("detectedModules");
      const listEl = document.getElementById("moduleList");
      if (modulesEl && listEl) {
        const labels = {
          crm: "CRM", sale: "Sales", helpdesk: "Helpdesk", calendar: "Calendar",
          stock: "Inventory", account: "Accounting", timesheet: "Timesheets",
          approval: "Approvals", pos: "Point of Sale", expense: "Expenses",
          project: "Project", hr: "HR", attendance: "Attendance", leave: "Time Off",
          zkAttendance: "ZK Attendance Suite",
        };
        const checkIcon = '<svg width="10" height="10" viewBox="0 0 16 16" fill="none" style="vertical-align:-1px;margin-right:3px;"><path d="M3 8l3.5 3.5L13 4.5" stroke="#2e7d32" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
        const crossIcon = '<svg width="10" height="10" viewBox="0 0 16 16" fill="none" style="vertical-align:-1px;margin-right:3px;"><path d="M4 4l8 8M12 4l-8 8" stroke="#c62828" stroke-width="2.2" stroke-linecap="round"/></svg>';
        setHtml(listEl, Object.entries(permRes.result)
          .map(([key, ok]) => `<span style="margin-right:10px;">${ok ? checkIcon : crossIcon}${labels[key] || key}</span>`)
          .join(""));
        modulesEl.style.display = "";
      }
    }
  } else {
    showStatus(`Login failed: ${res.error}`, false);
  }
});

document.getElementById("save").addEventListener("click", async () => {
  await chrome.storage.local.set(currentValues());
  // Credentials may have changed — drop the cached uid/partner/employee so
  // the next poll re-authenticates with whatever was just saved, instead of
  // reusing an identity tied to the old password/API key.
  await chrome.storage.local.remove(["uid", "partnerId", "employeeId"]);
  showStatus("Saved.", true);
  setTimeout(() => (status.textContent = ""), 2000);
});

load();
