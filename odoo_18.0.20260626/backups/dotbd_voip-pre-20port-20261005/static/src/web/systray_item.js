import { Component, useState } from "@odoo/owl";

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

export class DotbdVoipSystrayItem extends Component {
    static template = "dotbd_voip.SystrayItem";
    static props = {};

    setup() {
        this.voip = useService("dotbd_voip");
        this.state = useState(this.voip.state);
    }
}

registry.category("systray").add(
    "dotbd_voip",
    { Component: DotbdVoipSystrayItem },
    { sequence: 90 }
);
