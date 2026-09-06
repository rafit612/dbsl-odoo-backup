import { registry } from "@web/core/registry";
import * as Chrome from "@point_of_sale/../tests/pos/tours/utils/chrome_util";
import * as Dialog from "@point_of_sale/../tests/generic_helpers/dialog_util";
import * as ProductScreen from "@point_of_sale/../tests/pos/tours/utils/product_screen_util";

/**
 * The point of sale room screen, driven in a real browser.
 *
 * This is the only way to prove the OWL template inheritance works. The
 * navbar button, the "charge to room" control and the receipt line are all
 * added with `t-inherit` xpaths that are applied *client side*: a wrong
 * expression produces a console error and a missing button, and every
 * server-side check still passes. Asserting the button is on screen is the
 * assertion that matters here.
 *
 * Product-screen steps are built with core's own `ProductScreenTour` helpers
 * (`clickDisplayedProduct`, `selectedOrderlineHas`) rather than hand-written
 * selectors, because the product card and orderline markup is core's to
 * change and has already changed once between Odoo versions in this codebase.
 */
/**
 * Note on `.flat()`: POS helpers such as `Chrome.startPoS()` return an *array*
 * of steps, not a single step, so the list has to be flattened. Core does the
 * same. Omitting it fails schema validation with a confusing
 * `steps > N > trigger: value is not a string`.
 */
registry.category("web_tour.tours").add("hotel_pos_room_tour", {
    steps: () => [
        Chrome.startPoS(),
        Dialog.confirm("Open Register"),
        {
            content: "The hotel room button was injected into the navbar",
            trigger: ".o_hotel_pos_navbar_btn",
            run: "click",
        },
        {
            content: "The room screen opens",
            trigger: ".o_hotel_pos_screen",
        },
        {
            content: "Rooms are grouped under their floor",
            trigger: ".o_hotel_pos_screen h6:contains(Tour Floor)",
        },
        {
            content: "The occupied room shows the guest in it",
            trigger: ".o_hotel_pos_room:contains(901):contains(Tour Guest)",
        },
        {
            content: "And advertises what their package covers today",
            trigger: ".o_hotel_pos_room:contains(901):contains(included)",
        },
        {
            content: "A vacant room is styled as available",
            trigger: ".o_hotel_pos_room--available:contains(902)",
        },
        {
            content: "Attach the order to the occupied room",
            trigger: ".o_hotel_pos_room:contains(901)",
            run: "click",
        },
        {
            content: "We are taken to the product screen to sell",
            trigger: ".product-screen",
        },
        {
            content: "The navbar button now shows the attached room number",
            trigger: ".o_hotel_pos_navbar_btn:contains(901)",
        },
        ProductScreen.clickDisplayedProduct("Tour Breakfast"),
        {
            // Written against orderline.xml's actual markup rather than the
            // core `Order.hasLine({discount: ...})` helper: in this snapshot
            // that helper targets a `.discount.em` class that does not exist
            // in the current template (discount renders inside
            // `.info-list .price-per-unit`), so it would never match.
            content:
                "The entitlement is applied as a full discount, not silently dropped",
            trigger:
                ".orderline:has(.product-name:contains('Tour Breakfast'))" +
                ":has(.info-list .price-per-unit:contains('100% '))",
        },
    ].flat(),
});

/**
 * Guest lookup by mobile number.
 *
 * The common case at a till is a guest who cannot remember their room number
 * but knows the number they booked with.
 */
registry.category("web_tour.tours").add("hotel_pos_guest_search_tour", {
    steps: () => [
        Chrome.startPoS(),
        Dialog.confirm("Open Register"),
        {
            trigger: ".o_hotel_pos_navbar_btn",
            run: "click",
        },
        {
            content: "Search by the mobile the guest booked with",
            trigger: ".o_hotel_pos_screen input[placeholder*='Room number']",
            run: "edit 01799999999",
        },
        {
            trigger: '.o_hotel_pos_screen .input-group button:has([data-icon="search"])',
            run: "click",
        },
        {
            content: "The guest is found and their room shown",
            trigger: ".o_hotel_pos_result:contains(Tour Guest):contains(901)",
        },
        {
            content: "Selecting them attaches the order",
            trigger: ".o_hotel_pos_result:contains(Tour Guest)",
            run: "click",
        },
        {
            trigger: ".product-screen",
        },
        {
            content: "The order carries the room",
            trigger: ".o_hotel_pos_navbar_btn:contains(901)",
        },
    ].flat(),
});
