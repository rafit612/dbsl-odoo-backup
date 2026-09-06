import { _t } from "@web/core/l10n/translation";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { useAutofocus } from "@web/core/utils/hooks";
import { useRef } from "@web/owl2/utils";
import { formatFloat, formatPercentage } from "@web/views/fields/formatters";
import { Component, proxy, usePlugin } from "@odoo/owl";

export class HelpdeskTeamTarget extends Component {
    static template = "dotbd_helpdesk_community.HelpdeskTeamTarget";
    static props = {
        update: Function,
        percentage: { type: Boolean, optional: true },
        rating: { type: Boolean, optional: true },
        value: Number,
    };
    static defaultProps = {
        percentage: false,
        rating: false,
    };

    setup() {
        useAutofocus({ refName: "inputRef", selectAll: true });
        this.inputRef = useRef("inputRef");
        this.notification = usePlugin(NotificationPlugin);
        this.state = proxy({
            isFocused: false,
            value: this.props.value,
        });
    }

    get valueString() {
        return this.props.rating
            ? `${this.state.value} / 5`
            : !this.props.percentage
            ? this.state.value
            : formatPercentage(this.state.value / 100);
    }

    _toggleFocus() {
        this.state.isFocused = !this.state.isFocused;
    }

    _onInputKeydown(ev) {
        if (ev.key === "Enter") {
            this.inputRef.el.blur();
        }
    }

    async _onValueChange() {
        const inputValue = this.inputRef.el.value.replaceAll(",", "");
        const targetValue = this.props.rating ? parseFloat(inputValue) : parseInt(inputValue);
        if (Number.isNaN(targetValue)) {
            this.notification.add(_t("Please enter a number."), { type: "danger" });
            return;
        }
        if (targetValue <= 0) {
            this.notification.add(_t("Please enter a positive value."), { type: "danger" });
            return;
        }
        if (this.props.percentage && targetValue > 100) {
            this.notification.add(_t("Please enter a percentage below 100."), { type: "danger" });
            return;
        } else if (this.props.rating && targetValue > 5) {
            this.notification.add(_t("Please enter a value less than or equal to 5."), {
                type: "danger",
            });
            return;
        }
        this.state.value = formatFloat(targetValue, { digits: [1, 0] });
        await this.props.update(targetValue);
    }
}
