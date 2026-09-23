/** @odoo-module **/
import { Component, useState, onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";

export class ThemeToggle extends Component {
    static template = "dbsl_info_board.ThemeToggle";

    setup() {
        // Initialize state with theme preference
        const savedTheme = localStorage.getItem('dbsl_theme') || 'light';
        this.state = useState({
            isDarkMode: savedTheme === 'dark',
        });

        // Apply initial theme
        this.applyTheme(this.state.isDarkMode);
    }

    applyTheme(isDark) {
        if (isDark) {
            document.body.setAttribute('data-theme', 'dark');
        } else {
            document.body.removeAttribute('data-theme');
        }
    }

    toggleTheme() {
        this.state.isDarkMode = !this.state.isDarkMode;
        localStorage.setItem('dbsl_theme', this.state.isDarkMode ? 'dark' : 'light');
        this.applyTheme(this.state.isDarkMode);
    }
}

export const systrayItem = {
    Component: ThemeToggle,
};

registry.category("systray").add("dbsl_info_board.ThemeToggle", systrayItem, { sequence: 100 });
