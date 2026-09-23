/** @odoo-module **/
import { Component } from "@odoo/owl";

export class WidgetLunch extends Component {
    static template = "dbsl_info_board.WidgetLunch";
    static props = {
        lunch: { type: [Object, Boolean], optional: true },
        onVote: { type: Function },
        inModal: { type: Boolean, optional: true },
    };

    get lunch() {
        return this.props.lunch || {};
    }

    get myChoice() {
        return this.lunch.my_choice || false;
    }

    get isOpen() {
        return !!this.lunch.is_open;
    }

    get isClosed() {
        return !!this.lunch.closed;
    }

    get notYet() {
        return !!this.lunch.not_yet;
    }

    get imageUrl() {
        return this.lunch.image_url || false;
    }

    floatToTime(f) {
        if (f === undefined || f === null) {
            return "";
        }
        const h = Math.floor(f);
        const m = Math.round((f - h) * 60);
        const period = h < 12 ? "AM" : "PM";
        let dh = h % 12;
        if (dh === 0) {
            dh = 12;
        }
        return `${dh}:${String(m).padStart(2, "0")} ${period}`;
    }

    get openLabel() {
        return this.floatToTime(this.lunch.open_time);
    }

    get closeLabel() {
        return this.floatToTime(this.lunch.close_time);
    }

    onVote(choice) {
        if (!this.isOpen) {
            return;
        }
        this.props.onVote(choice);
    }
}
