import { Component, usePlugin } from "@odoo/owl";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { _t } from "@web/core/l10n/translation";
import { ActionPlugin } from "@web/webclient/actions/action_plugin";

export class addBookmark extends Component {
    static template = "dbsl_info_board.AddBookmark";
    static components = { DropdownItem };
    static props = {};

    setup() {
        this.action = usePlugin(ActionPlugin);
    }

    addBookmark() {
        rpc("/web/menu_bookmark/add", {
            name: window.document.title,
            url: window.location.href,
        });
    }
}

registry.category("cogMenu").add("add-bookmark", { Component: addBookmark }, { sequence: 1 });
