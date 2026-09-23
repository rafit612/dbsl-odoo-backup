/** @odoo-module **/
import { Component, signal } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { useHotkey } from "@web/core/hotkeys/hotkey_hook";

/**
 * Dashboard search box.
 *
 * Rather than building a second search engine, this hands the query to
 * Odoo's own command palette. The leading "/" is the palette's menu-search
 * namespace, so typing "sale" finds the Sales menus, exactly as Ctrl+K does.
 */
export class BoardSearch extends Component {
    static template = "dbsl_info_board.BoardSearch";
    static props = {};

    setup() {
        this.command = useService("command");
        this.inputRef = signal.ref();

        // Odoo's own Ctrl+K opens the palette in its "command" namespace,
        // which searches only the current screen's commands -- not menus.
        // The box next to this badge promises menus, so while the dashboard
        // is on screen the shortcut opens the same menu namespace. Hotkey
        // registrations are matched newest-first and only the first one
        // fires, so this wins over the global registration for as long as
        // the component is mounted, and hands it straight back on unmount.
        useHotkey("control+k", () => this.openPalette("/"), {
            bypassEditableProtection: true,
        });
    }

    /** Open the palette pre-filled with whatever has been typed so far. */
    openPalette(searchValue = "/") {
        const onClose = () => {
            const el = this.inputRef();
            if (el) {
                el.value = "";
                el.focus({ preventScroll: true });
            }
        };
        this.command.openMainPalette({ searchValue }, onClose);
    }

    onInput() {
        const el = this.inputRef();
        if (!el) {
            return;
        }
        this.openPalette(`/${el.value.trim()}`);
    }

    onClick() {
        this.openPalette("/");
    }

    onKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.onInput();
        }
    }
}
