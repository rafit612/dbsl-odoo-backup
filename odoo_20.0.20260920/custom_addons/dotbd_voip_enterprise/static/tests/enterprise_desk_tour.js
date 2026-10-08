import { registry } from "@web/core/registry";

registry.category("web_tour.tours").add("dotbd_voip_enterprise_desk", {
    steps: () => [
        { trigger: ".o_field_phone input", run: "click" },
        { trigger: ".o_field_phone .o_phone_form_link", run: "click" },
        { trigger: ".o_notification:contains(Pick up your desk phone)" },
        {
            // Only Enterprise's softphone: our systray icon and window are gone.
            trigger: "body",
            run: () => {
                if (document.querySelector(".o_dotbd_voip_systray, .o_dotbd_softphone")) {
                    throw new Error("The Community softphone is still loaded next to Enterprise's.");
                }
            },
        },
    ],
});
