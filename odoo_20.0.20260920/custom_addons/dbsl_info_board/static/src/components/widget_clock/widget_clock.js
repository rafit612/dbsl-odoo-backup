/** @odoo-module **/
import { Component, onWillDestroy, proxy } from "@odoo/owl";
import { user } from "@web/core/user";

export class WidgetClock extends Component {
    static template = "dbsl_info_board.WidgetClock";
    static props = {
        calendars: { type: Object, optional: true },
        settings: { type: Object, optional: true },
    };

    setup() {
        this.state = proxy(this._read());
        // The concept shows hundredths, so tick well under a second.
        this._interval = setInterval(() => {
            Object.assign(this.state, this._read());
        }, 50);
        // Without this the timer keeps running (and re-rendering a dead
        // component) after the action is closed.
        onWillDestroy(() => clearInterval(this._interval));
    }

    get locale() {
        return user.context.lang ? user.context.lang.replace("_", "-") : "en-US";
    }

    _read() {
        const now = new Date();
        const hours24 = now.getHours();
        const hours12 = hours24 % 12 || 12;
        const pad = (n) => String(n).padStart(2, "0");
        let date;
        try {
            date = now.toLocaleDateString(this.locale, {
                weekday: "long", year: "numeric", month: "long", day: "numeric",
            });
        } catch {
            date = now.toLocaleDateString();
        }
        return {
            hours: String(hours12),
            minutes: pad(now.getMinutes()),
            seconds: pad(now.getSeconds()),
            hundredths: pad(Math.floor(now.getMilliseconds() / 10)),
            meridiem: hours24 < 12 ? "AM" : "PM",
            date,
        };
    }

    get hijriDate() {
        return this.props.calendars?.hijri?.formatted || "";
    }

    get banglaDate() {
        return this.props.calendars?.bangla?.formatted || "";
    }

    get showHijri() {
        return this.props.settings?.show_hijri_calendar && this.props.calendars?.hijri;
    }

    get showBangla() {
        return this.props.settings?.show_bangla_calendar && this.props.calendars?.bangla;
    }
}
