/** @odoo-module **/
import { Component } from "@odoo/owl";

export class WidgetTimeoffRequests extends Component {
    static template = "dbsl_info_board.WidgetTimeoffRequests";
    static props = {
        requests: { type: Array, optional: true },
    };

    get requests() {
        return this.props.requests || [];
    }

    get pendingCount() {
        return this.requests.length;
    }
}
