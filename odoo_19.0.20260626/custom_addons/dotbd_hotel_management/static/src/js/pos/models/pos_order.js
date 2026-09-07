import { PosOrder } from "@point_of_sale/app/models/pos_order";
import { patch } from "@web/core/utils/patch";

/**
 * Room charging, client side.
 *
 * Attaching an order to a room only records intent. The folio lines and the
 * entitlement consumption are written server side when the order is saved,
 * because a till that loses its network mid-service must not be the thing that
 * decides whether a guest was charged or handed a second free breakfast.
 */
patch(PosOrder.prototype, {
    setHotelRoom(room) {
        this.hotel_room_id = room || false;
        const booking = room?.booking;
        this.hotel_booking_id = booking || false;
        if (booking?.partner_id && !this.partner_id) {
            this.setPartner(booking.partner_id);
        }
        this.applyHotelEntitlements();
    },

    setHotelBooking(booking, room = null) {
        this.hotel_booking_id = booking || false;
        this.hotel_room_id = room || false;
        if (booking?.partner_id && !this.partner_id) {
            this.setPartner(booking.partner_id);
        }
        this.applyHotelEntitlements();
    },

    clearHotelRoom() {
        this.hotel_room_id = false;
        this.hotel_booking_id = false;
        this.hotel_charge_to_room = false;
        for (const line of this.lines) {
            if (line.hotel_entitlement_id) {
                line.hotel_entitlement_id = false;
                line.discount = 0;
            }
        }
    },

    get hotelRoomLabel() {
        return this.hotel_room_id?.name || "";
    },

    get canChargeToRoom() {
        return Boolean(this.config.hotel_allow_room_charge && this.hotel_booking_id);
    },

    /**
     * Discount the lines the guest's package already covers.
     *
     * Matched per product against today's remaining entitlements, and what this
     * order has already claimed is tracked, so two breakfasts on one ticket do
     * not both claim the single entitlement that exists. Called both when the
     * room is attached (covers lines already on the order) and, via the
     * `pos_store.js` patch, every time a new line is added afterward — the
     * guest is usually picked before anything is ordered, so the second call
     * site is the one that matters in practice.
     */
    applyHotelEntitlements() {
        if (!this.config.hotel_apply_entitlements) {
            return;
        }
        const booking = this.hotel_booking_id;
        if (!booking) {
            return;
        }

        const available = this.models["hotel.entitlement"].filter(
            (e) =>
                e.booking_id?.id === booking.id &&
                ["available", "partially_used"].includes(e.state)
        );

        const claimed = {};
        for (const line of this.lines) {
            if (line.hotel_entitlement_id) {
                claimed[line.hotel_entitlement_id.id] =
                    (claimed[line.hotel_entitlement_id.id] || 0) + line.qty;
            }
        }

        for (const line of this.lines) {
            if (line.hotel_entitlement_id) {
                continue;
            }
            const match = available.find((e) => {
                if (e.product_id?.id !== line.product_id?.id) {
                    return false;
                }
                return e.qty_remaining - (claimed[e.id] || 0) > 0;
            });
            if (!match) {
                continue;
            }
            line.hotel_entitlement_id = match;
            line.discount = match.discount_percent;
            claimed[match.id] = (claimed[match.id] || 0) + line.qty;
        }
    },
});
