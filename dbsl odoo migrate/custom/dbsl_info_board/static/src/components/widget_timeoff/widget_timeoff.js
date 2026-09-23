/** @odoo-module **/
import { Component } from "@odoo/owl";

export class WidgetTimeoff extends Component {
    static template = "dbsl_info_board.WidgetTimeoff";
    static props = {
        timeOff: { type: [Object, Boolean], optional: true },
    };

    get takenDays() {
        return this.props.timeOff?.taken_this_month || 0;
    }

    get leaveCount() {
        return this.props.timeOff?.leave_count || 0;
    }

    get monthName() {
        return new Date().toLocaleDateString('en-US', { month: 'long' });
    }
}
