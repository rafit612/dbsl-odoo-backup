import { Component, proxy, useProps } from "@odoo/owl";

import { useService } from "@web/core/utils/hooks";

import { initials } from "./call_view";

/** Details and actions for the contact, call or activity picked in a list. */
export class DotbdVoipContactCard extends Component {
    static template = "dotbd_voip.ContactCard";
    props = useProps({});

    setup() {
        this.voip = useService("dotbd_voip");
        this.phone = proxy(this.voip.state);
    }

    get detail() {
        return this.phone.detail;
    }

    get title() {
        const { partner, activity, phone } = this.detail;
        return partner?.name || activity?.res_name || phone || "";
    }

    get initials() {
        return initials(this.detail.partner?.name || "#");
    }
}
