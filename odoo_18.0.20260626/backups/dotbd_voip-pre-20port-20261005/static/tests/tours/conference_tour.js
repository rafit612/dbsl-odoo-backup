import { registry } from "@web/core/registry";

/** Join the queue, add a person to a call, merge, remove, hang up. */
registry.category("web_tour.tours").add("dotbd_voip_conference", {
    steps: () => [
        { trigger: ".o_dotbd_voip_systray button", run: "click" },
        { trigger: ".o_dotbd_queue_toggle", run: "click" },
        { trigger: ".o_notification:contains(You joined the call queue)" },
        { trigger: ".o_dotbd_queue_toggle[title='Leave the call queue']" },
        { trigger: ".o_dotbd_softphone_tabs button[title='Keypad']", run: "click" },
        { trigger: ".o_dotbd_keypad_input", run: "edit +15550100800" },
        { trigger: ".o_dotbd_keypad_call", run: "click" },
        { trigger: ".o_dotbd_call_status:contains(00:0)", timeout: 10000 },
        { trigger: ".o_dotbd_add_call_btn", run: "click" },
        { trigger: ".o_dotbd_transfer .o_dotbd_keypad_input", run: "edit 1003" },
        { trigger: ".o_dotbd_add_call_go:enabled", run: "click" },
        { trigger: ".o_dotbd_consult_status:contains(Talking to 1003)", timeout: 10000 },
        { trigger: ".o_dotbd_merge:enabled", run: "click" },
        { trigger: ".o_dotbd_conference:contains(Conference with)" },
        { trigger: ".o_dotbd_call_view button[title='Resume']:not(:visible), .o_dotbd_call_view button[title='Hold']" },
        { trigger: ".o_dotbd_conference button:contains(Remove)", run: "click" },
        // The conference bar goes away (wait for the re-render).
        { trigger: ".o_dotbd_call_view:not(:has(.o_dotbd_conference))" },
        { trigger: ".o_dotbd_call_view button[title='Hang up']", run: "click" },
        { trigger: ".o_dotbd_call_status:contains(Call ended)" },
    ],
});
