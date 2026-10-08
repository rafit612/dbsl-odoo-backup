import { Component, onWillUnmount, proxy, useListener, useProps } from "@odoo/owl";

import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";

import { detectCountry } from "../core/countries";
import { DotbdVoipKeypad } from "./keypad";
import { useLayoutEffect } from "@web/owl2/utils";

export function formatDuration(seconds) {
    const total = Math.max(0, Math.floor(seconds));
    const h = Math.floor(total / 3600);
    const m = Math.floor((total % 3600) / 60);
    const s = total % 60;
    const pad = (n) => String(n).padStart(2, "0");
    return h ? `${h}:${pad(m)}:${pad(s)}` : `${pad(m)}:${pad(s)}`;
}

export function initials(name) {
    return (name || "?")
        .split(/\s+/)
        .filter(Boolean)
        .slice(0, 2)
        .map((word) => word[0].toUpperCase())
        .join("");
}

export class DotbdVoipCallView extends Component {
    static template = "dotbd_voip.CallView";
    static components = { DotbdVoipKeypad };
    props = useProps({});

    setup() {
        this.voip = useService("dotbd_voip");
        // Subscribe to the phone state: reading it through the service alone
        // does not re-render this component when the call changes.
        this.phone = proxy(this.voip.state);
        this.state = proxy({
            now: Date.now(), note: "", markDone: true,
            transferNumber: "", transferName: "", transferResults: [],
        });
        this.searchTransfer = useDebounced(async (value) => {
            const digits = value.replace(/\D/g, "");
            this.state.transferResults = value.trim().length >= 2
                ? await this.voip.orm.call("res.partner", "dotbd_voip_search_contacts", [value], {
                      limit: 4,
                      t9: digits.length === value.trim().length,
                  })
                : [];
        }, 250);
        this.labels = {
            mute: _t("Mute"), unmute: _t("Unmute"), hold: _t("Hold"), resume: _t("Resume"),
            record: _t("Record"), stopRecording: _t("Stop recording"), addCall: _t("Add a person to the call"),
            transcribe: _t("Start live transcription"), stopTranscription: _t("Stop live transcription"),
            liveAi: _t("Let Gemini speak with the customer"), stopLiveAi: _t("Stop the Gemini voice assistant"),
        };
        this.state.tagIds = [];
        this.state.panelMode = "transfer";
        this.state.logTarget = "";
        this.summary = proxy({ tags: [], targets: [] });
        // Load the outcome tags and the "Log on" records once the call ends.
        useLayoutEffect(
            (status, callId) => {
                if (status === "ended") {
                    this.loadSummary(callId);
                }
            },
            () => [this.session?.status, this.session?.call.id]
        );
        this.timer = browser.setInterval(() => (this.state.now = Date.now()), 1000);
        onWillUnmount(() => browser.clearInterval(this.timer));
        useListener(window, "keydown", (ev) => this.onWindowKeydown(ev));
    }

