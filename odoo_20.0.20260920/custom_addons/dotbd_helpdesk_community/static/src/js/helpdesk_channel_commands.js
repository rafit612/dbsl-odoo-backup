import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";

registry.category("discuss.channel_commands").add("ticket", {
    condition: ({ store }) => store.has_access_livechat,
    help: _t("Create a new helpdesk ticket (/ticket ticket title)"),
    methodName: "execute_command_helpdesk",
});

registry.category("discuss.channel_commands").add("search_tickets", {
    condition: ({ store }) => store.has_access_livechat,
    help: _t("Search helpdesk tickets (/search_tickets keywords)"),
    methodName: "execute_command_helpdesk_search",
});
