import { registry } from "@web/core/registry";

/** Chatter call link, Record button, outcome, "Log on", history. */
registry.category("web_tour.tours").add("dotbd_voip_call_center", {
    steps: () => [
        // The call activity in the contact's chatter shows a clickable number.
        // Odoo 20 core shows the call button on activities; it calls through us.
        { trigger: ".o-mail-Activity-phoneNumber:contains(+15550100700)" },
        { trigger: ".o-mail-Activity-call", run: "click" },
        { trigger: ".o_dotbd_call_view h4:contains(Care Customer)" },
        { trigger: ".o_dotbd_call_status:contains(00:0)", timeout: 10000 },
        { trigger: ".o_dotbd_record_btn", run: "click" },
        { trigger: ".o_dotbd_call_view .text-danger:contains(Recording)" },
        { trigger: ".o_dotbd_call_view button[title='Hang up']", run: "click" },
        { trigger: ".o_dotbd_outcome:contains(Resolved)", run: "click" },
        { trigger: ".o_dotbd_outcome.btn-primary:contains(Resolved)" },
        { trigger: ".o_dotbd_call_view textarea", run: "edit Printer fixed" },
        { trigger: ".o_dotbd_log_on select", run: "selectByIndex 1" },
        { trigger: ".o_dotbd_log_on button:enabled", run: "click" },
        { trigger: ".o_notification:contains(Call logged on)" },
        { trigger: ".o_dotbd_call_view button:contains(Save)", run: "click" },
        // Contact card: history and menus.
        { trigger: ".o_dotbd_softphone_row:contains(Care Customer) .cursor-pointer", run: "click" },
        { trigger: ".o_dotbd_card_history:contains(Call history)" },
    ],
});
