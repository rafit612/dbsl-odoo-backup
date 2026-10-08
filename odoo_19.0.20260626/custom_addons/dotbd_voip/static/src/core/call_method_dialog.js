import { Component, useState } from "@odoo/owl";

import { Dialog } from "@web/core/dialog/dialog";

/** On a phone or tablet: call through Odoo or with the phone's dialer? */
export class DotbdVoipCallMethodDialog extends Component {
    static template = "dotbd_voip.CallMethodDialog";
    static components = { Dialog };
    static props = {
        number: { type: String },
        onChoose: { type: Function },
        close: { type: Function },
    };

    setup() {
        this.state = useState({ remember: false });
    }

    choose(method) {
        this.props.onChoose(method, this.state.remember);
        this.props.close();
    }
}
