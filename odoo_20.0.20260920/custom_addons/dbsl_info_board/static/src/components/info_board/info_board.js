/** @odoo-module **/
import { Component, onWillStart, proxy, usePlugin } from "@odoo/owl";
import { ActionPlugin, standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";

import { WidgetClock } from "@dbsl_info_board/components/widget_clock/widget_clock";
import { WidgetCheckin } from "@dbsl_info_board/components/widget_checkin/widget_checkin";
import { WidgetSalat } from "@dbsl_info_board/components/widget_salat/widget_salat";
import { WidgetRamadan } from "@dbsl_info_board/components/widget_ramadan/widget_ramadan";
import { WidgetNotice } from "@dbsl_info_board/components/widget_notice/widget_notice";
import { WidgetHolidays } from "@dbsl_info_board/components/widget_holidays/widget_holidays";
import { WidgetTimeoff } from "@dbsl_info_board/components/widget_timeoff/widget_timeoff";
import { WidgetProjects } from "@dbsl_info_board/components/widget_projects/widget_projects";
import { WidgetSales } from "@dbsl_info_board/components/widget_sales/widget_sales";
import { WidgetBirthday } from "@dbsl_info_board/components/widget_birthday/widget_birthday";
import { WidgetCalendar } from "@dbsl_info_board/components/widget_calendar/widget_calendar";
import { WidgetTodo } from "@dbsl_info_board/components/widget_todo/widget_todo";
import { BoardSearch } from "@dbsl_info_board/components/board_search/board_search";
import { WidgetLunch } from "@dbsl_info_board/components/widget_lunch/widget_lunch";

class InfoBoardAction extends Component {
    static components = {
        WidgetClock, WidgetCheckin, WidgetSalat, WidgetRamadan,
        WidgetNotice, WidgetHolidays, WidgetTimeoff,
        WidgetProjects, WidgetSales, WidgetBirthday,
        WidgetCalendar, WidgetTodo, BoardSearch, WidgetLunch,
    };
    static props = { ...standardActionServiceProps };
    static template = "dbsl_info_board.InfoBoard";

    setup() {
        this.orm = useService("orm");
        this.menuService = useService("menu");
        this.actionService = usePlugin(ActionPlugin);
        // currentCompanyId is resolved lazily in onSaveAnnouncement()
        // to avoid any crash during setup (service/session order is unpredictable in dev mode).

        this.state = proxy({
            loading: true,
            data: {},
            userIsAdmin: false,
            showLunchPopup: false,
        });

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
                // Nudge eligible people while the window is open and they
                // have not answered yet; once they vote it stays quiet.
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

    onClickModule(menu) {
        menu && this.menuService.selectMenu(menu);
    }

    onChangeAnnouncement(value) {
        this.state.data.announcement = value;
    }

    async onSaveAnnouncement() {
        try {
            // Resolve company ID at call-time (all services guaranteed ready by then).
            // Fallback chain: company service → session → user context.
            const companyId =
                this.env.services.company?.currentCompany?.id ??
                user.context?.allowed_company_ids?.[0] ??
                false;
            if (!companyId) {
                console.error("Could not determine current company for saving announcement.");
                return;
            }
            await this.orm.write("res.company", [companyId], {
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
