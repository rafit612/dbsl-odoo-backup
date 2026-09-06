import { registry } from "@web/core/registry";

/**
 * The availability board, driven in a real browser.
 *
 * Exists because nothing else in the suite can see this screen. It is an OWL
 * client action, so its whole surface — the signals API, the template's
 * `this.` prefixes, the sticky grid, the click-to-click range — lives client
 * side and renders identically fine on a server that never executes it. Every
 * OWL bug in this module so far (useState not existing, bare template member
 * references, self-closing tags in an innerHTML string) passed the Python
 * suite and failed the moment a browser touched it.
 *
 * The steps therefore assert on rendered structure and on the *result* of
 * interacting, not on elements merely existing.
 */
registry.category("web_tour.tours").add("hotel_availability_tour", {
    url: "/odoo/action-dotbd_hotel_management.action_hotel_availability",
    steps: () => [
        {
            content: "The board loaded and named the property",
            trigger: ".o_hotel_availability h2:contains(Tour Board Resort)",
        },
        {
            content: "The room column rendered its rows",
            trigger: ".o_hotel_av_grid .o_hotel_av_roomhead:contains(701)",
        },
        {
            content: "The nights rendered as columns with weekday headers",
            trigger: ".o_hotel_av_grid .o_hotel_av_dayhead .o_hotel_av_dow",
        },
        {
            content: "A free night is painted as free",
            trigger: ".o_hotel_av_grid td.o_hotel_av_cell--free",
        },
        {
            content: "The booked nights of the seeded reservation are painted booked",
            trigger: ".o_hotel_av_grid td.o_hotel_av_cell--booked",
        },
        // --- click-to-click range selection -----------------------------
        {
            content: "Click a free night to anchor the stay",
            trigger: ".o_hotel_av_grid tr:has(.o_hotel_av_roomhead:contains(702)) td.o_hotel_av_cell--free:first",
            run: "click",
        },
        {
            content: "The board says it is now waiting for the last night",
            trigger: ".o_hotel_availability .alert-primary:contains(now click the last night)",
        },
        {
            content: "The anchored night is marked",
            trigger: ".o_hotel_av_grid td.o_hotel_av_cell--anchor",
        },
        {
            content: "Click a later free night to close the range",
            trigger: ".o_hotel_av_grid tr:has(.o_hotel_av_roomhead:contains(702)) td.o_hotel_av_cell--candidate.o_hotel_av_cell--free:first",
            run: "click",
        },
        {
            content: "A booking form opened instead of an empty one — the room "
                + "the board was clicked on is already on it",
            trigger: ".o_form_view .o_field_widget[name='line_ids'] td:contains(702)",
        },
        {
            content: "And the guest is what is left to fill in",
            trigger: ".o_form_view .o_field_widget[name='guest_name']",
        },
        {
            content: "Leave without saving",
            trigger: ".o_form_view .o_form_button_cancel, .o_control_panel .o_form_button_cancel",
            run: "click",
        },
        // --- by-date mode -----------------------------------------------
        {
            content: "Switch to picking by date",
            trigger: ".o_hotel_availability button:contains(By date)",
            run: "click",
        },
        {
            content: "The stay form appears",
            trigger: ".o_hotel_availability input#av_from",
        },
        {
            content: "Rooms free for the stay are offered as cards",
            trigger: ".o_hotel_av_roomcard--free .badge:contains(Free)",
        },
        {
            content: "Booking from a card opens a prefilled booking too",
            trigger: ".o_hotel_av_roomcard--free button:contains(Book)",
            run: "click",
        },
        {
            content: "The booking form knows the room",
            trigger: ".o_form_view .o_field_widget[name='line_ids'] td:contains(70)",
        },
    ],
});
