import { registry } from "@web/core/registry";
import { Base } from "@point_of_sale/app/models/related_models";

/**
 * A room, as the till sees it.
 *
 * Only what a cashier needs: the number, the state, who is in it, and what the
 * guest's package already covers.
 */
export class HotelRoom extends Base {
    static pythonModel = "hotel.room";

    get isOccupied() {
        return this.status === "occupied";
    }

    /** The live booking for this room, resolved from the loaded bookings. */
    get booking() {
        if (this.current_booking_id) {
            return this.current_booking_id;
        }
        return this.models["hotel.booking"].find(
            (b) => b.state === "checked_in" && b.room_ids?.some((r) => r.id === this.id)
        );
    }

    get guestName() {
        return this.current_guest_name || this.booking?.guest_name || "";
    }

    /** Entitlements granted to this room's guest for today. */
    get entitlements() {
        const booking = this.booking;
        if (!booking) {
            return [];
        }
        return this.models["hotel.entitlement"].filter(
            (e) =>
                e.booking_id?.id === booking.id &&
                ["available", "partially_used"].includes(e.state)
        );
    }

    get statusLabel() {
        return (
            {
                available: "Available",
                ready: "Ready",
                reserved: "Reserved",
                occupied: "Occupied",
                dirty: "Awaiting cleaning",
                cleaning: "Being cleaned",
                blocked: "Blocked",
                out_of_order: "Out of order",
            }[this.status] || this.status
        );
    }
}

registry.category("pos_available_models").add(HotelRoom.pythonModel, HotelRoom);
