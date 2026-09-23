/** @odoo-module **/
import { Component } from "@odoo/owl";
import { user } from "@web/core/user";

export class WidgetClock extends Component {
    static template = "dbsl_info_board.WidgetClock";
    static props = {
        calendars: { type: Object, optional: true },
        settings: { type: Object, optional: true },
    };

    setup() {
        this.getDateTime();
        this._interval = setInterval(() => {
            this.getDateTime();
            this.render();
        }, 1000);
    }

    getDateTime() {
        const lang = user.context.lang ? user.context.lang.replace("_", "-") : "en-US";
        this.currentTime = new Date().toLocaleTimeString();
        try {
            this.currentDate = new Date().toLocaleDateString(lang, {
                weekday: "long",
                year: "numeric",
                month: "long",
                day: "numeric",
            });
        } catch (e) {
            this.currentDate = new Date().toLocaleDateString();
        }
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

    destroy() {
        clearInterval(this._interval);
    }
}
