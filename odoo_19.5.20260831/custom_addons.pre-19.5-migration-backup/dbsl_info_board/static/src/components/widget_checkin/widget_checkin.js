/** @odoo-module **/
import { Component } from "@odoo/owl";

export class WidgetCheckin extends Component {
    static template = "dbsl_info_board.WidgetCheckin";
    static props = {
        checkIn: { type: [Object, Boolean], optional: true },
    };

    get checkInTime() {
        return this.props.checkIn?.time || false;
    }

    get isCheckedIn() {
        return this.props.checkIn?.checked_in || false;
    }
}
