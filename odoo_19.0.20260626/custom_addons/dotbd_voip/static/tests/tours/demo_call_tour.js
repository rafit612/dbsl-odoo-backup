import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("dotbd_voip_demo_call", {
    steps: () => [
        { trigger: ".o_dotbd_voip_systray button", run: "click" },
        { trigger: ".o_dotbd_softphone .badge:contains(Demo)" },
        { trigger: ".o_dotbd_softphone_tabs button[title='Keypad']", run: "click" },
        { trigger: ".o_dotbd_keypad_input", run: "edit +15550100200" },
        { trigger: ".o_dotbd_keypad_call", run: "click" },
        { trigger: ".o_dotbd_call_view h4:contains(Tour Contact)" },
        // Demo mode answers after 2.5 s; the timer starts at 00:00.
        { trigger: ".o_dotbd_call_status:contains(00:0)", timeout: 10000 },
        { trigger: ".o_dotbd_call_view button[title='Hang up']", run: "click" },
        { trigger: ".o_dotbd_call_status:contains(Call ended)" },
        { trigger: ".o_dotbd_call_view textarea", run: "edit Tour note" },
        { trigger: ".o_dotbd_call_view button:contains(Save)", run: "click" },
        { trigger: ".o_dotbd_softphone_row:contains(Tour Contact)" },
    ],
});
