import { Component, onWillStart, onWillUnmount, proxy, usePlugin } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ActionPlugin } from "@web/webclient/actions/action_plugin";

const REFRESH_MS = 60000;

class MetalKioskBase extends Component {
    static props = ["*"];
    static dataMethod = "";

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.state = proxy({ data: null, warehouseId: false, loading: true });
        onWillStart(() => this.load());
        const timer = setInterval(() => this.load(), REFRESH_MS);
        onWillUnmount(() => clearInterval(timer));
    }

    async load() {
        this.state.loading = true;
        this.state.data = await this.orm.call("metal.kiosk", this.constructor.dataMethod, [], {
            warehouse_id: this.state.warehouseId,
        });
        this.state.loading = false;
    }

    onWarehouseChange(ev) {
        this.state.warehouseId = parseInt(ev.target.value) || false;
        this.load();
    }

    openRecord(model, id) {
        if (!id) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }
}

export class MetalSalesKiosk extends MetalKioskBase {
    static template = "dotbd_metal_coil_trade.SalesKiosk";
    static dataMethod = "get_sales_data";
}

export class MetalStockKiosk extends MetalKioskBase {
    static template = "dotbd_metal_coil_trade.StockKiosk";
    static dataMethod = "get_stock_data";
}

registry.category("actions").add("metal_sales_kiosk", MetalSalesKiosk);
registry.category("actions").add("metal_stock_kiosk", MetalStockKiosk);
