import { registry } from "@web/core/registry";

/**
 * Sets a native date input.
 *
 * The `edit` helper drives hoot's date handling and expects a Date object, so
 * it throws on a plain `<input type="date">`. Assigning the value and firing a
 * change event is what a browser does anyway, and it exercises our own
 * Interaction listener at the same time.
 */
function setDate(selector, value, content) {
    return {
        content,
        trigger: selector,
        async run(helpers) {
            const el = helpers.anchor;
            el.value = value;
            el.dispatchEvent(new Event("input", { bubbles: true }));
            el.dispatchEvent(new Event("change", { bubbles: true }));
        },
    };
}

/**
 * The public booking funnel, driven in a real browser.
 *
 * Exists because the interesting failures on these pages are invisible to the
 * server: a `t-esc` that renders nothing, a JavaScript-style expression in a
 * QWeb attribute, an interaction that never binds. All of those return HTTP
 * 200 with a page that looks structurally right and is quietly useless.
 *
 * The tour therefore asserts on *values* — the per-night rates and the total —
 * rather than merely on elements existing.
 */
registry.category("web_tour.tours").add("hotel_website_booking_tour", {
    url: "/hotel",
    steps: () => [
        {
            content: "The landing page names the property",
            trigger: "h1:contains(Test Tour Resort)",
        },
        // Regression guard for a real bug: the popup's HTML was built with
        // self-closing "<i .../>" tags, which the browser's HTML parser
        // does not close, silently nesting the whole calendar inside one
        // icon and collapsing it to nothing. A page load with 0 failures
        // does not catch that — only actually looking at the rendered
        // structure does.
        {
            content: "Open the calendar by clicking the arrival field",
            trigger: ".o_hotel_search input[name='date_from']",
            run: "click",
        },
        {
            content: "The weekday header row rendered, not just an icon",
            trigger: ".o_hotel_calendar_popup .o_hotel_cal_weekday:contains(Sun)",
        },
        {
            content: "At least one bookable day cell rendered in the grid",
            trigger: ".o_hotel_calendar_popup .o_hotel_calendar_grid .o_hotel_cal_day.available, "
                + ".o_hotel_calendar_popup .o_hotel_calendar_grid .o_hotel_cal_day.limited",
        },
        {
            content: "Close the popup without picking a date here — the actual "
                + "test date is decades out, far beyond what clicking through "
                + "months in the UI could reach",
            trigger: "body",
            run() {
                document.activeElement.blur();
                document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
            },
        },
        {
            content: "The popup closed",
            trigger: "body:not(:has(.o_hotel_calendar_popup))",
        },
        // A keyboard-only pass: the date field must be reachable and
        // operable without a mouse, because it briefly was not (the field
        // was made read-only, with nothing put in place of typing). Opening
        // via Enter, landing focus inside the grid, and selecting a day via
        // Enter again is the whole path a keyboard or screen-reader user has.
        {
            content: "Open the calendar with the keyboard, not a click",
            trigger: ".o_hotel_search input[name='date_from']",
            run(helpers) {
                helpers.anchor.focus();
                helpers.anchor.dispatchEvent(
                    new KeyboardEvent("keydown", { key: "Enter", bubbles: true }),
                );
            },
        },
        {
            content: "Opening the popup moved focus onto a day cell, not nowhere",
            trigger: ".o_hotel_calendar_popup .o_hotel_cal_day:focus",
        },
        {
            content: "Selecting a day with the keyboard sets the field, the same "
                + "as a click would",
            trigger: ".o_hotel_calendar_popup .o_hotel_cal_day:focus",
            run(helpers) {
                helpers.anchor.dispatchEvent(
                    new KeyboardEvent("keydown", { key: "Enter", bubbles: true }),
                );
            },
        },
        {
            // ".value" is a live DOM property, not a reflected HTML
            // attribute, so it cannot be asserted via a plain CSS selector
            // trigger — the popup advancing to "departure" is driven by
            // that same arrivalEl.value being set (see selectDay() /
            // pickingArrival), so it is the observable proof the keyboard
            // selection actually reached the field, not just the popup.
            content: "Selecting a day with the keyboard set the field: the "
                + "popup re-rendered itself asking for departure, not arrival",
            trigger: ".o_hotel_calendar_popup .o_hotel_cal_subtitle:contains(departure)",
        },
        {
            content: "Reset for the real test date via Escape",
            trigger: "body",
            run() {
                document.activeElement.blur();
                document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
            },
        },
        {
            content: "The popup closed",
            trigger: "body:not(:has(.o_hotel_calendar_popup))",
        },
        setDate(
            ".o_hotel_search input[name='date_from']",
            "2099-01-02",
            "Choose an arrival date",
        ),
        {
            content: "Our interaction pushed the departure minimum forward a night",
            trigger: ".o_hotel_search input[name='date_to'][min='2099-01-03']",
        },
        setDate(
            ".o_hotel_search input[name='date_to']",
            "2099-01-04",
            "Choose a departure date",
        ),
        {
            content: "Search for availability",
            trigger: ".o_hotel_search button[type='submit']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The room type is offered",
            trigger: ".card:contains(Tour Sea View)",
        },
        {
            content: "The offer name from the rate plan is shown",
            trigger: ".badge:contains(Tour Offer)",
        },
        {
            content: "Open the nightly breakdown",
            trigger: "details summary:contains(Rate per night)",
            run: "click",
        },
        {
            content: "First night renders a real number, not a blank",
            trigger: "details:contains(6,000)",
        },
        {
            content: "Second night is priced differently",
            trigger: "details:contains(5,000)",
        },
        {
            content: "The stay total is the sum of the two nights",
            trigger: ".card:contains(11,000)",
        },
        {
            content: "Start booking",
            trigger: ".card:contains(Tour Sea View) button:contains(Book)",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The booking form renders the configured fields",
            trigger: "form input[name='guest_name']",
            run: "edit Tour Guest",
        },
        {
            trigger: "form input[name='guest_mobile']",
            run: "edit 01711111111",
        },
        {
            trigger: "form input[name='guest_email']",
            run: "edit tour.guest@example.com",
        },
        {
            content: "A field configured as hidden is absent from the form",
            trigger: "form:not(:has(input[name='arrival_flight']))",
        },
        {
            content: "The summary repeats the arithmetic the guest was quoted",
            trigger: ".card:contains(Your Stay):contains(11,000)",
        },
        {
            content: "The advance is stated before they commit",
            trigger: ".alert:contains(payable now)",
        },
        {
            content: "Accept the terms",
            trigger: "input#accept_terms",
            run: "click",
        },
        {
            content: "Submit the booking",
            trigger: "form button[type='submit']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The guest lands on the deposit page for their reservation",
            trigger: "h2:contains(Almost There)",
        },
        {
            content: "The amount payable now is shown",
            trigger: "td:contains(Payable now)",
        },
        // Regression guard: "Due on arrival" used booking.balance_due, which
        // is amount_total - amount_paid. Nothing is paid yet at this point in
        // the flow, so it silently repeated the Total (11,000) instead of
        // what is left once the 50% advance below is paid (5,500).
        {
            content: "Due on arrival is the remainder after the advance, "
                + "not the full total repeated",
            trigger: "tr:has(td:contains(Due on arrival)):contains(5,500)",
        },
        {
            content: "And a payment link is offered",
            trigger: "a:contains(Pay the Advance)",
        },
    ],
});

/**
 * The cancellation request path.
 *
 * Asserts the thing that matters: the guest must supply a contact detail as
 * well as the reference, and a wrong pairing is refused rather than cancelling
 * somebody else's holiday.
 */
registry.category("web_tour.tours").add("hotel_website_cancel_tour", {
    url: "/hotel/cancel",
    steps: () => [
        {
            content: "The cancellation form is public",
            trigger: "form input[name='reference']",
            run: "edit TOUR/NOPE/00000",
        },
        {
            trigger: "form input[name='contact']",
            run: "edit 01700000000",
        },
        {
            trigger: "form button[type='submit']",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "An unknown reference is refused, not silently accepted",
            trigger: ".alert-warning:contains(No reservation matches)",
        },
    ],
});
