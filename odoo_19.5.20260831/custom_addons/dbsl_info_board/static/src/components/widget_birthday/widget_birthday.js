/** @odoo-module **/
import { Component } from "@odoo/owl";

export class WidgetBirthday extends Component {
    static template = "dbsl_info_board.WidgetBirthday";
    static props = {
        birthdays: { type: Array, optional: true },
        specialDays: { type: Array, optional: true },
        class: { type: String, optional: true },
    };

    get hasBirthdays() {
        return this.props.birthdays?.length > 0;
    }

    get hasSpecialDays() {
        return this.props.specialDays?.length > 0;
    }

    get hasAny() {
        return this.hasBirthdays || this.hasSpecialDays;
    }
}
