/** @odoo-module **/
import { Component, onMounted, proxy, usePlugin, xml } from "@odoo/owl";
import { DialogPlugin } from "@web/core/dialog/dialog_plugin";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { user } from "@web/core/user";

import { NoticeDialog } from "./notice_dialog";

/**
 * Greets the user with any notice they have not seen yet, once, the first
 * time they open Odoo.  Which notices are still unseen is decided on the
 * server (dbsl.notice.seen_user_ids), so dismissing one on a phone also
 * dismisses it on the desktop.
 */
export class NoticePopupLauncher extends Component {
    // Renders nothing itself; it only opens a dialog.
    static template = xml``;
    static props = {};

    setup() {
        this.dialog = usePlugin(DialogPlugin);
        onMounted(() => this.showNextNotice());
    }

    async showNextNotice() {
        if (user.isPublic) {
            return;
        }
        let notices;
        try {
            notices = await rpc("/web/dataset/call_kw", {
                model: "dbsl.notice",
                method: "get_popup_notices",
                args: [],
                kwargs: {},
            });
        } catch (error) {
            // A missing notice model or a permission problem must never
            // block the web client from starting.
            console.warn("Could not load notices:", error);
            return;
        }
        if (!notices?.length) {
            return;
        }
        this.dialog.add(NoticeDialog, {
            notices,
            onDismiss: (ids) => this.markSeen(ids),
        });
    }

    async markSeen(noticeIds) {
        if (!noticeIds?.length) {
            return;
        }
        try {
            await rpc("/web/dataset/call_kw", {
                model: "dbsl.notice",
                method: "mark_notices_seen",
                args: [noticeIds],
                kwargs: {},
            });
        } catch (error) {
            // Worst case the notice greets them again next time.
            console.warn("Could not mark notices as seen:", error);
        }
    }
}

registry.category("main_components").add("dbsl_info_board.NoticePopup", {
    Component: NoticePopupLauncher,
    props: {},
});
