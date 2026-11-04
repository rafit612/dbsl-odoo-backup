import { markRaw, proxy, toRaw } from "@odoo/owl";

import { browser } from "@web/core/browser/browser";
import { isMobileOS } from "@web/core/browser/feature_detection";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

import { DotbdVoipCallMethodDialog } from "./call_method_dialog";
import { DeviceSettings } from "./devices";
import { Ringtone } from "./ringtone";
import { SipUserAgent } from "./user_agent";

const DEMO_ANSWER_DELAY = 2500;
// An ask-first transfer that is not answered in this time comes back.
const CONSULT_NO_ANSWER_DELAY = 30000;

/**
 * Set to true by the softphone UI files (static/src/softphone, web). The
 * Enterprise bridge removes those files from the bundle, and the service then
 * only handles the desk phone and shows incoming calls as notifications.
 */
export const softphoneUi = { enabled: false };

/** Do Not Disturb is on, and its end time (if any) is not passed yet. */
export function isDndActive(config) {
    if (!config?.dnd) {
        return false;
    }
    return !config.dndUntil || luxon.DateTime.fromSQL(config.dndUntil, { zone: "utc" }) > luxon.DateTime.utc();
}

/** Turn a raw SIP / browser error into what the user should check. */
export function friendlyError(raw, config) {
    const text = String(raw || "");
    const server = config?.provider?.wsServer || "";
    if (/\b(401|403|407)\b/.test(text)) {
        return _t("The PBX refused your extension or password. Check them in Preferences > VoIP.");
    }
    if (/\b404\b/.test(text)) {
        return _t("The PBX does not know your extension. Ask your administrator to create it.");
    }
    if (/NotAllowedError|Permission denied|not allowed/i.test(text)) {
        return _t("The browser blocked the microphone. Allow it for this site, then try again.");
    }
    if (/NotFoundError|Requested device not found/i.test(text)) {
        return _t("No microphone was found. Plug one in or pick another in the device settings.");
    }
    if (/WebSocket|transport|connect|ECONNREFUSED|1006/i.test(text)) {
        if (server.startsWith("wss://") || !server) {
            return _t("Cannot reach the PBX at %s. Check the WebSocket URL, and that the PBX certificate is valid.", server);
        }
        return _t("Cannot reach the PBX at %s. Browsers only allow ws:// from an http page; use wss://.", server);
    }
    return text;
}

