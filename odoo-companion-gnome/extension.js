// Odoo Companion — GNOME Shell extension (GNOME 45+).
//
// Connects directly to the user's own Odoo 18/19 instance — no middleman
// server — to show desktop notifications and a quick-stats dropdown in the
// top bar. Sibling of the Odoo Companion browser extension; see that
// project's README for the full feature set this is a focused subset of.
//
// Security notes (see also README.md "Security"):
//  - The Odoo password/API key is stored in the system keyring via
//    libsecret (secrets.js), not in GSettings/dconf — dconf is plain,
//    user-readable config, not encrypted storage.
//  - Every request goes straight from this machine to the Odoo URL the
//    user configures via Odoo's own external API (execute_kw), authenticated
//    as that real user — identical access as the Odoo web client. There is
//    no sudo/elevated-access path anywhere in this code.
//  - All dynamic, Odoo-derived text (message bodies, names, etc.) is set
//    via plain St.Label `.text`/MessageTray.Notification `body`, never via
//    `set_markup()`/`use_markup` — so Odoo data can never inject Pango
//    markup into the Shell UI (the GJS-UI equivalent of an XSS guard).

import GObject from 'gi://GObject';
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import St from 'gi://St';

import { Extension } from 'resource:///org/gnome/shell/extensions/extension.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import * as MessageTray from 'resource:///org/gnome/shell/ui/messageTray.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

import { authenticate, execObjectKw } from './odooApi.js';
import { lookupSecret } from './secrets.js';

const ATTENDANCE_REMINDER_INTERVAL_MS = 60 * 60 * 1000;
const SERVER_STATUS_POLL_SECONDS = 10 * 60;
const STARTUP_RETRY_SECONDS = 30;

