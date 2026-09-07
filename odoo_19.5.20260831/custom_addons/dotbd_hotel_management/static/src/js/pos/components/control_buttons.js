import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";

/**
 * "Charge to room" lives with the other order controls, but it settles the
 * order through a real payment method rather than a side flag.
 *
 * Odoo's own point of sale already has the exact concept this needs: a
 * Customer Account (pay_later) payment method satisfies the till's own
 * paid-in-full check without any cash or card changing hands. Pressing this
 * button adds that payment line for the full amount and jumps straight to
 * the payment screen — the cashier still confirms and prints from there, but
 * never has to separately hunt for a "how do I not take money" button. The
 * server refuses to also post to the folio if a real payment ends up on the
 * same order (models/pos_order.py, _post_to_hotel_folio) — charging the room
 * AND ringing up cash for the same order would bill it twice.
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
        const chargeMethod = (this.pos.config.payment_method_ids || []).find(
            (method) => method.type === "pay_later"
        );
        if (!chargeMethod) {
            this.notification.add(
                _t(
                    "No 'Charge to Room' payment method is set up for this " +
                    "shop yet. An administrator needs to add one under " +
                    "Point of Sale > Configuration > this shop > Payment " +
                    "Methods."
                ),
                { type: "danger" }
            );
            return;
        }
        order.hotel_charge_to_room = true;
        order.addPaymentline(chargeMethod);
        this.pos.navigate("PaymentScreen", { orderUuid: order.uuid });
    },

    onClickClearRoom() {
        this.pos.getOrder()?.clearHotelRoom();
    },
});
