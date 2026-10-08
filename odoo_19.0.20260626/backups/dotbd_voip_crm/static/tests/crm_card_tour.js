import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("dotbd_voip_crm_card", {
    steps: () => [
        { trigger: ".o_dotbd_voip_systray button", run: "click" },
        { trigger: ".o_dotbd_softphone_tabs button[title='Contacts']", run: "click" },
        { trigger: ".o_dotbd_softphone_search", run: "edit Lead Customer" },
        { trigger: ".o_dotbd_softphone_row:contains(Lead Customer) .cursor-pointer", run: "click" },
        { trigger: ".o_dotbd_card_goto:contains(Leads & Opportunities)" },
        { trigger: ".o_dotbd_card_create:contains(Opportunity)", run: "click" },
        { trigger: ".o_form_view .o_field_widget[name='partner_id'] input:value(Lead Customer)" },
        { trigger: ".o_form_view .o_field_widget[name='name'] textarea", run: "edit New from phone" },
        { trigger: ".o_form_button_save", run: "click" },
        { trigger: ".o_form_saved" },
    ],
});