    /** Digits typed during a call are sent as keypad tones (like Enterprise 20). */
    onWindowKeydown(ev) {
        const session = this.session;
        const tone = ev.code?.match(/^(?:Digit|Numpad)([0-9])$/)?.[1] || (["*", "#"].includes(ev.key) ? ev.key : null);
        if (!tone || !session || session.status !== "ongoing" || session.desk || ev.repeat
            || ev.metaKey || ev.ctrlKey || ev.altKey) {
            return;
        }
        const target = ev.target;
        // Typing in a field (notes, or the keypad's own input, which sends
        // its digits itself) is left alone.
        if (target?.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target?.tagName)) {
            return;
        }
        ev.preventDefault();
        session.showKeypad = true;
        this.voip.sendDtmf(tone);
    }

    get session() {
        return this.phone.session;
    }

    get call() {
        return this.session.call;
    }

    get name() {
        return this.call.partner?.name || this.call.phone_number;
    }

    get initials() {
        return initials(this.call.partner?.name || "#");
    }

    get elapsed() {
        if (!this.session.startedAt) {
            return "";
        }
        return formatDuration((this.state.now - this.session.startedAt) / 1000);
    }

    get statusText() {
        const session = this.session;
        switch (session.status) {
            case "calling":
                if (session.externalNumber) {
                    return _t("Ringing your phone %s…", session.externalNumber);
                }
                return session.desk ? _t("Dialing on your desk phone…") : _t("Calling…");
            case "ringing":
                return _t("Ringing…");
            case "incoming":
                return session.desk ? _t("Incoming call on your desk phone") : _t("Incoming call");
            case "ongoing":
                return session.held ? _t("On hold · %s", this.elapsed) : this.elapsed;
            case "ended":
                return this.endedText;
        }
        return "";
    }

    get endedText() {
        const labels = {
            terminated: _t("Call ended · %s", formatDuration(this.call.duration * 60)),
            missed: _t("Missed call"),
            rejected: _t("Call rejected"),
            aborted: _t("Call cancelled"),
        };
        return labels[this.call.state] || _t("Call ended");
    }

    get canMute() {
        return !this.session.desk && this.session.status === "ongoing";
    }

    get country() {
        const config = this.voip.config;
        return config?.countries ? detectCountry(this.call.phone_number, config.countries, config.defaultCountry) : null;
    }

    get canRecord() {
        const policy = this.voip.config?.recordPolicy;
        return !this.session.desk && this.session.status === "ongoing" && policy === "user";
    }

    get canTranscribe() {
        return Boolean(this.voip.config?.transcription && !this.session.desk
            && this.session.status === "ongoing");
    }

    get canLiveAiAssistant() {
        return Boolean(this.voip.config?.liveAiAssistant && !this.session.desk
            && this.session.status === "ongoing");
    }

    async loadSummary(callId) {
        const [tags, targets] = await Promise.all([this.voip.getTags(), this.voip.getLogTargets(callId)]);
        this.summary.tags = tags;
        this.summary.targets = targets;
    }

    toggleTag(tagId) {
        const ids = this.state.tagIds;
        this.state.tagIds = ids.includes(tagId) ? ids.filter((id) => id !== tagId) : [...ids, tagId];
    }

    async logOn() {
        const target = this.summary.targets[Number(this.state.logTarget)];
        if (target) {
            await this.voip.logOn(this.call.id, target);
            this.state.logTarget = "";
        }
    }

    get canTransfer() {
        return !this.session.desk && this.session.status === "ongoing" && !this.session.consult && !this.session.conference;
    }

    get canAddCall() {
        return !this.session.desk && this.session.status === "ongoing"
            && !this.session.consult && !this.session.conference;
    }

    get myDeskPhone() {
        return this.voip.config?.deskPhone?.extension || "";
    }

    toggleAddCall() {
        const opening = !(this.session.transferring && this.state.panelMode === "conference");
        this.state.panelMode = "conference";
        this.session.transferring = opening;
        this.session.showKeypad = false;
    }

    get myPhone() {
        return this.voip.config?.externalNumber || "";
    }

    get consultText() {
        const consult = this.session.consult;
        const who = this.state.transferName || consult.number;
        return consult.status === "ongoing"
            ? _t("Talking to %s. The caller is on hold.", who)
            : _t("Calling %s…", who);
    }

    onTransferInput(value) {
        this.state.transferNumber = value;
        this.state.transferName = "";
        this.searchTransfer(value);
    }

    pickTransferContact(contact) {
        this.state.transferNumber = contact.phone;
        this.state.transferName = contact.name;
        this.state.transferResults = [];
    }

    toggleKeypad() {
        this.session.showKeypad = !this.session.showKeypad;
        this.session.transferring = false;
    }

    toggleTransfer() {
        const opening = !(this.session.transferring && this.state.panelMode === "transfer");
        this.state.panelMode = "transfer";
        this.session.transferring = opening;
        this.session.showKeypad = false;
    }

    transfer({ ask = false, number = this.state.transferNumber } = {}) {
        this.voip.transfer(number, { ask });
    }

    save() {
        this.voip.saveSummary({
            note: this.state.note, markDone: this.state.markDone, tagIds: this.state.tagIds,
        });
    }

    callBack() {
        const call = this.call;
        this.voip.dismissSummary();
        this.voip.makeCall({ phone_number: call.phone_number, partner_id: call.partner?.id });
    }
}
