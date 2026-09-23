/** @odoo-module **/
import { Component } from "@odoo/owl";

export class WidgetHolidays extends Component {
    static template = "dbsl_info_board.WidgetHolidays";
    static props = {
        holidays: { type: Array, optional: true },
        mandatoryDays: { type: Array, optional: true },
    };

    get hasData() {
        return (this.props.holidays?.length > 0) || (this.props.mandatoryDays?.length > 0);
    }
}