export function cleanNumber(number) {
    return (number || "").replace(/[^0-9+*#]/g, "");
}

/**
 * State and actions of the phone, shared by the softphone window, the
 * systray button and the phone-field click handler.
 *
 * `session` is the call in progress (at most one):
 *   { call, status, muted, held, startedAt, desk, sip, showKeypad,
 *     transferring, recording, ended, note }
 * where `call` is the dotbd.voip.call record formatted by the server and
 * `status` one of calling | ringing | incoming | ongoing | ended.
 */
export class DotbdVoip {
    constructor(env, services) {
        this.env = env;
        this.orm = services.orm;
        this.notification = services.notification;
        this.action = services.action;
        this.dialog = services.dialog;
        // Tests switch this on to exercise the mobile flow on a desktop browser.
        this.forceMobile = false;
        this.busService = services.bus_service;
        this.multiTab = services.multi_tab;
        this.devices = new DeviceSettings();
        this.ringtone = new Ringtone(this.devices);
        this.sip = null;
        // Bus notifications can arrive late (the bus replays recent ones on
        // reconnect): a finished call must not reopen or come back to life.
        this.finishedCallIds = new Set();
        this.state = proxy({
            config: null,
            loaded: false,
            open: false,
            folded: false,
            tab: "recent",
            search: "",
            registration: "disabled",
            registrationError: "",
            session: null,
            missedCalls: 0,
            recent: [],
            contacts: [],
            activities: [],
            loadingList: false,
            // Contact card opened from a Recent / Contacts / Activities row:
            // { phone, partner, call, activity }
            detail: null,
        });
        this.ready = this.loadConfig();
        this.tags = null;
        this.busService.subscribe("dotbd_voip/call", (payload) => this._onBusCall(payload));
        browser.addEventListener("beforeunload", () => this.sip?.stop());
        // One registration per user and browser: the main tab takes incoming
        // calls, and hands over when it closes.
        this.multiTab.bus.addEventListener("become_main_tab", () =>
            this.sip?.register().catch((error) => {
                this.state.registration = "error";
                this.state.registrationError = friendlyError(error.message, this.config);
            })
        );
        this.multiTab.bus.addEventListener("no_longer_main_tab", () => this.sip?.unregister());
    }

    get hasSoftphoneUi() {
        return softphoneUi.enabled;
    }

    // ------------------------------------------------------------------
    // Configuration
    // ------------------------------------------------------------------

    async loadConfig() {
        try {
            const config = await this.orm.call("res.users", "dotbd_voip_get_config", []);
            this.state.config = config;
            this.state.missedCalls = config.missedCalls;
        } catch {
            // Portal users or a user without VoIP rights: the phone stays off.
            this.state.config = null;
        }
        this.state.loaded = true;
        if (this.state.config && this.hasSoftphoneUi) {
            this.connect();
        }
    }

    get config() {
        return this.state.config;
    }

    get isDemo() {
        return this.config?.provider?.mode === "demo";
    }

    get callMethod() {
        return this.config?.callMethod || "softphone";
    }

    /** "Ring another phone first" also goes through the browser's SIP agent. */
    get usesSoftphone() {
        return ["softphone", "external"].includes(this.callMethod);
    }

    /** Do Not Disturb, including one that ran out while the page was open. */
    get isDnd() {
        return isDndActive(this.config);
    }

    get canUseSoftphone() {
        const config = this.config;
        if (!config?.provider) {
            return false;
        }
        if (this.isDemo) {
            return true;
        }
        return Boolean(
            config.username &&
                config.secret &&
                config.provider.wsServer &&
                // Not on Odoo's `browser` wrapper, which only exposes a few globals.
                window.RTCPeerConnection &&
                navigator.mediaDevices
        );
    }

    /** Start the SIP registration when the softphone is the user's method. */
    async connect() {
        if (!this.usesSoftphone || this.isDemo || this.sip || !this.canUseSoftphone) {
            this.state.registration = this.isDemo ? "demo" : this.state.registration;
            return;
        }
        this.sip = new SipUserAgent({
            onRegistration: (state, error) => {
                this.state.registration = state;
                this.state.registrationError = error ? friendlyError(error, this.config) : "";
            },
            onAudioError: () =>
                this.notification.add(_t("The browser could not play call audio. Check the selected speaker."), {
                    type: "warning",
                }),
            onInvite: (invitation) => this._onSipInvite(invitation),
            onSessionState: (sipSession, state, detail) =>
                this._onSipSessionState(sipSession, state, detail),
        }, this.devices);
        try {
            await this.sip.start(this.config, { register: await this.multiTab.isOnMainTab() });
        } catch (error) {
            this.state.registration = "error";
            this.state.registrationError = friendlyError(error.message || error, this.config);
        }
    }

    async reconnect() {
        await this.sip?.stop();
        this.sip = null;
        this.state.registration = "disabled";
        await this.loadConfig();
    }

    // ------------------------------------------------------------------
    // Window
    // ------------------------------------------------------------------

    toggle() {
        this.state.open ? this.close() : this.show();
    }

    show() {
        this.state.open = true;
        this.state.folded = false;
        if (this.state.missedCalls) {
            this.state.missedCalls = 0;
            this.orm.call("dotbd.voip.call", "mark_all_seen", []);
        }
        this.loadTab();
    }

    close() {
        if (this.state.session && this.state.session.status !== "ended") {
            this.state.folded = true;
            return;
        }
        this.state.session = null;
        this.state.open = false;
    }

    setTab(tab) {
        this.state.tab = tab;
        this.state.detail = null;
        this.loadTab();
    }

    // ------------------------------------------------------------------
    // Contact card
    // ------------------------------------------------------------------

    async openDetail({ phone, partner = false, call = false, activity = false }) {
        this.state.detail = { phone, partner, call, activity, actions: null };
        const actions = await this.orm.call("dotbd.voip.call", "get_card_actions", [phone || ""], {
            partner_id: partner?.id || false,
        });
        if (this.state.detail?.phone === phone) {
            this.state.detail.actions = actions;
        }
    }

    /** "Go to": the records of one app linked to this contact or number. */
    openLinked(item) {
        const single = item.ids.length === 1;
        return this._doAction({
            type: "ir.actions.act_window",
            name: item.label,
            res_model: item.model,
            res_id: single ? item.ids[0] : undefined,
            domain: single ? undefined : [["id", "in", item.ids]],
            views: single ? [[false, "form"]] : [[false, "list"], [false, "form"]],
        });
    }

    /** "Create": a new lead, ticket, task... prefilled with the contact. */
    createLinked(item) {
        return this._doAction({
            type: "ir.actions.act_window",
            res_model: item.model,
            views: [[false, "form"]],
            context: item.context,
        });
    }

    async runCardTool(tool, { phone, partner }) {
        const action = await this.orm.call("dotbd.voip.call", "run_card_tool", [tool.key, phone || ""], {
            partner_id: partner?.id || false,
        });
        if (action) {
            return this.action.doAction(action, { onClose: () => this.loadTab() });
        }
    }

    async openHistory({ phone, partner }) {
        const action = await this.orm.call("dotbd.voip.call", "action_open_history", [phone || ""], {
            partner_id: partner?.id || false,
        });
        return this._doAction(action);
    }

    closeDetail() {
        this.state.detail = null;
        this.loadTab();
    }

    callDetail() {
        const { phone, partner, activity } = this.state.detail;
        this.makeCall({
            phone_number: phone,
            partner_id: partner?.id,
            res_model: activity?.res_model,
            res_id: activity?.res_id,
            activity_id: activity?.id,
        });
    }

    _doAction(action, options = {}) {
        this.state.folded = true;
        return this.action.doAction(action, options);
    }

    openPartner(partner) {
        return this._doAction({
            type: "ir.actions.act_window",
            res_model: "res.partner",
            res_id: partner.id,
            views: [[false, "form"]],
        });
    }

    /** A number with no contact yet: open a new contact with it filled in. */
    createContact(phone) {
        return this._doAction({
            type: "ir.actions.act_window",
            res_model: "res.partner",
            views: [[false, "form"]],
            context: { default_phone: phone },
        });
    }

    emailPartner(partner) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "mail.compose.message",
            views: [[false, "form"]],
            target: "new",
            context: {
                default_composition_mode: "comment",
                default_model: "res.partner",
                default_res_ids: [partner.id],
                default_partner_ids: [partner.id],
            },
        });
    }

    async scheduleActivity(partner) {
        await this.env.services["mail.store"].scheduleActivity("res.partner", [partner.id]);
        this.loadTab();
    }

    openActivityDocument(activity) {
        return this._doAction({
            type: "ir.actions.act_window",
            res_model: activity.res_model,
            res_id: activity.res_id,
            views: [[false, "form"]],
        });
    }

    async markActivityDone(activity) {
        await this.orm.call("mail.activity", "dotbd_voip_mark_done", [[activity.id]]);
        this.notification.add(_t("Activity marked as done."), { type: "success" });
        this.closeDetail();
    }

    editActivity(activity) {
        return this.action.doAction(
            {
                type: "ir.actions.act_window",
                res_model: "mail.activity",
                res_id: activity.id,
                views: [[false, "form"]],
                target: "new",
            },
            { onClose: () => this.closeDetail() }
        );
    }

    async cancelActivity(activity) {
        await this.orm.unlink("mail.activity", [activity.id]);
        this.notification.add(_t("Activity cancelled."), { type: "info" });
        this.closeDetail();
    }

    async loadTab() {
        const { tab, search } = this.state;
        this.state.loadingList = true;
        try {
            if (tab === "recent") {
                this.state.recent = await this.orm.call("dotbd.voip.call", "get_recent_calls", [search]);
            } else if (tab === "contacts") {
                this.state.contacts = await this.orm.call(
                    "res.partner",
                    "dotbd_voip_search_contacts",
                    [search]
                );
            } else if (tab === "activities") {
                this.state.activities = await this.orm.call(
                    "mail.activity",
                    "dotbd_voip_get_call_activities",
                    []
                );
            }
        } finally {
            this.state.loadingList = false;
        }
    }

    /** @param {boolean} value @param {number} [minutes] 0 = until turned off */
    /**
     * Join or leave the support queue by dialing the PBX's feature code
     * (e.g. *45 / *46). The PBX answers, confirms and hangs up by itself.
     */
    async setInQueue(join) {
        const code = join ? this.config.queueLoginCode : this.config.queueLogoutCode;
        if (!code) {
            return;
        }
        if (this.callMethod === "desk_phone") {
            await this.orm.call("dotbd.voip.call", "desk_dial_code", [code]);
        } else if (!this.isDemo) {
            if (!this.sip) {
                await this.connect();
            }
            this.sip.invite(code, this.config.provider.pbxDomain);
        }
        this.config.inQueue = await this.orm.call("res.users", "dotbd_voip_set_in_queue", [join]);
        this.notification.add(
            join ? _t("You joined the call queue.") : _t("You left the call queue."),
            { type: join ? "success" : "info" }
        );
    }

    /** Save the device choice and apply it to the current call and ringtone. */
    async saveDevices(choice) {
        this.devices.save(choice);
        for (const audio of this.sip?.audioElements || []) {
            await this.devices.applyOutput(audio);
        }
        if (choice.ringtone !== undefined && this.ringtone.context?.setSinkId) {
            this.ringtone.context.setSinkId(choice.ringtone || "").catch(() => {});
        }
    }

    async setDnd(value, minutes = 0) {
        Object.assign(this.config, await this.orm.call("res.users", "dotbd_voip_set_dnd", [value, minutes]));
    }

    // ------------------------------------------------------------------
    // Outgoing calls
    // ------------------------------------------------------------------

    /**
     * Entry point for every "call this number" action in the interface.
     *
     * @param {Object} data
     * @param {string} data.phone_number
     * @param {number} [data.partner_id]
     * @param {string} [data.res_model]
     * @param {number} [data.res_id]
     * @param {number} [data.activity_id]
     */
    async makeCall(data) {
        await this.ready;
        const number = cleanNumber(data.phone_number);
        if (!number) {
            this.notification.add(_t("There is no number to call."), { type: "warning" });
            return;
        }
        if (!this.config || this.callMethod === "tel") {
            browser.location.assign(`tel:${number}`);
            return;
        }
        if (this.forceMobile || isMobileOS()) {
            const method = await this._mobileMethod(number);
            if (method === "cancel") {
                return;
            }
            if (method === "phone") {
                browser.location.assign(`tel:${number}`);
                return;
            }
        }
        if (this.state.session && this.state.session.status !== "ended") {
            this.notification.add(_t("Finish the current call first."), { type: "warning" });
            this.show();
            return;
        }
        const kwargs = {
            partner_id: data.partner_id || false,
            res_model: data.res_model || false,
            res_id: data.res_id || false,
            activity_id: data.activity_id || false,
        };
        if (this.callMethod === "desk_phone") {
            return this._deskDial(number, kwargs, data);
        }
        if (!this.canUseSoftphone) {
            this.notification.add(
                _t("The softphone is not set up. Fill in the VoIP tab of your preferences."),
                { type: "warning" }
            );
            return;
        }
        const externalNumber = cleanNumber(this.config.externalNumber);
        if (this.callMethod === "external" && !externalNumber) {
            this.notification.add(
                _t("Enter the phone to ring first in Preferences > VoIP."),
                { type: "warning" }
            );
            return;
        }
        const call = await this.orm.call("dotbd.voip.call", "create_and_format", [number], {
            ...kwargs,
            direction: "outgoing",
            source: this.isDemo ? "demo" : "softphone",
        });
        this._openSession(call, "calling", { activityId: data.activity_id });
        if (this.callMethod === "external") {
            // The PBX rings the user's own phone; once answered it is
            // transferred to the number they wanted (see _answered).
            this.state.session.externalNumber = externalNumber;
        }
        this.ringtone.play("ringback");
        if (this.isDemo) {
            this.state.session.demoTimer = browser.setTimeout(() => this._answered(), DEMO_ANSWER_DELAY);
            return;
        }
        if (!this.sip) {
            await this.connect();
        }
        try {
            // markRaw: SIP.js objects must stay out of OWL's reactive proxies,
            // or the session events (compared by identity) never match.
            this.state.session.sip = markRaw(this.sip.invite(
                this.state.session.externalNumber || number,
                this.config.provider.pbxDomain
            ));
        } catch (error) {
            this.ringtone.stop();
            await this._closeCall("action_abort");
            this.notification.add(error.message, { type: "danger" });
        }
    }

    /** "voip" or "phone": the user's setting, a remembered answer, or ask. */
    async _mobileMethod(number) {
        const setting = this.config.mobileMethod || "ask";
        if (setting !== "ask") {
            return setting;
        }
        const key = "dotbd_voip.mobile_method";
        try {
            const remembered = browser.localStorage.getItem(key);
            if (remembered) {
                return remembered;
            }
        } catch {
            // Storage blocked: ask every time.
        }
        return new Promise((resolve) => {
            let chosen = null;
            this.dialog.add(
                DotbdVoipCallMethodDialog,
                {
                    number,
                    onChoose: (method, remember) => {
                        chosen = method;
                        if (remember) {
                            try {
                                browser.localStorage.setItem(key, method);
                            } catch {
                                // Not remembered.
                            }
                        }
                        resolve(method);
                    },
                },
                { onClose: () => chosen || resolve("cancel") }
            );
        });
    }

    async _deskDial(number, kwargs, data) {
        // A server-side UserError (phone unreachable, wrong password) is shown
        // by the RPC error handler.
        const result = await this.orm.call("dotbd.voip.call", "desk_dial", [number], kwargs);
        if (result.browser_url) {
            // Dial from the desk PC: the phone answers without CORS headers,
            // so fire and forget.
            fetch(result.browser_url, { mode: "no-cors", credentials: "omit" }).catch(() => {
                this.notification.add(_t("The browser could not reach your desk phone."), {
                    type: "danger",
                });
            });
        }
        if (this.hasSoftphoneUi) {
            this._openSession(result.call, "calling", { desk: true, activityId: data.activity_id });
        }
        this.notification.add(_t("Pick up your desk phone: it is dialing %s.", number), {
            type: "info",
        });
    }

    _openSession(call, status, { desk = false, activityId = false, sip = null } = {}) {
        this.state.session = {
            call,
            status,
            desk,
            sip,
            activityId,
            muted: false,
            held: false,
            startedAt: null,
            showKeypad: false,
            transferring: false,
            recording: false,
            transcribing: false,
            liveTranscript: "",
            aiAssistant: false,
            aiAssistantStarting: false,
            note: "",
        };
        this.state.open = true;
        this.state.folded = false;
    }

    // ------------------------------------------------------------------
    // Incoming calls
    // ------------------------------------------------------------------

    async _onSipInvite(invitation) {
        if (this.isDnd || (this.state.session && this.state.session.status !== "ended")) {
            this.sip.reject(invitation);
            return;
        }
        const identity = invitation.remoteIdentity;
        const number = identity?.uri?.user || "";
        const call = await this.orm.call("dotbd.voip.call", "create_and_format", [number], {
            direction: "incoming",
        });
        this.sip.watchInvitation(invitation);
        this._openSession(call, "incoming", { sip: markRaw(invitation) });
        this.ringtone.play("ringing");
        this._notifyDesktop(call);
    }

    _notifyDesktop(call) {
        if (!browser.Notification || browser.Notification.permission !== "granted" || !document.hidden) {
            return;
        }
        const who = call.partner?.name || call.phone_number;
        new browser.Notification(_t("Incoming call"), { body: who, tag: `dotbd_voip_${call.id}` });
    }

    async accept() {
        const session = this.state.session;
        if (!session) {
            return;
        }
        this.ringtone.stop();
        if (session.desk) {
            await this.orm.call("dotbd.voip.call", "desk_operation", ["acceptcall"]);
            return;
        }
        if (this.isDemo || !session.sip) {
            this._answered();
            return;
        }
        await this.sip.accept(session.sip);
    }

    async reject() {
        const session = this.state.session;
        if (!session) {
            return;
        }
        this.ringtone.stop();
        if (session.desk) {
            await this.orm.call("dotbd.voip.call", "desk_operation", ["rejectcall"]);
            return;
        }
        if (session.sip) {
            this.sip.reject(session.sip);
        }
        await this._closeCall("action_reject");
    }

    // ------------------------------------------------------------------
    // During the call
    // ------------------------------------------------------------------

    async _answered() {
        const session = this.state.session;
        if (!session || session.status === "ongoing") {
            return;
        }
        this.ringtone.stop();
        const [call] = await this.orm.call("dotbd.voip.call", "action_start", [[session.call.id]]);
        session.call = call;
        session.status = "ongoing";
        session.startedAt = Date.now();
        if (session.externalNumber && session.sip) {
            // The user picked up their own phone: hand it the real call.
            await this.sip.transfer(session.sip, call.phone_number, this.config.provider.pbxDomain);
            this.notification.add(_t("Connecting your phone to %s.", call.phone_number), {
                type: "success",
            });
            return;
        }
        if (this.config.record && session.sip && !session.desk) {
            session.recording = this.sip.startRecording(session.sip);
        }
    }

    /** Start or stop recording by hand ("users decide" policy). */
    async toggleRecording() {
        const session = this.state.session;
        if (!session || session.status !== "ongoing" || session.desk) {
            return;
        }
        if (this.config.recordPolicy === "always") {
            return;
        }
        if (session.recording) {
            session.recording = false;
            const blob = await this.sip?.stopRecording();
            if (blob) {
                this._uploadRecording(session.call.id, blob);
            }
            return;
        }
        if (this.isDemo || !session.sip) {
            session.recording = true; // Nothing to capture in demo mode.
            return;
        }
        session.recording = this.sip.startRecording(session.sip);
    }

    async toggleLiveTranscription() {
        const session = this.state.session;
        if (!session || session.status !== "ongoing" || session.desk) {
            return;
        }
        if (!this.config?.transcription) {
            this.notification.add(_t("Live transcription is disabled by your administrator."), { type: "warning" });
            return;
        }
        if (session.transcribing) {
            session.transcribing = false;
            await this.sip?.stopLiveTranscription();
            return;
        }
        if (this.isDemo || !session.sip) {
            this.notification.add(_t("Live transcription needs an active browser phone call."), { type: "warning" });
            return;
        }
        session.liveTranscript = "";
        session.transcribing = this.sip.startLiveTranscription(
            session.sip,
            (segment) => this._uploadLiveTranscription(session, segment)
        );
        if (!session.transcribing) {
            this.notification.add(_t("This browser could not capture audio for live transcription."), { type: "danger" });
        }
    }

    async toggleLiveAiAssistant() {
        const session = this.state.session;
        if (!session || session.status !== "ongoing" || session.desk || !session.sip) return;
        if (session.aiAssistant) {
            await this.sip?.stopGeminiLiveAssistant();
            session.aiAssistant = false;
            this.notification.add(_t("Gemini voice assistant stopped. You can speak to the customer now."), {
                type: "info",
            });
            return;
        }
        if (!this.config?.liveAiAssistant) {
            this.notification.add(_t("Gemini Live AI assistance is disabled or not configured by your administrator."), {
                type: "warning",
            });
            return;
        }
        if (session.aiAssistantStarting) return;
        session.aiAssistantStarting = true;
        if (session.transcribing) {
            session.transcribing = false;
            await this.sip?.stopLiveTranscription();
        }
        try {
            const settings = await this.orm.call(
                "dotbd.voip.call", "action_create_gemini_live_session", [[session.call.id]]
            );
            if (settings.paused) {
                this.notification.add(_t("AI assistance paused because the Gemini quota was exhausted. Administrators were notified."), {
                    type: "warning", sticky: true,
                });
                return;
            }
            const started = await this.sip?.startGeminiLiveAssistant(
                session.sip, settings.token, settings.model, settings.config,
                settings.transcriptionEnabled ? async (turns) => {
                    try {
                        await this.orm.call(
                            "dotbd.voip.call", "action_append_live_ai_transcript", [[session.call.id], turns]
                        );
                    } catch {
                        this.notification.add(_t("The AI conversation transcript could not be saved."), {
                            type: "danger",
                        });
                    }
                } : null,
                () => { session.aiAssistant = false; },
                (name, args) => this.orm.call(
                    "dotbd.voip.call", "action_live_ai_tool", [[session.call.id], name, args]
                ),
                (usage) => this.orm.call(
                    "dotbd.voip.call", "action_record_live_ai_usage", [[session.call.id], usage]
                )
            );
            if (!started) throw new Error(_t("This browser call has no audio track for Gemini Live."));
            session.aiAssistant = true;
            this.notification.add(_t("Gemini is now speaking directly with the customer. Turn it off before speaking yourself."), {
                type: "success",
            });
        } catch (error) {
            session.aiAssistant = false;
            this.notification.add(error?.message || _t("Gemini Live could not start for this call."), {
                type: "danger", sticky: true,
            });
        } finally {
            session.aiAssistantStarting = false;
        }
    }

    async getTags() {
        this.tags ||= await this.orm.call("dotbd.voip.call", "get_tags", []);
        return this.tags;
    }

    async getLogTargets(callId) {
        return this.orm.call("dotbd.voip.call", "get_log_targets", [callId]);
    }

    async logOn(callId, target) {
        await this.orm.call("dotbd.voip.call", "action_log_on", [[callId], target.model, target.id]);
        this.notification.add(_t("Call logged on %s.", target.name), { type: "success" });
    }

    async hangup() {
        const session = this.state.session;
        if (!session) {
            return;
        }
        if (session.consult) {
            await this.cancelConsult({ resume: false });
        }
        if (session.conference) {
            await this.removeFromConference();
        }
        this.ringtone.stop();
        browser.clearTimeout(session.demoTimer);
        if (session.desk) {
            // Action URL notifications can be unavailable (for example, the
            // phone and Odoo are on separate networks). The local session may
            // therefore still say "calling" after the PBX has answered. Always
            // ask the phone to end its active call; only close the Odoo record
            // after the phone accepted the command, so a failed request can be
            // retried instead of leaving an active call behind the UI.
            await this.orm.call("dotbd.voip.call", "desk_operation", ["endcall", session.call.id]);
            await this._closeCall("action_end");
            return;
        }
        if (session.sip) {
            try {
                await this.sip.hangup(session.sip);
            } catch {
                // Already gone on the PBX side.
            }
        }
        await this._closeCall("action_end");
    }

    toggleMute() {
        const session = this.state.session;
        if (!session || session.desk) {
            return;
        }
        session.muted = !session.muted;
        if (session.sip) {
            this.sip.setMuted(session.sip, session.muted);
        }
    }

    async toggleHold() {
        const session = this.state.session;
        if (!session) {
            return;
        }
        if (session.desk) {
            await this.orm.call("dotbd.voip.call", "desk_operation", ["holdcall"]);
            session.held = !session.held;
            return;
        }
        const hold = !session.held;
        if (session.sip) {
            await this.sip.setHold(session.sip, hold);
        }
        session.held = hold;
    }

    sendDtmf(tone) {
        const session = this.state.session;
        if (session?.sip && session.status === "ongoing") {
            this.sip.sendDtmf(session.sip, tone);
        }
    }

    /**
     * Transfer the ongoing call (Odoo 19's three options).
     * - direct: the caller is sent to `number` at once;
     * - ask: the caller waits on hold while the user talks to `number`
     *   first, then completes or cancels (see completeTransfer);
     * - if the consulted party does not answer, the call comes back to the
     *   user (cancelConsult with noAnswer).
     */
    async transfer(number, { ask = false } = {}) {
        const session = this.state.session;
        let target = cleanNumber(number);
        if (!session || session.status !== "ongoing" || !target || session.consult) {
            return;
        }
        try {
            target = await this.orm.call("res.users", "dotbd_voip_prepare_transfer", [target]);
        } catch (error) {
            this.notification.add(error.message || _t("This transfer is not allowed."), { type: "danger" });
            return;
        }
        if (!ask) {
            if (session.sip) {
                await this.sip.transfer(session.sip, target, this.config.provider.pbxDomain);
            }
            this.notification.add(_t("Call transferred."), { type: "success" });
            session.transferring = false;
            await this._closeCall("action_end");
            return;
        }
        await this._startConsult(target, "transfer", true);
    }

    /** Conference: ring a second person while the caller waits on hold. */
    async addCall(number) {
        const session = this.state.session;
        let target = cleanNumber(number);
        if (!session || session.status !== "ongoing" || !target || session.consult || session.conference) {
            return;
        }
        try {
            target = await this.orm.call("res.users", "dotbd_voip_prepare_transfer", [target]);
        } catch (error) {
            this.notification.add(error.message || _t("This call is not allowed."), { type: "danger" });
            return;
        }
        await this._startConsult(target, "conference");
    }

    /** Both people are on the line: join them in one conversation. */
    async mergeConference() {
        const session = this.state.session;
        const consult = session?.consult;
        if (!consult || consult.status !== "ongoing" || consult.purpose !== "conference") {
            return;
        }
        browser.clearTimeout(session.consultTimer);
        session.consult = null;
        session.conference = { number: consult.number, sip: consult.sip && markRaw(toRaw(consult.sip)) };
        if (session.held) {
            await this.toggleHold();
        }
        if (session.sip && consult.sip) {
            this.sip.startConference(session.sip, consult.sip);
        }
    }

    /** Drop the added person; the first caller stays on the line. */
    async removeFromConference({ notify = false } = {}) {
        const session = this.state.session;
        const conference = session?.conference;
        if (!conference) {
            return;
        }
        session.conference = null;
        this.sip?.stopConference();
        if (conference.sip) {
            try {
                await this.sip.hangup(conference.sip);
            } catch {
                // Already gone.
            }
        }
        if (notify) {
            this.notification.add(_t("%s left the call.", conference.number), { type: "info" });
        }
    }

    async _startConsult(target, purpose, targetPrepared = false) {
        const session = this.state.session;
        if (purpose === "transfer" && !targetPrepared) {
            try {
                target = await this.orm.call("res.users", "dotbd_voip_prepare_transfer", [target]);
            } catch (error) {
                this.notification.add(error.message || _t("This transfer is not allowed."), { type: "danger" });
                return;
            }
        }
        if (!session.held) {
            await this.toggleHold();
        }
        session.transferring = false;
        session.consult = { number: target, status: "calling", sip: null, purpose };
        session.consultTimer = browser.setTimeout(
            () => session.consult?.status !== "ongoing" && this.cancelConsult({ noAnswer: true }),
            CONSULT_NO_ANSWER_DELAY
        );
        if (this.isDemo) {
            session.consultDemoTimer = browser.setTimeout(() => {
                if (session.consult) {
                    session.consult.status = "ongoing";
                    browser.clearTimeout(session.consultTimer);
                }
            }, DEMO_ANSWER_DELAY);
            return;
        }
        try {
            session.consult.sip = markRaw(this.sip.invite(target, this.config.provider.pbxDomain));
        } catch (error) {
            this.notification.add(error.message, { type: "danger" });
            await this.cancelConsult();
        }
    }

    /** Ask-first transfer: connect the caller to the consulted person. */
    async completeTransfer() {
        const session = this.state.session;
        const consult = session?.consult;
        if (!consult || consult.status !== "ongoing") {
            return;
        }
        consult.completing = true;
        browser.clearTimeout(session.consultTimer);
        if (session.sip && consult.sip) {
            await this.sip.attendedTransfer(session.sip, consult.sip);
        }
        this.notification.add(_t("Call transferred to %s.", consult.number), { type: "success" });
        session.consult = null;
        await this._closeCall("action_end");
    }

    /** Drop the consultation and take the caller off hold. */
    async cancelConsult({ noAnswer = false, resume = true } = {}) {
        const session = this.state.session;
        const consult = session?.consult;
        if (!consult || consult.completing) {
            return;
        }
        browser.clearTimeout(session.consultTimer);
        browser.clearTimeout(session.consultDemoTimer);
        session.consult = null;
        if (consult.sip) {
            try {
                await this.sip.hangup(consult.sip);
            } catch {
                // Already gone.
            }
        }
        if (resume && session.status === "ongoing" && session.held) {
            await this.toggleHold();
        }
        if (noAnswer) {
            this.notification.add(
                _t("%s did not answer: you are back with the caller.", consult.number),
                { type: "warning" }
            );
        }
    }

    // ------------------------------------------------------------------
    // End of call
    // ------------------------------------------------------------------

    async _closeCall(method) {
        const session = this.state.session;
        if (!session || session.status === "ended") {
            return;
        }
        session.status = "ended";
        this.finishedCallIds.add(session.call.id);
        if (session.aiAssistant) {
            session.aiAssistant = false;
            await this.sip?.stopGeminiLiveAssistant();
        }
        if (session.transcribing) {
            session.transcribing = false;
            this.sip?.stopLiveTranscription();
        }
        const [call] = await this.orm.call("dotbd.voip.call", method, [[session.call.id]]);
        session.call = call;
        if (session.recording) {
            session.recording = false;
            const blob = await this.sip?.stopRecording();
            if (blob) {
                this._uploadRecording(call.id, blob);
            }
        }
        if (call.state === "missed") {
            this.state.missedCalls += 1;
        }
    }

    async _uploadRecording(callId, blob) {
        const body = new FormData();
        body.append("recording", blob, `call-${callId}.webm`);
        body.append("csrf_token", odoo.csrf_token);
        try {
            await fetch(`/dotbd_voip/recording/${callId}`, { method: "POST", body });
        } catch {
            this.notification.add(_t("The call recording could not be saved."), { type: "danger" });
        }
    }

    async _uploadLiveTranscription(session, blob) {
        const body = new FormData();
        body.append("audio_segment", blob, "live-call.webm");
        body.append("csrf_token", odoo.csrf_token);
        try {
            const response = await fetch(`/dotbd_voip/live_transcription/${session.call.id}`, {
                method: "POST", body,
            });
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}`);
            }
            const result = await response.json();
            if (result.paused) {
                session.transcribing = false;
                this.sip?.stopLiveTranscription();
                this.notification.add(_t("AI transcription paused because the provider quota was exhausted. Administrators were notified."), {
                    type: "warning", sticky: true,
                });
            } else if (result.text) {
                session.liveTranscript = [session.liveTranscript, result.text].filter(Boolean).join(" ");
            }
        } catch (error) {
            if (session.transcribing) {
                session.transcribing = false;
                this.sip?.stopLiveTranscription();
                this.notification.add(_t("Live transcription stopped because an audio segment could not be sent."), {
                    type: "danger",
                });
            }
        }
    }

    async saveSummary({ note, markDone, tagIds = [] }) {
        const session = this.state.session;
        if (!session) {
            return;
        }
        if (note || tagIds.length) {
            await this.orm.write("dotbd.voip.call", [session.call.id], {
                note: note || false,
                tag_ids: [[6, 0, tagIds]],
            });
        }
        if (markDone && session.activityId) {
            await this.orm.call("mail.activity", "dotbd_voip_mark_done", [[session.activityId]], {
                feedback: note || false,
            });
        }
        this.dismissSummary();
    }

    /** Leave the call summary; the finished call is on top of Recent. */
    dismissSummary() {
        this.state.session = null;
        this.state.tab = "recent";
        this.state.search = "";
        this.loadTab();
    }

    /** Open the caller's contact (or the record the call came from). */
    async openRecord(call) {
        const action = await this.orm.call("dotbd.voip.call", "action_open_record", [[call.id]]);
        this.state.folded = true;
        return this.action.doAction(action);
    }

    // ------------------------------------------------------------------
    // SIP and bus events
    // ------------------------------------------------------------------

    _onSipSessionState(sipSession, state, detail) {
        const session = this.state.session;
        if (session?.consult && toRaw(session.consult.sip) === sipSession) {
            this._onConsultState(state);
            return;
        }
        if (session?.conference && toRaw(session.conference.sip) === sipSession) {
            if (["terminated", "failed", "rejected"].includes(state)) {
                this.removeFromConference({ notify: true });
            }
            return;
        }
        if (!session || toRaw(session.sip) !== sipSession) {
            return;
        }
        if (state === "ringing") {
            session.status = session.status === "calling" ? "ringing" : session.status;
        } else if (state === "established") {
            this._answered();
        } else if (state === "rejected" || state === "failed") {
            this.ringtone.stop();
            this._closeCall(session.call.direction === "incoming" ? "action_miss" : "action_abort");
            if (detail && detail !== 487) {
                this.notification.add(_t("The call failed (%s).", detail), { type: "warning" });
            }
        } else if (state === "terminated") {
            this.ringtone.stop();
            this._closeCall(session.status === "incoming" ? "action_miss" : "action_end");
        }
    }

    _onConsultState(state) {
        const session = this.state.session;
        const consult = session.consult;
        if (state === "ringing") {
            consult.status = "ringing";
        } else if (state === "established") {
            consult.status = "ongoing";
            browser.clearTimeout(session.consultTimer);
        } else if (["rejected", "failed", "terminated"].includes(state)) {
            this.cancelConsult({ noAnswer: consult.status !== "ongoing" });
        }
    }

    /** Desk-phone events relayed by the server (Action URLs). */
    _onBusCall({ kind, call }) {
        const session = this.state.session;
        const same = session && session.call.id === call.id;
        if (this.finishedCallIds.has(call.id) && !["ended", "missed"].includes(kind)) {
            return;
        }
        if (kind === "incoming") {
            if (!this.hasSoftphoneUi) {
                this._notifyIncomingDesk(call);
                return;
            }
            if (!session || session.status === "ended") {
                this._openSession(call, "incoming", { desk: true });
                this._notifyDesktop(call);
            }
            return;
        }
        if (kind === "outgoing") {
            if (this.hasSoftphoneUi && (!session || session.status === "ended")) {
                this._openSession(call, "calling", { desk: true });
            } else if (same) {
                session.call = call;
            }
            return;
        }
        if (!same) {
            if (kind === "missed") {
                this.state.missedCalls += 1;
            }
            return;
        }
        session.call = call;
        if (kind === "answered") {
            session.status = "ongoing";
            session.startedAt = Date.now();
        } else if (["ended", "missed"].includes(kind)) {
            session.status = "ended";
            this.finishedCallIds.add(call.id);
            if (kind === "missed") {
                this.state.missedCalls += 1;
            }
        }
    }

    /** Without the softphone window (Enterprise bridge): a sticky toast. */
    _notifyIncomingDesk(call) {
        const who = call.partner?.name || call.phone_number;
        const close = this.notification.add(
            call.partner?.company_name ? `${who} (${call.partner.company_name})` : who,
            {
                title: _t("Incoming call on your desk phone"),
                type: "info",
                sticky: true,
                buttons: [
                    {
                        name: call.partner ? _t("Open contact") : _t("Create contact"),
                        primary: true,
                        onClick: async () => {
                            close();
                            const action = await this.orm.call("dotbd.voip.call", "action_open_record", [
                                [call.id],
                            ]);
                            this.action.doAction(action);
                        },
                    },
                ],
            }
        );
    }
}

export const dotbdVoipService = {
    dependencies: ["orm", "notification", "action", "bus_service", "multi_tab", "dialog"],
    start(env, services) {
        return new DotbdVoip(env, services);
    },
};

registry.category("services").add("dotbd_voip", dotbdVoipService);
