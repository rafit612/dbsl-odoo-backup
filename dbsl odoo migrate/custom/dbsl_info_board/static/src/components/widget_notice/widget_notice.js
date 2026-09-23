/** @odoo-module **/
import { Component } from "@odoo/owl";
import { markup } from "@odoo/owl";

export class WidgetNotice extends Component {
    static template = "dbsl_info_board.WidgetNotice";
    static props = {
        notices: { type: Array, optional: true },
    };

    get latestNotice() {
        const notices = this.props.notices || [];
        return notices.length > 0 ? notices[0] : false;
    }

    get noticeContent() {
        const notice = this.latestNotice;
        if (!notice) return '';
        return markup(notice.content || '');
    }

    getPriorityClass(priority) {
        if (priority === '2') return 'dbsl-notice-urgent';
        if (priority === '1') return 'dbsl-notice-important';
        return 'dbsl-notice-normal';
    }
}
