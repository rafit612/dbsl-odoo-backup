/** @odoo-module **/
import { Component } from "@odoo/owl";

export class WidgetProjects extends Component {
    static template = "dbsl_info_board.WidgetProjects";
    static props = {
        projectStats: { type: [Object, Boolean], optional: true },
    };

    get stats() {
        return this.props.projectStats || {};
    }
}
