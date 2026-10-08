import { registry } from "@web/core/registry";

/** Country picker, device menu and the mobile "how to call" dialog. */
registry.category("web_tour.tours").add("dotbd_voip_phone_window", {
    steps: () => [
        { trigger: ".o_dotbd_voip_systray button", run: "click" },
        // Devices menu.
        { trigger: ".o_dotbd_devices_toggle", run: "click" },
        { trigger: ".o_dotbd_device_menu label:contains(Microphone)" },
        { trigger: ".o_dotbd_devices_toggle", run: "click" },
        // Country picker: a national number gets the chosen country's code.
        { trigger: ".o_dotbd_softphone_tabs button[title='Keypad']", run: "click" },
        { trigger: ".o_dotbd_keypad_input", run: "edit 01711000222" },
        { trigger: ".o_dotbd_country_btn", run: "click" },
        { trigger: ".o_dotbd_country_picker input", run: "edit Bangla" },
        { trigger: ".o_dotbd_country_item:contains(Bangladesh)", run: "click" },
        { trigger: ".o_dotbd_keypad_input:value(+8801711000222)" },
        { trigger: ".o_dotbd_country_btn img[alt='Bangladesh']" },
        // On a phone, Odoo asks how to call.
        {
            trigger: ".o_dotbd_keypad_call",
            run: () => {
                odoo.__WOWL_DEBUG__.root.env.services.dotbd_voip.forceMobile = true;
            },
        },
        { trigger: ".o_dotbd_keypad_call", run: "click" },
        { trigger: ".o_dotbd_call_method button:contains(Odoo Phone)", run: "click" },
        { trigger: ".o_dotbd_call_view img.o_dotbd_flag[alt='Bangladesh']" },
        { trigger: ".o_dotbd_call_status:contains(00:0)", timeout: 10000 },
        { trigger: ".o_dotbd_call_view button[title='Hang up']", run: "click" },
        { trigger: ".o_dotbd_call_status:contains(Call ended)" },
    ],
});