const OdooCompanionIndicator = GObject.registerClass(
class OdooCompanionIndicator extends PanelMenu.Button {
  _init(extension) {
    super._init(0.0, 'Odoo Companion', false);
    this._extension = extension;
    this._settings = extension.getSettings();

    this._icon = new St.Icon({ icon_name: 'mail-unread-symbolic', style_class: 'system-status-icon' });
    this.add_child(this._icon);

    this._session = { uid: null, partnerId: null }; // in-memory only — re-authenticates after a Shell restart
    this._state = {
      lastMessageId: 0,
      inboxBaselineDone: false,
      lastChannelMessageId: 0,
      channelBaselineDone: false,
      activeCallChannels: new Set(),
      attendanceReminderLastNotified: 0,
    };

    this._source = new MessageTray.Source({
      title: 'Odoo Companion',
      icon: new Gio.ThemedIcon({ name: 'mail-unread-symbolic' }),
    });
    Main.messageTray.add(this._source);

    this._buildMenu();
    this._refresh();

    const pollMinutes = Math.max(1, this._settings.get_int('poll-minutes'));
    this._timeoutId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, pollMinutes * 60, () => {
      this._refresh();
      return GLib.SOURCE_CONTINUE;
    });

    this._serverStatusTimeoutId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, SERVER_STATUS_POLL_SECONDS, () => {
      this._refreshServerStatus();
      return GLib.SOURCE_CONTINUE;
    });

    this._networkMonitor = Gio.NetworkMonitor.get_default();
    if (this._networkMonitor) {
      if (!this._networkMonitor.network_available) {
        this._setStatus('Waiting for network connection…');
      }
      this._networkMonitorConnection = this._networkMonitor.connect('notify::network-available', () => {
        if (this._networkMonitor.network_available) {
          this._setStatus('Network connected — refreshing...');
          this._refresh();
        }
      });
    }
  }

  _buildMenu() {
    this._statusItem = new PopupMenu.PopupMenuItem('Checking…', { reactive: false });
    this.menu.addMenuItem(this._statusItem);

    this._serverStatusRow = new PopupMenu.PopupMenuItem('Server status: —', { reactive: false });
    this.menu.addMenuItem(this._serverStatusRow);
    this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());

    this._statRows = {};
    for (const [key, label] of [
      ['checkin', 'Checked in'],
      ['checkout', 'Checked out'],
      ['hours', 'Hours worked today'],
      ['tasks', 'Open tasks'],
    ]) {
      const item = new PopupMenu.PopupMenuItem('', { reactive: false });
      item.label.text = `${label}: —`;
      this.menu.addMenuItem(item);
      this._statRows[key] = item;
    }
    this.menu.addMenuItem(new PopupMenu.PopupSeparatorMenuItem());

    const refreshItem = new PopupMenu.PopupMenuItem('Refresh');
    refreshItem.connect('activate', () => this._refresh());
    this.menu.addMenuItem(refreshItem);

    const openItem = new PopupMenu.PopupMenuItem('Open Odoo');
    openItem.connect('activate', () => {
      const url = this._settings.get_string('odoo-url');
      if (url) Gio.AppInfo.launch_default_for_uri(url, null);
    });
    this.menu.addMenuItem(openItem);

    const settingsItem = new PopupMenu.PopupMenuItem('Settings');
    settingsItem.connect('activate', () => this._extension.openPreferences());
    this.menu.addMenuItem(settingsItem);
  }

  _setStatus(text) {
    this._statusItem.label.text = text;
  }

  _setStat(key, text) {
    const item = this._statRows[key];
    if (item) item.label.text = text;
  }

  _notify(title, body, url) {
    const notification = new MessageTray.Notification({
      source: this._source,
      title,
      body,
      isTransient: false,
    });
    if (url) {
      notification.connect('activated', () => {
        Gio.AppInfo.launch_default_for_uri(url, null);
      });
    }
    this._source.addNotification(notification);
  }

  _setServerStatus(text) {
    if (this._serverStatusRow) {
      this._serverStatusRow.label.text = `Server status: ${text}`;
    }
  }

  _scheduleRefreshRetry(seconds = STARTUP_RETRY_SECONDS) {
    if (this._retryTimeoutId) {
      GLib.source_remove(this._retryTimeoutId);
      this._retryTimeoutId = null;
    }
    this._retryTimeoutId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, seconds, () => {
      this._retryTimeoutId = null;
      this._refresh();
      return GLib.SOURCE_REMOVE;
    });
  }

  _shouldRetry(err) {
    const msg = String(err.message || '').toLowerCase();
    return msg.includes('could not reach') || msg.includes('network') || msg.includes('connection') || msg.includes('timed out');
  }

  async _refreshServerStatus() {
    const odooUrl = this._settings.get_string('odoo-url');
    if (!odooUrl) {
      this._setServerStatus('Not configured');
      return;
    }
    try {
      await fetchOdooVersion(odooUrl);
      this._setServerStatus('Online');
    } catch {
      this._setServerStatus('Offline');
    }
  }

  async _ensureLoggedIn() {
    if (this._session.uid) return;
    const odooUrl = this._settings.get_string('odoo-url');
    const db = this._settings.get_string('db');
    const login = this._settings.get_string('login');
    if (!odooUrl || !db || !login) {
      throw new Error('Not configured — open Settings first.');
    }
    const secret = await lookupSecret(login);
    if (!secret) {
      throw new Error('No password/API key saved — open Settings first.');
    }
    const { uid, partnerId } = await authenticate(odooUrl, db, login, secret);
    this._session = { uid, partnerId, odooUrl, db, login, secret };
  }

  async _callKw(model, method, args, kwargs = {}) {
    const { odooUrl, db, uid, secret } = this._session;
    try {
      return await execObjectKw(odooUrl, db, uid, secret, model, method, args, kwargs);
    } catch (err) {
      if (err.name2?.endsWith('AccessDenied')) {
        this._session.uid = null; // credentials may have changed — force re-auth next call
      }
      throw err;
    }
  }

  async _refresh() {
    await this._refreshServerStatus();

    try {
      await this._ensureLoggedIn();
    } catch (err) {
      this._setStatus(err.message);
      if (this._shouldRetry(err)) {
        this._scheduleRefreshRetry();
      }
      return;
    }
    this._setStatus(`Watching: ${this._session.odooUrl}`);

    await this._safe(() => this._pollInbox());
    await this._safe(() => this._pollChannels());
    await this._safe(() => this._pollCalls());
    await this._safe(() => this._pollAttendanceReminder());
    await this._safe(() => this._loadQuickStats());
  }

  async _safe(fn) {
    try {
      await fn();
    } catch (err) {
      console.warn(`Odoo Companion: ${err.message}`);
    }
  }

  // --- Inbox (mentions/assignments/follower updates, any model) ---
  async _pollInbox() {
    if (!this._settings.get_boolean('inbox-baseline-done')) {
      const [latest] = await this._callKw(
        'mail.message',
        'search_read',
        [[['needaction', '=', true]], ['id']],
        { order: 'id desc', limit: 1 }
      );
      this._settings.set_int('last-message-id', latest?.id || 0);
      this._settings.set_boolean('inbox-baseline-done', true);
      return;
    }

    const lastMessageId = this._settings.get_int('last-message-id');
    const messages = await this._callKw(
      'mail.message',
      'search_read',
      [
        [['needaction', '=', true], ['id', '>', lastMessageId]],
        ['id', 'subject', 'body', 'record_name', 'model', 'res_id', 'author_id'],
      ],
      { order: 'id asc', limit: 50 }
    );
    const muted = this._settings.get_boolean('mute-inbox');
    let maxMessageId = this._settings.get_int('last-message-id');
    for (const msg of messages || []) {
      maxMessageId = Math.max(maxMessageId, msg.id);
      if (muted) continue;
      const author = msg.author_id ? msg.author_id[1] : 'Odoo';
      const title = msg.record_name ? `${author} — ${msg.record_name}` : author;
      const body = stripHtml(msg.body) || msg.subject || 'New notification';
      const url = `${this._session.odooUrl}/web#model=${encodeURIComponent(msg.model)}&id=${msg.res_id}&view_type=form`;
      this._notify(title, body, url);
    }
    this._settings.set_int('last-message-id', maxMessageId);
  }

  // --- Discuss chat/channel messages — scoped strictly to channels this
  // user is actually a member of (defense-in-depth, mirroring the browser
  // extension's fix for the same class of bug: a message_type filter alone
  // is not a membership check). ---
  async _myChannelIds() {
    const memberships = await this._callKw('discuss.channel.member', 'search_read', [
      [['partner_id', '=', this._session.partnerId]],
      ['channel_id'],
    ]);
    return [...new Set((memberships || []).map((m) => m.channel_id[0]))];
  }

  async _pollChannels() {
    const myChannelIds = await this._myChannelIds();
    if (myChannelIds.length === 0) return;

    if (!this._settings.get_boolean('channel-baseline-done')) {
      const [latest] = await this._callKw(
        'mail.message',
        'search_read',
        [[['model', '=', 'discuss.channel'], ['res_id', 'in', myChannelIds]], ['id']],
        { order: 'id desc', limit: 1 }
      );
      this._settings.set_int('last-channel-message-id', latest?.id || 0);
      this._settings.set_boolean('channel-baseline-done', true);
      return;
    }

    const lastChannelMessageId = this._settings.get_int('last-channel-message-id');
    const messages = await this._callKw(
      'mail.message',
      'search_read',
      [
        [
          ['model', '=', 'discuss.channel'],
          ['res_id', 'in', myChannelIds],
          ['id', '>', lastChannelMessageId],
          ['author_id', '!=', this._session.partnerId],
          ['message_type', 'in', ['comment', 'notification']],
        ],
        ['id', 'body', 'author_id', 'res_id'],
      ],
      { order: 'id asc', limit: 50 }
    );
    if (!messages || messages.length === 0) return;

    const muted = this._settings.get_boolean('mute-channels');
    let maxId = lastChannelMessageId;
    for (const msg of messages) {
      maxId = Math.max(maxId, msg.id);
      if (muted) continue;
      const author = msg.author_id ? msg.author_id[1] : 'Odoo';
      const body = stripHtml(msg.body) || 'New message';
      const url = `${this._session.odooUrl}/odoo/action-mail.action_discuss?active_id=${msg.res_id}`;
      this._notify(author, body, url);
    }
    this._settings.set_int('last-channel-message-id', maxId);
  }

  // --- Discuss voice/video calls — see browser extension's pollCalls() for
  // why this needs its own poll rather than relying on chat messages
  // (Odoo 19 removed the "X started a call" system message). ---
  async _pollCalls() {
    const myChannelIds = await this._myChannelIds();
    if (myChannelIds.length === 0) return;

    const sessions = await this._callKw('discuss.channel.rtc.session', 'search_read', [
      [
        ['channel_id', 'in', myChannelIds],
        ['partner_id', '!=', this._session.partnerId],
      ],
      ['channel_id', 'partner_id'],
    ]);
    const activeChannelIds = new Set((sessions || []).map((s) => s.channel_id[0]));
    const previouslyActive = this._state.activeCallChannels;
    const newlyActive = [...activeChannelIds].filter((id) => !previouslyActive.has(id));

    if (newlyActive.length && !this._settings.get_boolean('mute-calls')) {
      const channels = await this._callKw('discuss.channel', 'read', [newlyActive, ['name', 'channel_type']]);
      const channelById = Object.fromEntries(channels.map((c) => [c.id, c]));
      for (const cid of newlyActive) {
        const channel = channelById[cid];
        const caller = (sessions || []).find((s) => s.channel_id[0] === cid)?.partner_id?.[1] || 'Someone';
        const title = channel?.channel_type === 'chat' ? `${caller} is calling` : `Call started — ${channel?.name || 'Channel'}`;
        const url = `${this._session.odooUrl}/odoo/action-mail.action_discuss?active_id=${cid}`;
        this._notify(title, 'Incoming Discuss call', url);
      }
    }
    this._state.activeCallChannels = activeChannelIds;
  }

  // --- No-check-in-yet reminder ---
  async _pollAttendanceReminder() {
    if (this._settings.get_boolean('mute-attendance')) return;
    const [userRow] = await this._callKw('res.users', 'read', [[this._session.uid], ['employee_id']]);
    const employeeId = userRow?.employee_id?.[0];
    if (!employeeId) return;

    const today = localDateStr();
    const sessionsToday = await this._callKw('hr.attendance', 'search_count', [
      [['employee_id', '=', employeeId], ['check_in', '>=', `${today} 00:00:00`]],
    ]);
    if (sessionsToday > 0) return;

    const now = Date.now();
    if (now - this._state.attendanceReminderLastNotified < ATTENDANCE_REMINDER_INTERVAL_MS) return;
    this._state.attendanceReminderLastNotified = now;
    this._notify('You have not checked in yet', "Don't forget to clock in today.", `${this._session.odooUrl}/odoo/attendances`);
  }

  // --- Quick stats dropdown ---
  async _loadQuickStats() {
    const [userRow] = await this._callKw('res.users', 'read', [[this._session.uid], ['employee_id']]);
    const employeeId = userRow?.employee_id?.[0];

    if (employeeId) {
      const { start, end } = localDayBoundsUtc();
      const todaySessions = await this._callKw(
        'hr.attendance',
        'search_read',
        [
          [['employee_id', '=', employeeId], ['check_in', '>=', start], ['check_in', '<=', end]],
          ['check_in', 'check_out'],
        ],
        { order: 'check_in asc', limit: 50 }
      );
      if (todaySessions?.length) {
        const first = todaySessions[0];
        const last = todaySessions[todaySessions.length - 1];
        this._setStat('checkin', `Checked in: ${fmtTime(first.check_in)}`);
        this._setStat('checkout', `Checked out: ${last.check_out ? fmtTime(last.check_out) : 'still checked in'}`);
        const seconds = todaySessions.reduce((sum, s) => {
          if (!s.check_out) return sum;
          return sum + (parseOdooDt(s.check_out) - parseOdooDt(s.check_in)) / 1000;
        }, 0);
        this._setStat('hours', `Hours worked today: ${formatClock(seconds)}`);
      } else {
        this._setStat('checkin', 'Checked in: —');
        this._setStat('checkout', 'Checked out: —');
        this._setStat('hours', 'Hours worked today: 0:00');
      }
    }

    const tasksOpen = await this._callKw('project.task', 'search_count', [
      [['user_ids', 'in', [this._session.uid]], ['state', 'not in', ['1_done', '1_canceled']]],
    ]);
    this._setStat('tasks', `Open tasks: ${tasksOpen}`);
  }

  destroy() {
    if (this._timeoutId) {
      GLib.source_remove(this._timeoutId);
      this._timeoutId = null;
    }
    if (this._serverStatusTimeoutId) {
      GLib.source_remove(this._serverStatusTimeoutId);
      this._serverStatusTimeoutId = null;
    }
    if (this._retryTimeoutId) {
      GLib.source_remove(this._retryTimeoutId);
      this._retryTimeoutId = null;
    }
    if (this._networkMonitor && this._networkMonitorConnection) {
      this._networkMonitor.disconnect(this._networkMonitorConnection);
      this._networkMonitorConnection = null;
    }
    super.destroy();
  }
});

function stripHtml(html) {
  return (html || '')
    .replace(/<[^>]*>/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function localDateStr(date = new Date()) {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

function localDayBoundsUtc(date = new Date()) {
  const start = new Date(date.getFullYear(), date.getMonth(), date.getDate(), 0, 0, 0);
  const end = new Date(date.getFullYear(), date.getMonth(), date.getDate(), 23, 59, 59);
  const toOdoo = (d) => d.toISOString().slice(0, 19).replace('T', ' ');
  return { start: toOdoo(start), end: toOdoo(end) };
}

function parseOdooDt(s) {
  return new Date(`${s.replace(' ', 'T')}Z`).getTime();
}

function fmtTime(s) {
  return new Date(parseOdooDt(s)).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function formatClock(totalSeconds) {
  const h = Math.floor(totalSeconds / 3600);
  const m = Math.floor((totalSeconds % 3600) / 60);
  return `${h}:${String(m).padStart(2, '0')}`;
}

export default class OdooCompanionExtension extends Extension {
  enable() {
    this._indicator = new OdooCompanionIndicator(this);
    Main.panel.addToStatusArea(this.uuid, this._indicator);
  }

  disable() {
    this._indicator?.destroy();
    this._indicator = null;
  }
}
