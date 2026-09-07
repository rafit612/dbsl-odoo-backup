import { patch } from "@web/core/utils/patch";
import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";

/**
 * "Charge to Room" is a real pos.payment.method (pay_later), so unless it is
 * hidden here it sits in the same list as Card and Cash on every order —
 * including a dine-in table or a walk-in sale with no guest attached. Nothing
 * on the payment screen itself would then stop a cashier from picking it and
 * getting stuck: the order has no room, so no partner, so core POS refuses to
 * validate a pay_later payment with no customer on it.
 *
 * The fix is to never offer it in the first place except on an order that is
 * already attached to a room — which only happens through the Rooms screen,
 * where picking a room also links the guest automatically
 * (pos_order.js: setHotelRoom / setHotelBooking).
 */
patch(PaymentScreen.prototype, {
    get configPaymentMethods() {
        const methods = super.configPaymentMethods;
        const order = this.currentOrder;
        const hasRoom = Boolean(order?.hotel_room_id || order?.hotel_booking_id);
        if (hasRoom) {
            return methods;
        }
        return methods.filter((pm) => !pm.is_hotel_room_charge);
    },
});
