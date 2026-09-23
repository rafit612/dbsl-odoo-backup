/** @odoo-module **/
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

import { WidgetClock } from "@dbsl_info_board/components/widget_clock/widget_clock";
import { WidgetCheckin } from "@dbsl_info_board/components/widget_checkin/widget_checkin";
import { WidgetSalat } from "@dbsl_info_board/components/widget_salat/widget_salat";
import { WidgetRamadan } from "@dbsl_info_board/components/widget_ramadan/widget_ramadan";
import { WidgetNotice } from "@dbsl_info_board/components/widget_notice/widget_notice";
import { WidgetHolidays } from "@dbsl_info_board/components/widget_holidays/widget_holidays";
import { WidgetTimeoff } from "@dbsl_info_board/components/widget_timeoff/widget_timeoff";
import { WidgetTimeoffRequests } from "@dbsl_info_board/components/widget_timeoff_requests/widget_timeoff_requests";
import { WidgetLunch } from "@dbsl_info_board/components/widget_lunch/widget_lunch";
import { WidgetProjects } from "@dbsl_info_board/components/widget_projects/widget_projects";
import { WidgetSales } from "@dbsl_info_board/components/widget_sales/widget_sales";
import { WidgetBirthday } from "@dbsl_info_board/components/widget_birthday/widget_birthday";

class InfoBoardAction extends Component {
    static components = {
        WidgetClock, WidgetCheckin, WidgetSalat, WidgetRamadan,
        WidgetNotice, WidgetHolidays, WidgetTimeoff, WidgetTimeoffRequests,
        WidgetProjects, WidgetSales, WidgetBirthday, WidgetLunch,
    };
    static props = { ...standardActionServiceProps };
    static template = "dbsl_info_board.InfoBoard";

    setup() {
        this.orm = useService("orm");
        this.menuService = useService("menu");
        this.actionService = useService("action");
        const companyService = useService("company");
        this.currentCompanyId = companyService.currentCompany.id;

        this.state = useState({
            loading: true,
            data: {},
            userIsAdmin: false,
            showLunchPopup: false,
        });
        this.voteLunch = this.voteLunch.bind(this);

        // Apps grid (exclude this module)
        this.apps = this.menuService.getApps()
            .filter(app => app.xmlid !== "dbsl_info_board.dbsl_info_board_root")
            .sort((a, b) => a.name.localeCompare(b.name));

        this.deg = `${90 + 180 * Math.atan(window.innerHeight / window.innerWidth) / Math.PI}deg`;

        onWillStart(async () => {
            try {
                this.state.userIsAdmin = await user.hasGroup("base.group_system");
                const data = await rpc("/web/dbsl_info_board/dashboard_data", {});
                this.state.data = data;
                // Show the lunch popup on every dashboard load while voting is
                // open AND the user has not voted yet. Once they vote (or the
                // window closes) it stops auto-opening; the card stays available.
                const lunch = data.lunch_voting;
                if (lunch && lunch.eligible && lunch.is_open && !lunch.my_choice) {
                    this.state.showLunchPopup = true;
                }
            } catch (error) {
                console.error("Error loading info board data:", error);
            } finally {
                this.state.loading = false;
            }
        });
    }


    get settings() {
        return this.state.data.settings || {};
    }

    get announcement() {
        return this.state.data.announcement || '';
    }

    async openAction(xmlId) {
        try {
            await this.actionService.doAction(xmlId);
        } catch (error) {
            console.error(`Error opening action ${xmlId}:`, error);
        }
    }

    async voteLunch(choice) {
        try {
            const res = await rpc("/web/dbsl_info_board/lunch_vote", { choice });
            if (res && res.success) {
                this.state.data.lunch_voting = {
                    ...this.state.data.lunch_voting,
                    my_choice: res.my_choice,
                    yes_count: res.yes_count,
                    no_count: res.no_count,
                    total_count: res.total_count,
                };
            }
        } catch (error) {
            console.error("Error submitting lunch vote:", error);
        }
    }

    closeLunchPopup() {
        this.state.showLunchPopup = false;
    }

    async openLeaveApprovals() {
        // Dynamic action (no dependency on a specific xmlid) opening the pending
        // Time Off requests so the manager can approve/refuse each from there.
        try {
            await this.actionService.doAction({
                type: "ir.actions.act_window",
                name: "Time Off To Approve",
                res_model: "hr.leave",
                views: [[false, "list"], [false, "form"]],
                domain: [["state", "in", ["confirm", "validate1"]]],
                target: "current",
            });
        } catch (error) {
            console.error("Error opening leave approvals:", error);
        }
    }

    onClickModule(menu) {
        menu && this.menuService.selectMenu(menu);
    }

    onChangeAnnouncement(value) {
        this.state.data.announcement = value;
    }

    async onSaveAnnouncement() {
        try {
            await this.orm.write("res.company", [this.currentCompanyId], {
                announcement: this.state.data.announcement,
            });
        } catch (error) {
            console.error("Error saving announcement:", error);
        }
    }
}

registry
    .category("actions")
    .add("dbsl_info_board.action_open_info_board", InfoBoardAction);
