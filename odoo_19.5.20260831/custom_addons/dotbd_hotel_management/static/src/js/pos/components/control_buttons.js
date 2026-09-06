import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";

/**
 * "Charge to room" lives with the other order controls.
 *
 * It is a toggle rather than a payment method because the decision is about
 * where the amount goes, not how it was tendered: the guest signs, the folio
 * takes it, and the room bill settles it at checkout.
 */
patch(ControlButtons.prototype, {
    get showHotelRoomCharge() {
        return Boolean(
            this.pos?.config?.hotel_property_id &&
                this.pos?.config?.hotel_allow_room_charge
        );
    },

    get hotelChargeActive() {
        return Boolean(this.pos?.getOrder()?.hotel_charge_to_room);
    },

    /**
     * Whether the current order is attached to a room.
     *
     * A getter rather than a `pos.` expression in the template: this component's
     * template is rendered in more than one place, and in the popup variant
     * `this.pos` is not set — reaching for it there took the whole point of
     * sale down.
     */
    get hotelRoomAttached() {
        return Boolean(this.pos?.getOrder()?.hotel_booking_id);
    },

    onClickChargeToRoom() {
        const order = this.pos.getOrder();
        if (!order) {
            return;
        }
        if (!order.hotel_booking_id) {
            this.notification.add(
                _t("Attach the order to a room first, from the Rooms screen."),
                { type: "warning" }
            );
            this.pos.navigate("HotelRoomScreen");
            return;
        }
        order.hotel_charge_to_room = !order.hotel_charge_to_room;
        if (order.hotel_charge_to_room) {
            this.notification.add(
                _t(
                    "This order will be added to room %s and settled at checkout.",
                    order.hotel_room_id?.name || order.hotel_booking_id.room_names || "?"
                ),
                { type: "info" }
            );
        }
    },

    onClickClearRoom() {
        this.pos.getOrder()?.clearHotelRoom();
    },
});
