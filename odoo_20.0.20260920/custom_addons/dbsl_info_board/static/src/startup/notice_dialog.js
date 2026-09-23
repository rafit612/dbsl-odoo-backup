/** @odoo-module **/
import { Component, markup, proxy } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";

/** Shows unseen notices one after another, with a Next / Got it footer. */
export class NoticeDialog extends Component {
    static template = "dbsl_info_board.NoticeDialog";
    static components = { Dialog };
    static props = {
        notices: Array,
        onDismiss: Function,
        close: { type: Function, optional: true },
    };

    setup() {
        this.state = proxy({ index: 0 });
        // Every notice in this batch counts as shown, even if the user
        // closes the dialog on the first one -- they were told.
        this.seenIds = this.props.notices.map((n) => n.id);
    }

    get current() {
        return this.props.notices[this.state.index];
    }

    get isLast() {
        return this.state.index >= this.props.notices.length - 1;
    }

    get counter() {
        return `${this.state.index + 1} / ${this.props.notices.length}`;
    }

    get contentMarkup() {
        // dbsl.notice.content is a sanitised fields.Html, so it is safe to
        // render as markup rather than escaped text.
        return markup(this.current?.content || "");
    }

    get priorityLabel() {
        return { 2: "Urgent", 1: "Important" }[this.current?.priority] || "";
    }

    next() {
        if (this.isLast) {
            this.dismiss();
        } else {
            this.state.index += 1;
        }
    }

    dismiss() {
        this.props.onDismiss(this.seenIds);
        this.props.close?.();
    }
}
