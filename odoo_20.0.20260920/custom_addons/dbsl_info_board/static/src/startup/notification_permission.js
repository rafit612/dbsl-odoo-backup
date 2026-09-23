/** @odoo-module **/
import { Component, onMounted, xml } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";

const LOCAL_KEY = "dbsl_notif_prompt";
const ASK_AGAIN_AFTER = 7 * 24 * 60 * 60 * 1000;   // a week

/**
 * Asks for browser notification permission, so notices and Discuss messages
 * can reach the user when Odoo is not the active tab.
 *
 * Declining is a normal answer and is never nagged: we wait a full week
 * before raising it again, and a grant is final.
 *
 * One limit worth knowing: "declined" has two different meanings.
 *   - Dismissed (closed the prompt, pressed Esc): the browser leaves the
 *     permission at "default", so asking again after a week genuinely works.
 *   - Blocked (clicked Block): the browser sets "denied" and from then on
 *     refuses to show its prompt at all -- requestPermission() resolves
 *     straight to "denied" with no UI. No amount of retrying changes that;
 *     only the user, through the site settings in their browser, can undo it.
 * So the weekly retry applies to the first case, and the second is recorded
 * and left alone rather than re-asked into a void.
 */
export class NotificationPermission extends Component {
    static template = xml``;
    static props = {};

    setup() {
        onMounted(() => this.maybeAsk());
    }

    async maybeAsk() {
        if (user.isPublic || !("Notification" in window)) {
            return;
        }

        const permission = window.Notification.permission;

        // Already settled by the browser: keep the server in step so an admin
        // can see who is reachable, then stop. A hard "denied" cannot be
        // re-prompted, so there is nothing to come back for.
        if (permission === "granted" || permission === "denied") {
            this.remember(permission);
            return;
        }

        // permission === "default": the browser would show the prompt.
        // Permission is per browser, so "when did we last ask" is tracked per
        // browser too; the server copy is for reporting, not gating.
        if (!this.mayAskNow()) {
            return;
        }

        // Chrome requires a user gesture in some configurations; if the
        // call is rejected we simply treat it as "not now" and record
        // nothing, so a later visit may ask again.
        let result;
        try {
            result = await window.Notification.requestPermission();
        } catch (error) {
            console.debug("Notification permission not requestable here:", error);
            return;
        }
        this.remember(result === "granted" ? "granted" : "denied");
    }

    /** Never asked here, or the last ask was more than a week ago. */
    mayAskNow() {
        let raw;
        try {
            raw = window.localStorage.getItem(LOCAL_KEY);
        } catch {
            // Private windows and blocked site data both throw here; without
            // storage we cannot pace ourselves, so ask at most this once.
            return true;
        }
        if (!raw) {
            return true;
        }
        let asked;
        try {
            asked = JSON.parse(raw);
        } catch {
            asked = null;
        }
        if (!asked || typeof asked.at !== "number") {
            // Written by the earlier build, which stored a bare state string
            // and never came back. Start the week from now rather than
            // re-asking everyone the moment they load this version.
            this.write({ state: raw || "denied", at: Date.now() });
            return false;
        }
        if (asked.state === "granted") {
            return false;
        }
        return Date.now() - asked.at >= ASK_AGAIN_AFTER;
    }

    write(value) {
        try {
            window.localStorage.setItem(LOCAL_KEY, JSON.stringify(value));
        } catch {
            // Non-fatal: the server copy is the reporting one.
        }
    }

    remember(state) {
        this.write({ state, at: Date.now() });
        rpc("/web/dataset/call_kw", {
            model: "res.users",
            method: "set_notification_prompt_state",
            args: [state],
            kwargs: {},
        }).catch((error) => console.debug("Could not store notification state:", error));
    }
}

registry.category("main_components").add("dbsl_info_board.NotificationPermission", {
    Component: NotificationPermission,
    props: {},
});
