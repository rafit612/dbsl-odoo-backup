import { browser } from "@web/core/browser/browser";

const STORAGE_KEY = "dotbd_voip.devices";

/** Microphone, speaker and ringtone devices, remembered per browser. */
export class DeviceSettings {
    constructor() {
        this.choice = { input: "", output: "", ringtone: "" };
        try {
            Object.assign(this.choice, JSON.parse(browser.localStorage.getItem(STORAGE_KEY) || "{}"));
        } catch {
            // Private window or blocked storage: keep the defaults.
        }
    }

    save(choice) {
        Object.assign(this.choice, choice);
        try {
            browser.localStorage.setItem(STORAGE_KEY, JSON.stringify(this.choice));
        } catch {
            // Not remembered, still applied for this page.
        }
    }

    /** "granted" | "denied" | "prompt" | "unknown" */
    async microphonePermission() {
        try {
            const status = await navigator.permissions.query({ name: "microphone" });
            return status.state;
        } catch {
            return "unknown";
        }
    }

    /** Ask the browser for the microphone; returns the new permission. */
    async requestMicrophone() {
        try {
            const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
            stream.getTracks().forEach((track) => track.stop());
            return "granted";
        } catch {
            return "denied";
        }
    }

    async list() {
        // Plain copies: native MediaDeviceInfo getters throw "Illegal
        // invocation" once OWL wraps them in a reactive proxy.
        const devices = ((await navigator.mediaDevices?.enumerateDevices?.()) || []).map((d) => ({
            kind: d.kind,
            deviceId: d.deviceId,
            label: d.label,
        }));
        return {
            inputs: devices.filter((d) => d.kind === "audioinput"),
            outputs: devices.filter((d) => d.kind === "audiooutput"),
            // Chrome and Edge can route audio to a chosen speaker; Firefox and
            // Safari only play on the default one.
            canChooseOutput: "setSinkId" in HTMLMediaElement.prototype,
        };
    }

    audioConstraints() {
        return this.choice.input ? { deviceId: { exact: this.choice.input } } : true;
    }

    async applyOutput(element) {
        if (element && this.choice.output && element.setSinkId) {
            try {
                await element.setSinkId(this.choice.output);
            } catch {
                // Device unplugged: the default speaker plays instead.
            }
        }
    }
}
