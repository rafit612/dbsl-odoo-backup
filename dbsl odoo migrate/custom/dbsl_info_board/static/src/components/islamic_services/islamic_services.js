/** @odoo-module **/

import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";

export class IslamicServices extends Component {
    static template = "dbsl_info_board.IslamicServices";
    static props = ["*"];
}

registry.category("actions").add("dbsl_info_board.action_islamic_services", IslamicServices);
