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
import { WidgetProjects } from "@dbsl_info_board/components/widget_projects/widget_projects";
import { WidgetSales } from "@dbsl_info_board/components/widget_sales/widget_sales";
import { WidgetBirthday } from "@dbsl_info_board/components/widget_birthday/widget_birthday";

class InfoBoardAction extends Component {
    static components = {
        WidgetClock, WidgetCheckin, WidgetSalat, WidgetRamadan,
        WidgetNotice, WidgetHolidays, WidgetTimeoff,
        WidgetProjects, WidgetSales, WidgetBirthday,
    };
    static props = { ...standardActionServiceProps };
    static template = "dbsl_info_board.InfoBoard";

    setup() {
        this.orm = useService("orm");
        this.menuService = useService("menu");
        this.actionService = useService("action");
        // currentCompanyId is resolved lazily in onSaveAnnouncement()
        // to avoid any crash during setup (service/session order is unpredictable in dev mode).

        this.state = useState({
            loading: true,
            data: {},
            userIsAdmin: false,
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
