/** @odoo-module **/

import { Component, onWillStart, proxy, usePlugin } from "@odoo/owl";
import { ActionPlugin, standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { NotificationPlugin } from "@web/core/notifications/notification_plugin";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const CELL_LABELS = {
    free: "Available",
    reserved: "Reserved (deposit pending)",
    booked: "Booked",
    occupied: "In house",
    blocked: "Blocked",
};

function toIso(dateObj) {
    const y = dateObj.getFullYear();
    const m = String(dateObj.getMonth() + 1).padStart(2, "0");
    const d = String(dateObj.getDate()).padStart(2, "0");
    return `${y}-${m}-${d}`;
}

function addDays(iso, n) {
    const d = new Date(`${iso}T00:00:00`);
    d.setDate(d.getDate() + n);
    return toIso(d);
}

/**
 * The availability board.
 *
 * Two modes over one dataset, because the desk asks the question both ways
 * round: "by room" lays the quarter out as rooms x nights so a gap between two
 * bookings is visible, and "by date" takes a stay and answers which rooms can
 * hold it. Either way the end of the journey is the same — click through to a
 * booking that already knows the room and the dates, rather than retyping them
 * into an empty form.
 *
 * Drag-select is deliberately absent. Selling a stay by sweeping across a grid
 * reads well in a demo and misfires constantly on a touchpad at a busy desk;
 * clicking a start night and then an end night is two deliberate actions and
 * cannot half-happen.
 */
export class HotelAvailability extends Component {
    static template = "dotbd_hotel_management.HotelAvailability";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.notification = usePlugin(NotificationPlugin);

        const today = toIso(new Date());
        this.state = proxy({
            loading: true,
            mode: "room", // "room" | "date"
            data: null,
            propertyId: null,
            roomTypeId: null,
            floorId: null,
            // by room
            gridFrom: today,
            gridDays: 92,
            monthOffset: 0,
            // by date
            dateFrom: today,
            dateTo: addDays(today, 1),
            adults: 2,
            children: 0,
            // pending click-to-click range inside the grid
            pending: null, // {roomId, from}
        });

        onWillStart(async () => {
            await this.load();
        });
    }

    // ------------------------------------------------------------------
    // Loading
    // ------------------------------------------------------------------
    async load() {
        this.state.loading = true;
        try {
            if (this.state.mode === "room") {
                this.state.data = await this.orm.call(
                    "hotel.availability",
                    "get_room_grid",
                    [
                        this.state.propertyId,
                        this.state.gridFrom,
                        this.state.gridDays,
                        this.state.roomTypeId,
                        this.state.floorId,
                    ]
                );
            } else {
                this.state.data = await this.orm.call(
                    "hotel.availability",
                    "get_free_rooms",
                    [
                        this.state.propertyId,
                        this.state.dateFrom,
                        this.state.dateTo,
                        this.state.roomTypeId,
                        this.state.floorId,
                        this.state.adults,
                        this.state.children,
                    ]
                );
            }
            if (this.state.data?.property_id) {
                this.state.propertyId = this.state.data.property_id;
            }
        } finally {
            this.state.loading = false;
        }
    }

    async setMode(mode) {
        if (this.state.mode === mode) {
            return;
        }
        this.state.mode = mode;
        this.state.pending = null;
        await this.load();
    }

    // ------------------------------------------------------------------
    // Filters
    // ------------------------------------------------------------------
    onPropertyChange(ev) {
        const id = parseInt(ev.target.value, 10);
        this.state.propertyId = Number.isNaN(id) ? null : id;
        // Room type and floor belong to the old property; keep neither.
        this.state.roomTypeId = null;
        this.state.floorId = null;
        this.load();
    }

    onRoomTypeChange(ev) {
        const id = parseInt(ev.target.value, 10);
        this.state.roomTypeId = Number.isNaN(id) ? null : id;
        this.load();
    }

    onFloorChange(ev) {
        const id = parseInt(ev.target.value, 10);
        this.state.floorId = Number.isNaN(id) ? null : id;
        this.load();
    }

    onDateFromChange(ev) {
        this.state.dateFrom = ev.target.value;
        if (this.state.dateTo <= this.state.dateFrom) {
            this.state.dateTo = addDays(this.state.dateFrom, 1);
        }
        this.load();
    }

    onDateToChange(ev) {
        this.state.dateTo = ev.target.value;
        this.load();
    }

    onAdultsChange(ev) {
        this.state.adults = parseInt(ev.target.value, 10) || 0;
        this.load();
    }

    onChildrenChange(ev) {
        this.state.children = parseInt(ev.target.value, 10) || 0;
        this.load();
    }

    // ------------------------------------------------------------------
    // Grid navigation
    // ------------------------------------------------------------------
    shiftGrid(days) {
        this.state.gridFrom = addDays(this.state.gridFrom, days);
        this.state.pending = null;
        this.load();
    }

    resetGrid() {
        this.state.gridFrom = toIso(new Date());
        this.state.pending = null;
        this.load();
    }

    /** Month bands across the top, so a 92-column grid still says where it is. */
    get monthBands() {
        const bands = [];
        for (const d of this.state.data?.dates || []) {
            const last = bands[bands.length - 1];
            if (last && last.month === d.month) {
                last.span += 1;
            } else {
                bands.push({ month: d.month, span: 1 });
            }
        }
        return bands;
    }

    // ------------------------------------------------------------------
    // Cells
    // ------------------------------------------------------------------
    cellTitle(room, cell, date) {
        const label = CELL_LABELS[cell.status] || cell.status;
        const parts = [`${room.name} · ${date.date} · ${label}`];
        if (cell.guest) {
            parts.push(cell.guest);
        }
        if (cell.reference) {
            parts.push(cell.reference);
        }
        if (cell.reason) {
            parts.push(cell.reason);
        }
        return parts.join(" — ");
    }

    cellClass(room, cell, date) {
        const classes = [`o_hotel_av_cell`, `o_hotel_av_cell--${cell.status}`];
        if (date.is_weekend) {
            classes.push("o_hotel_av_cell--weekend");
        }
        if (date.is_today) {
            classes.push("o_hotel_av_cell--today");
        }
        const pending = this.state.pending;
        if (pending && pending.roomId === room.id) {
            if (date.date === pending.from) {
                classes.push("o_hotel_av_cell--anchor");
            } else if (date.date > pending.from) {
                classes.push("o_hotel_av_cell--candidate");
            }
        }
        return classes.join(" ");
    }

    /**
     * A click means "start here" the first time and "end here" the second.
     *
     * Ending on the same room only: a stay that changes room mid-way is a
     * second line on the booking, and picking it by dragging across two rows
     * would quietly create something the user did not ask for.
     */
    onCellClick(room, cell, date) {
        if (cell.status !== "free") {
            if (cell.booking_id) {
                this.openBooking(cell.booking_id);
            }
            return;
        }
        const pending = this.state.pending;
        if (!pending || pending.roomId !== room.id || date.date <= pending.from) {
            this.state.pending = { roomId: room.id, from: date.date };
            return;
        }
        // Second click is the *last night*, so departure is the morning after.
        this.book(room.id, pending.from, addDays(date.date, 1));
    }

    get pendingLabel() {
        const pending = this.state.pending;
        if (!pending) {
            return "";
        }
        const room = (this.state.data?.rooms || []).find(
            (r) => r.id === pending.roomId
        );
        return `${room ? room.name : ""} from ${pending.from} — now click the last night`;
    }

    clearPending() {
        this.state.pending = null;
    }

    // ------------------------------------------------------------------
    // Actions
    // ------------------------------------------------------------------
    async book(roomId, dateFrom, dateTo) {
        try {
            const action = await this.orm.call(
                "hotel.availability",
                "action_book_room",
                [this.state.propertyId, roomId, dateFrom, dateTo]
            );
            this.state.pending = null;
            this.action.doAction(action, {
                onClose: () => this.load(),
            });
        } catch (error) {
            this.state.pending = null;
            throw error;
        }
    }

    bookFromDateMode(room) {
        this.book(room.id, this.state.dateFrom, this.state.dateTo);
    }

    async openBooking(bookingId) {
        const action = await this.orm.call(
            "hotel.availability",
            "action_open_booking",
            [bookingId]
        );
        this.action.doAction(action, { onClose: () => this.load() });
    }

    money(value) {
        const currency = this.state.data?.currency || "";
        const formatted = (value ?? 0).toLocaleString(undefined, {
            maximumFractionDigits: 0,
        });
        return `${currency}${formatted}`;
    }
}

registry.category("actions").add("hotel_availability", HotelAvailability);
