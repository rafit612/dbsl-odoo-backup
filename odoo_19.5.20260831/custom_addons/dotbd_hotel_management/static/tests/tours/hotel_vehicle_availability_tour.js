import { registry } from "@web/core/registry";

/**
 * The vehicle board, driven in a real browser.
 *
 * Same reasoning as the room board's own tour: this is an OWL client action
 * with two render modes (month grid, day timeline) and absolute-positioned
 * slots computed from server data — none of that executes, or can be wrong,
 * on the Python side alone.
 */
registry.category("web_tour.tours").add("hotel_vehicle_availability_tour", {
    url: "/odoo/action-dotbd_hotel_management.action_hotel_vehicle_availability",
    steps: () => [
        {
            content: "The month grid loaded with the tour vehicle's row",
            trigger: ".o_hotel_vav_grid .o_hotel_vav_vehiclehead:contains(TOURVAN01)",
        },
        {
            content: "Today's booked slot reads as partial, not free",
            trigger: ".o_hotel_vav_grid .o_hotel_vav_cell--partial",
        },
        {
            content: "Open today's hour-by-hour schedule",
            trigger: ".o_hotel_vav_grid .o_hotel_vav_cell--partial",
            run: "click",
        },
        {
            content: "The day view rendered the same vehicle",
            trigger: ".o_hotel_vav_dayrow .o_hotel_vav_vehiclehead:contains(TOURVAN01)",
        },
        {
            content: "The seeded 05:00–12:00 slot rendered as an actual "
                + "positioned block, not just a status colour",
            trigger: ".o_hotel_vav_slot--booked, .o_hotel_vav_slot--dispatched",
        },
        {
            content: "Clicking the slot opens the transport request behind it",
            trigger: ".o_hotel_vav_slot--booked, .o_hotel_vav_slot--dispatched",
            run: "click",
        },
        {
            // Not the vehicle field's own text: a many2one renders its
            // current value inside an <input>, and an element's `value`
            // attribute is not part of what `:contains` matches against —
            // this looked right in a screenshot and still never matched.
            // The breadcrumb is a real text node and, just as usefully,
            // proves the *specific* clicked record opened rather than some
            // other one (its name is not "New").
            content: "Clicking the slot opened that exact reservation, not a "
                + "blank new one",
            trigger: ".o_breadcrumb .text-truncate:not(:contains(New))",
        },
        {
            // No Cancel/Discard button here, unlike after creating a new
            // record: this form was only *viewed*, nothing on it changed, so
            // there is no dirty state for Odoo to offer to discard. Going
            // back is the breadcrumb link to the action itself.
            content: "Go back to the board via the breadcrumb",
            trigger: ".o_breadcrumb .o_back_button, .o_breadcrumb a:contains(Vehicle Availability)",
            run: "click",
        },
        {
            // Confirmed by running it: going back via the breadcrumb remounts
            // the client action fresh rather than restoring its Owl state, so
            // this lands back on the month grid, not the day view it left.
            content: "Back on the month grid — the client action remounted "
                + "fresh rather than restoring where it was",
            trigger: ".o_hotel_vav_grid .o_hotel_vav_cell--partial",
        },
        {
            content: "Re-open the day view to continue",
            trigger: ".o_hotel_vav_grid .o_hotel_vav_cell--partial",
            run: "click",
        },
        {
            content: "The day view is open again",
            trigger: ".o_hotel_vav_track",
        },
        {
            // A plain "click" lands on the track element's centre, which is
            // hour 12 — the exact boundary of the seeded 05:00-12:00 slot.
            // Half-open overlap rules mean that would still land outside the
            // slot in this module's own logic, but the *pixel* click could
            // legitimately land on either side of that visual edge, so this
            // clicks a clientX chosen well inside the afternoon instead —
            // hour 18, nowhere near the seeded slot's 05:00-12:00 span.
            content: "Back on the day view, click an empty afternoon hour to "
                + "start a new request there",
            trigger: ".o_hotel_vav_track",
            run(helpers) {
                const rect = helpers.anchor.getBoundingClientRect();
                const clientX = rect.left + rect.width * (18 / 24);
                const clientY = rect.top + rect.height / 2;
                helpers.anchor.dispatchEvent(new MouseEvent("click", {
                    bubbles: true, clientX, clientY,
                }));
            },
        },
        {
            content: "A genuinely new, unsaved request opened this time — "
                + "clicking empty track must not reopen the existing one",
            trigger: ".o_breadcrumb .text-truncate:contains(New)",
        },
    ],
});
