import { registry } from "@web/core/registry";

/** Walk through the softphone on a database with the module's demo data. */
registry.category("web_tour.tours").add("dotbd_voip_demo_data", {
    steps: () => [
        { trigger: ".o_dotbd_voip_systray button", run: "click" },
        // Recent: demo history, the missed call first.
        { trigger: ".o_dotbd_softphone_row:contains(+8801711000999) .text-danger" },
        { trigger: ".o_dotbd_softphone_row:contains(+8801711000999) .cursor-pointer", run: "click" },
        // An unknown number offers to create the contact.
        { trigger: ".o_dotbd_contact_card button[title='Create a contact']" },
        { trigger: ".o_dotbd_card_back", run: "click" },
        { trigger: ".o_dotbd_softphone_row:contains(Wood Corner) .cursor-pointer", run: "click" },
        { trigger: ".o_dotbd_contact_card button[title='Send an email']" },
        { trigger: ".o_dotbd_contact_card button[title='Schedule an activity']" },
        // Next Activities: the two demo calls to make.
        { trigger: ".o_dotbd_softphone_tabs button[title='Next Activities']", run: "click" },
        { trigger: ".o_dotbd_softphone_row:contains(Confirm the delivery date) .text-danger" },
        { trigger: ".o_dotbd_softphone_row:contains(Follow up on the quotation) .cursor-pointer", run: "click" },
        { trigger: ".o_dotbd_contact_card:contains(Follow up on the quotation) button:contains(Done)", run: "click" },
        { trigger: ".o_notification:contains(Activity marked as done)" },
        { trigger: ".o_dotbd_softphone_row:contains(Confirm the delivery date)" },
        // The done activity leaves the list (wait for the re-render).
        { trigger: ".o_dotbd_softphone_body:not(:contains(Follow up on the quotation))" },
    ],
});
