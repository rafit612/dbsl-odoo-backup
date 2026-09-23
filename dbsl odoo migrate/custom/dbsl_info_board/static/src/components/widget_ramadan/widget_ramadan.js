/** @odoo-module **/
import { Component } from "@odoo/owl";

export class WidgetRamadan extends Component {
    static template = "dbsl_info_board.WidgetRamadan";
    static props = {
        ramadan: { type: [Object, Boolean], optional: true },
    };

    get isRamadan() {
        return this.props.ramadan?.is_ramadan || false;
    }

    get ramadanDay() {
        return this.props.ramadan?.ramadan_day || 0;
    }

    get totalDays() {
        return this.props.ramadan?.total_days || 30;
    }

    get sehriDisplay() {
        const r = this.props.ramadan;
        if (!r) return '';
        if (r.sehri_passed && r.next_sehri_str) {
            return r.next_sehri_str + ' (tomorrow)';
        }
        return r.sehri_str || '';
    }

    get iftarDisplay() {
        return this.props.ramadan?.iftar_str || '';
    }

    get sehriPassed() {
        return this.props.ramadan?.sehri_passed || false;
    }

    get iftarPassed() {
        return this.props.ramadan?.iftar_passed || false;
    }

    get isUpcoming() {
        return this.props.ramadan?.is_upcoming || false;
    }

    get ramadanDate() {
        return this.props.ramadan?.date || '';
    }
}
