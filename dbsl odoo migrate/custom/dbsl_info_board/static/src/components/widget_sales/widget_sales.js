/** @odoo-module **/
import { Component } from "@odoo/owl";

export class WidgetSales extends Component {
    static template = "dbsl_info_board.WidgetSales";
    static props = {
        salesStats: { type: [Object, Boolean], optional: true },
    };

    get stats() {
        return this.props.salesStats || {};
    }

    get formattedTotal() {
        const total = this.stats.sales_total || 0;
        return total.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    }
}
