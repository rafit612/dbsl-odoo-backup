/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, useState, onWillStart } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

export class BirthdayWidget extends Component {
    static template = "dbsl_birthday.BirthdayWidget";

    setup() {
        this.rpc = useService("rpc");
        this.state = useState({
            birthdays: [],
            showWidget: false,
        });

        onWillStart(async () => {
            await this.loadBirthdays();
        });
    }

    async loadBirthdays() {
        try {
            const birthdays = await this.rpc("/web/dataset/call_kw/res.users/get_today_birthdays", {
                model: "res.users",
                method: "get_today_birthdays",
                args: [[]],
                kwargs: {},
            });

            this.state.birthdays = (birthdays || []).filter(b => b && b.name);
            console.log("Filtered Birthdays:", this.state.birthdays);
            this.state.showWidget = this.state.birthdays.length > 0;
            if (this.state.showWidget) {
                console.log("Birthday Widget Loaded:", this.state.birthdays);
            }
        } catch (error) {
            console.error("Error loading birthday widget:", error);
            this.state.birthdays = [];
            this.state.showWidget = false;
        }
    }
}

export const birthdayWidget = {
    Component: BirthdayWidget,
    props: {},
};

registry.category("main_components").add("BirthdayWidget", birthdayWidget);
