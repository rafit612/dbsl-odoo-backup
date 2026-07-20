import { user } from "@web/core/user";
import { formatFloatTime } from "@web/views/fields/formatters";
import { formatFloat } from "@web/core/utils/numbers";
import { useService } from "@web/core/utils/hooks";
import { HelpdeskTeamTarget } from "../helpdesk_team_target/helpdesk_team_target";
import { Component, useState, onWillStart } from "@odoo/owl";

export class HelpdeskTeamDashboard extends Component {
    static template = "dotbd_helpdesk_community.HelpdeskTeamDashboard";
    static components = {
        HelpdeskTeamTarget,
    };
    static props = {};

    setup() {
        this.action = useService("action");
        this.orm = useService("orm");
        this.state = useState({
            dashboardValues: null,
        });
        onWillStart(async () => {
            this.state.dashboardValues = await this.orm.call(
                "helpdesk.team",
                "retrieve_dashboard",
                [],
                { context: user.context },
            );
        });
    }

    async updateHelpdeskTarget(targetName, value) {
        await this.orm.write("res.users", [user.userId], { [targetName]: value });
        this.state.dashboardValues[targetName] = value;
    }

    async onActionClicked(ev) {
        const el = ev.currentTarget;
        const actionRef = el.getAttribute("name");
        const ctxAttr = el.dataset.context;
        const additionalContext = ctxAttr ? JSON.parse(ctxAttr) : {};
        await this.action.doAction(actionRef, { additionalContext });
    }

    formatFloat(value, options = {}) {
        return formatFloat(value, options);
    }

    formatTime(value, options = {}) {
        return formatFloatTime(value, options);
    }

    parseInteger(value) {
        return parseInt(value);
    }
}
