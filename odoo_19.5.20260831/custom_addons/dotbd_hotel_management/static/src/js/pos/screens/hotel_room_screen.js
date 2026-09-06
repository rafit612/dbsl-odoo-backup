import { Component, proxy, signal } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";
import { _t } from "@web/core/l10n/translation";

/**
 * The room screen.
 *
 * A grid of rooms grouped by floor, not a drag-and-drop canvas. The restaurant
 * floor plan exists because tables move; hotel rooms do not, and a waiter
 * needs three facts about a room — is someone in it, who, and what does their
 * package cover — which a card shows better than a map.
 *
 * Guest search is here too, because the common case at a till is a guest who
 * cannot remember their room number but knows the mobile they booked with.
 */
export class HotelRoomScreen extends Component {
    static template = "dotbd_hotel_management.HotelRoomScreen";
    static storeOnOrder = false;
    static props = {};

    // Two-way bound inputs need signals: `t-model` requires something with a
    // `.set`, which a plain property on a reactive object does not have.
    query = signal("");
    showOccupiedOnly = signal(false);

    setup() {
        this.pos = usePos();
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this.state = proxy({
            selectedFloorId: null,
            searchResults: null,
            searching: false,
        });
    }

    get floors() {
        const floors = this.pos.models["hotel.floor"].getAll();
        return floors.slice().sort((a, b) => (a.number ?? 0) - (b.number ?? 0));
    }

    get rooms() {
        let rooms = this.pos.models["hotel.room"].getAll();
        if (this.state.selectedFloorId) {
            rooms = rooms.filter((r) => r.floor_id?.id === this.state.selectedFloorId);
        }
        if (this.showOccupiedOnly()) {
            rooms = rooms.filter((r) => r.isOccupied);
        }
        return rooms
            .slice()
            .sort((a, b) => String(a.name).localeCompare(String(b.name), undefined, { numeric: true }));
    }

    get roomsByFloor() {
        const grouped = new Map();
        for (const room of this.rooms) {
            const key = room.floor_id?.id ?? 0;
            if (!grouped.has(key)) {
                grouped.set(key, { floor: room.floor_id, rooms: [] });
            }
            grouped.get(key).rooms.push(room);
        }
        return [...grouped.values()].sort(
            (a, b) => (a.floor?.number ?? 0) - (b.floor?.number ?? 0)
        );
    }

    get occupiedCount() {
        return this.pos.models["hotel.room"].filter((r) => r.isOccupied).length;
    }

    statusClass(room) {
        return (
            {
                occupied: "o_hotel_pos_room--occupied",
                reserved: "o_hotel_pos_room--reserved",
                available: "o_hotel_pos_room--available",
                ready: "o_hotel_pos_room--available",
                dirty: "o_hotel_pos_room--dirty",
                cleaning: "o_hotel_pos_room--dirty",
                blocked: "o_hotel_pos_room--blocked",
                out_of_order: "o_hotel_pos_room--blocked",
            }[room.status] || ""
        );
    }

    selectFloor(floorId) {
        this.state.selectedFloorId = floorId;
    }

    /**
     * Attach the current order to a room and go back to selling.
     *
     * Refuses on an empty room rather than silently doing nothing: the cashier
     * has almost certainly misread the number, and telling them so is faster
     * than letting them wonder why the button did not work.
     */
    async selectRoom(room) {
        const order = this.pos.getOrder();
        if (!order) {
            this.pos.addNewOrder();
        }
        if (!room.isOccupied) {
            this.notification.add(
                _t(
                    "Room %s is %s, so there is no guest to charge. Take payment at the till instead.",
                    room.name,
                    room.statusLabel.toLowerCase()
                ),
                { type: "warning" }
            );
            return;
        }
        const booking = room.booking;
        if (!booking) {
            this.notification.add(
                _t("Room %s has no checked-in booking loaded. Ask the front desk.", room.name),
                { type: "warning" }
            );
            return;
        }

        this.pos.getOrder().setHotelRoom(room);
        const entitlements = room.entitlements;
        if (entitlements.length) {
            this.notification.add(
                _t(
                    "%s: %s complimentary item(s) available today.",
                    booking.guest_name,
                    entitlements.length
                ),
                { type: "info" }
            );
        }
        this.pos.navigate("ProductScreen", {
            orderUuid: this.pos.selectedOrderUuid,
        });
    }

    /** Look the guest up on the server: room number, name, or mobile. */
    async searchGuest() {
        const query = this.query().trim();
        if (!query) {
            this.state.searchResults = null;
            return;
        }
        this.state.searching = true;
        try {
            this.state.searchResults = await this.orm.call(
                "pos.order",
                "hotel_search_guest",
                [query, this.pos.config.id]
            );
            if (!this.state.searchResults.length) {
                this.notification.add(
                    _t("No checked-in guest matches '%s'.", query),
                    { type: "warning" }
                );
            }
        } finally {
            this.state.searching = false;
        }
    }

    onSearchKeydown(ev) {
        if (ev.key === "Enter") {
            this.searchGuest();
        }
    }

    clearSearch() {
        this.query.set("");
        this.state.searchResults = null;
    }

    /** Attach the order to a booking found by search. */
    selectSearchResult(result) {
        const booking = this.pos.models["hotel.booking"].get(result.booking_id);
        if (!booking) {
            this.notification.add(
                _t("That booking is not loaded on this till. Reload the session."),
                { type: "warning" }
            );
            return;
        }
        if (!this.pos.getOrder()) {
            this.pos.addNewOrder();
        }
        const room = result.room_ids?.length
            ? this.pos.models["hotel.room"].get(result.room_ids[0])
            : null;
        this.pos.getOrder().setHotelBooking(booking, room);
        this.pos.navigate("ProductScreen", {
            orderUuid: this.pos.selectedOrderUuid,
        });
    }

    back() {
        this.pos.navigate("ProductScreen", {
            orderUuid: this.pos.selectedOrderUuid,
        });
    }
}

registry.category("pos_pages").add("HotelRoomScreen", {
    name: "HotelRoomScreen",
    component: HotelRoomScreen,
    route: `/pos/ui/${odoo.pos_config_id}/hotel-rooms`,
    params: {},
});
