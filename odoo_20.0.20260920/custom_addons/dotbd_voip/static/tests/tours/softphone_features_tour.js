import { registry } from "@web/core/registry";

/** Do Not Disturb timer, T9 keypad search and the ask-first transfer. */
registry.category("web_tour.tours").add("dotbd_voip_softphone_features", {
    steps: () => [
        { trigger: ".o_dotbd_voip_systray button", run: "click" },
        // Do Not Disturb for 30 minutes, then back to available.
        { trigger: ".o_dotbd_dnd_toggle", run: "click" },
        { trigger: ".o_dotbd_dnd_menu button:contains(30 minutes)", run: "click" },
        { trigger: ".o_dotbd_dnd_toggle[title*='until'] [data-icon='notifications_off']" },
        { trigger: ".o_dotbd_dnd_toggle", run: "click" },
        { trigger: ".o_dotbd_dnd_menu button:contains(Available)", run: "click" },
        { trigger: ".o_dotbd_dnd_toggle[title='Available'] [data-icon='notifications']" },
        // T9: 8687 spells "Tour".
        { trigger: ".o_dotbd_softphone_tabs button[title='Keypad']", run: "click" },
        { trigger: ".o_dotbd_keypad_input", run: "edit 8687" },
        { trigger: ".o_dotbd_t9_row:contains(Tour Contact) button[title='Call']", run: "click" },
        { trigger: ".o_dotbd_call_status:contains(00:0)", timeout: 10000 },
        // Ask first, then change our mind: the caller comes back off hold.
        { trigger: ".o_dotbd_call_view button[title='Transfer']", run: "click" },
        { trigger: ".o_dotbd_transfer .o_dotbd_keypad_input", run: "edit 1002" },
        { trigger: ".o_dotbd_transfer_ask:enabled", run: "click" },
        { trigger: ".o_dotbd_consult_status:contains(Talking to 1002)", timeout: 10000 },
        { trigger: ".o_dotbd_consult button:contains(Cancel)", run: "click" },
        { trigger: ".o_dotbd_call_view button[title='Hold']" },
        // Ask first and complete.
        { trigger: ".o_dotbd_call_view button[title='Transfer']", run: "click" },
        { trigger: ".o_dotbd_transfer .o_dotbd_keypad_input", run: "edit 1002" },
        { trigger: ".o_dotbd_transfer_ask:enabled", run: "click" },
        { trigger: ".o_dotbd_consult_complete:enabled", timeout: 10000, run: "click" },
        { trigger: ".o_notification:contains(Call transferred to 1002)" },
        { trigger: ".o_dotbd_call_status:contains(Call ended)" },
    ],
});
