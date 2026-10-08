import { Component, onWillStart, proxy, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";

import { isDndActive, softphoneUi } from "../core/voip_service";
import { DotbdVoipCallView, formatDuration, initials } from "./call_view";
import { DotbdVoipContactCard } from "./contact_card";
import { DotbdVoipKeypad } from "./keypad";

export class DotbdVoipSoftphone extends Component {
    static template = "dotbd_voip.Softphone";
    static components = { DotbdVoipCallView, DotbdVoipContactCard, DotbdVoipKeypad };
    props = useProps({});

    setup() {
        this.voip = useService("dotbd_voip");
        this.state = proxy(this.voip.state);
        this.onSearch = useDebounced(() => this.voip.loadTab(), 300);
        this.tabs = [
            { id: "recent", label: _t("Recent"), icon: "history" },
            { id: "contacts", label: _t("Contacts"), icon: "contact_page" },
            { id: "activities", label: _t("Next Activities"), icon: "event_available" },
            { id: "keypad", label: _t("Keypad"), icon: "grid_view" },
        ];
        this.initials = initials;
        this.labels = { joinQueue: _t("Join the call queue"), leaveQueue: _t("Leave the call queue") };
        this.ui = proxy({
            dndMenu: false, deviceMenu: false, t9Results: [],
            micPermission: "unknown", devices: { inputs: [], outputs: [], canChooseOutput: false },
        });
        onWillStart(async () => {
            this.ui.micPermission = await this.voip.devices.microphonePermission();
        });
        this.searchT9 = useDebounced(async (value) => {
            this.ui.t9Results = value.replace(/\D/g, "").length >= 2
                ? await this.voip.orm.call("res.partner", "dotbd_voip_search_contacts", [value], {
                      limit: 5,
                      t9: true,
                  })
                : [];
        }, 250);
        this.dndDurations = [
            { minutes: 30, label: _t("Do Not Disturb for 30 minutes") },
            { minutes: 60, label: _t("Do Not Disturb for 1 hour") },
            { minutes: 240, label: _t("Do Not Disturb for 4 hours") },
            { minutes: 480, label: _t("Do Not Disturb for 8 hours") },
            { minutes: 0, label: _t("Do Not Disturb until I turn it off") },
        ];
    }

    async toggleDevices() {
        this.ui.deviceMenu = !this.ui.deviceMenu;
        this.ui.dndMenu = false;
        if (this.ui.deviceMenu) {
            this.ui.micPermission = await this.voip.devices.microphonePermission();
            let devices = await this.voip.devices.list();
            // Browsers hide device names until the page has used the
            // microphone once; open it briefly so the lists are readable.
            if (this.ui.micPermission === "granted" && devices.inputs.every((d) => !d.label)) {
                await this.voip.devices.requestMicrophone();
                devices = await this.voip.devices.list();
            }
            this.ui.devices = devices;
        }
    }

    async allowMicrophone() {
        this.ui.micPermission = await this.voip.devices.requestMicrophone();
        // Device names are only visible once the microphone is allowed.
        this.ui.devices = await this.voip.devices.list();
    }

    saveDevice(kind, deviceId) {
        this.voip.saveDevices({ [kind]: deviceId });
    }

    async setDnd(value, minutes = 0) {
        this.ui.dndMenu = false;
        await this.voip.setDnd(value, minutes);
    }

    get registrationBadge() {
        const map = {
            demo: { cls: "text-bg-info", text: _t("Demo") },
            registered: { cls: "text-bg-success", text: _t("Online") },
            // Another Odoo tab holds the registration and takes incoming calls.
            standby: { cls: "text-bg-success", text: _t("Ready") },
            connecting: { cls: "text-bg-warning", text: _t("Connecting") },
            unregistered: { cls: "text-bg-secondary", text: _t("Offline") },
            error: { cls: "text-bg-danger", text: _t("Error") },
        };
        if (this.voip.callMethod === "desk_phone") {
            return { cls: "text-bg-primary", text: _t("Desk phone") };
        }
        return map[this.state.registration] || null;
    }

    /** Read through this component's state so the bell re-renders. */
    get isDnd() {
        return isDndActive(this.state.config);
    }

    get dndTitle() {
        const until = this.state.config?.dndUntil;
        if (!this.isDnd) {
            return _t("Available");
        }
        if (!until) {
            return _t("Do Not Disturb until you turn it off");
        }
        const time = luxon.DateTime.fromSQL(until, { zone: "utc" }).toLocal();
        return _t("Do Not Disturb until %s", time.toLocaleString(luxon.DateTime.TIME_SIMPLE));
    }

    get setupHint() {
        const config = this.state.config;
        if (!config) {
            return "";
        }
        if (this.voip.callMethod === "desk_phone" && !config.deskPhone) {
            return _t("No desk phone is assigned to you yet. Ask your VoIP administrator.");
        }
        if (this.voip.callMethod === "softphone" && !this.voip.canUseSoftphone) {
            return _t(
                "Enter your SIP extension and password in Preferences > VoIP to start calling."
            );
        }
        if (this.state.registration === "error") {
            return _t("Cannot register to the PBX: %s", this.state.registrationError);
        }
        return "";
    }

    onSearchInput(ev) {
        this.state.search = ev.target.value;
        this.onSearch();
    }

    callNumber(number) {
        this.voip.makeCall({ phone_number: number });
    }

    callRecent(call) {
        this.voip.makeCall({ phone_number: call.phone_number, partner_id: call.partner?.id });
    }

    callContact(contact) {
        this.voip.makeCall({ phone_number: contact.phone, partner_id: contact.id });
    }

    callActivity(activity) {
        this.voip.makeCall({
            phone_number: activity.phone,
            partner_id: activity.partner_id,
            res_model: activity.res_model,
            res_id: activity.res_id,
            activity_id: activity.id,
        });
    }

    showCall(call) {
        this.voip.openDetail({ phone: call.phone_number, partner: call.partner, call });
    }

    showContact(contact) {
        this.voip.openDetail({ phone: contact.phone, partner: contact });
    }

    showActivity(activity) {
        const partner = activity.partner_id && { id: activity.partner_id, name: activity.partner_name };
        this.voip.openDetail({ phone: activity.phone, partner, activity });
    }

    callIcon(call) {
        if (call.state === "missed") {
            return { icon: "south_west", cls: "text-danger" };
        }
        return call.direction === "incoming"
            ? { icon: "south_west", cls: "text-success" }
            : { icon: "north_east", cls: "text-info" };
    }

    callTime(call) {
        const date = luxon.DateTime.fromSQL(call.create_date, { zone: "utc" }).toLocal();
        return date.hasSame(luxon.DateTime.now(), "day")
            ? date.toLocaleString(luxon.DateTime.TIME_SIMPLE)
            : date.toLocaleString({ month: "short", day: "numeric" });
    }

    callDuration(call) {
        return call.duration ? formatDuration(call.duration * 60) : "";
    }
}

softphoneUi.enabled = true;
registry.category("main_components").add("dotbd_voip.Softphone", { Component: DotbdVoipSoftphone });
