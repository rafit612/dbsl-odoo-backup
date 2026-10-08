import { registry } from "@web/core/registry";

const TOKEN = "tour-token-0123456789abcdef";

/** Pretend to be the desk phone sending an Action URL. */
function phoneEvent(event, remote) {
    return fetch(`/dotbd_voip/gs/${TOKEN}/${event}?mac=000b82aabbcc&remote=${encodeURIComponent(remote)}&local=1001`);
}

registry.category("web_tour.tours").add("dotbd_voip_desk_phone", {
    steps: () => [
        // Click-to-dial from a phone field.
        // The Call link only shows while the field is hovered or focused.
        { trigger: ".o_field_phone input", run: "click" },
        { trigger: ".o_field_phone .o_phone_form_link", run: "click" },
        { trigger: ".o_dotbd_call_status:contains(Dialing on your desk phone)" },
        { trigger: ".o_dotbd_call_view h4:contains(Desk Contact)" },
        {
            trigger: ".o_dotbd_call_view",
            run: async () => {
                await phoneEvent("outgoing", "+15550100300");
            },
        },
        // The phone's established Action URL can be missed across networks.
        // Odoo still needs to send endcall when its local status says "calling".
        { trigger: ".o_dotbd_call_view button[title='Hang up']", run: "click" },
        // The phone reports the end only after Odoo's endcall reached it.
        {
            trigger: ".o_dotbd_call_status:contains(Call ended)",
            run: () => phoneEvent("terminated", "+15550100300"),
        },
        { trigger: ".o_dotbd_call_view button:contains(Close)", run: "click" },
        // Incoming call rings on the desk phone.
        {
            trigger: ".o_dotbd_softphone_row",
            run: () => phoneEvent("incoming", "5550100400"),
        },
        { trigger: ".o_dotbd_call_status:contains(Incoming call on your desk phone)" },
        { trigger: ".o_dotbd_call_view h4:contains(Caller Company Person)" },
        { trigger: ".o_dotbd_call_view button[title='Answer']", run: "click" },
        {
            trigger: ".o_dotbd_call_view",
            run: () => phoneEvent("answered", "5550100400"),
        },
        { trigger: ".o_dotbd_call_view button[title='Hang up']", run: "click" },
        { trigger: ".o_dotbd_call_status:contains(Call ended)" },
    ],
});
