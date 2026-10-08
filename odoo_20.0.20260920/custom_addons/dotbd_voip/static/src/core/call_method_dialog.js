import { Component, proxy, t, useProps } from "@odoo/owl";

import { Dialog } from "@web/core/dialog/dialog";

/** On a phone or tablet: call through Odoo or with the phone's dialer? */
export class DotbdVoipCallMethodDialog extends Component {
    static template = "dotbd_voip.CallMethodDialog";
    static components = { Dialog };
    props = useProps({ number: t.string(), onChoose: t.function(), close: t.function() });

    setup() {
        this.state = proxy({ remember: false });
    }

    choose(method) {
        this.props.onChoose(method, this.state.remember);
        this.props.close();
    }
}
