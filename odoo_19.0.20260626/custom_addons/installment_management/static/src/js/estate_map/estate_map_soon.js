/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, useState, onWillStart } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

/**
 * Flat Map and 3D Building — shipped as stated placeholders, not stubs.
 *
 * Both are real plans, and neither has the data yet: a flat map needs a floor
 * plate per building and a unit outline per flat, and a 3D view needs storey
 * heights and a massing model. Rather than draw something invented, each page
 * says what it will do, what it needs, and reports how much of that the
 * database already holds — so the gap is a number, not a guess.
 */
class EstateMapSoon extends Component {
    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ loading: true, readiness: null });

        onWillStart(async () => {
            try {
                this.state.readiness = await this.orm.call(
                    "estate.map", "get_vertical_readiness", []);
            } catch {
                this.state.readiness = null;
            }
            this.state.loading = false;
        });
    }

    get mode() {
        return this.props.action?.tag === "estate_building_3d_page_action"
            ? "3d" : "flat";
    }

    openPlotMap() {
        this.action.doAction("installment_management.action_estate_map_page");
    }
}

EstateMapSoon.template = "installment_management.EstateMapSoon";
EstateMapSoon.props = { "*": true };

registry.category("actions").add("estate_flat_map_page_action", EstateMapSoon, { force: true });
registry.category("actions").add("estate_building_3d_page_action", EstateMapSoon, { force: true });
