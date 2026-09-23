/** @odoo-module **/
import { Component } from "@odoo/owl";

export class WidgetCheckin extends Component {
    static template = "dbsl_info_board.WidgetCheckin";
    static props = {
        checkIn: { type: [Object, Boolean], optional: true },
        stats: { type: [Object, Boolean], optional: true },
    };

    get checkInTime() {
        return this.props.checkIn?.time || false;
    }

    get isCheckedIn() {
        return this.props.checkIn?.checked_in || false;
    }

    get stats() {
        return this.props.stats || false;
    }

    get todayStatus() {
        return this.props.stats?.today_status || "not_checked_in";
    }

    get isLateToday() {
        return this.todayStatus === "late";
    }

    get isOnTimeToday() {
        return this.todayStatus === "on_time";
    }

    get monthLate() {
        return this.props.stats?.month_late || 0;
    }

    get monthOnTime() {
        return this.props.stats?.month_on_time || 0;
    }

    get monthAbsent() {
        return this.props.stats?.month_absent || 0;
    }

    get lateAlert() {
        return this.props.stats?.late_alert || false;
    }

    get lateThreshold() {
        return this.props.stats?.late_threshold || 0;
    }
}
