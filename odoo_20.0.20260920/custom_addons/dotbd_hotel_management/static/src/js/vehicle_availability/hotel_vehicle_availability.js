/** @odoo-module **/

import { Component, onWillStart, proxy, usePlugin } from "@odoo/owl";
import { ActionPlugin, standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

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
 * The vehicle board: two readings of the same schedule, the same shape as
 * the room availability board.
 *
 * "By month" answers which vehicle has a free day within the next 30; "by
 * day" answers the question that actually matters when a guest wants a car —
 * a day is not one slot, and 5am-to-noon booked does not mean 2pm-to-8pm is.
 * The month grid is deliberately coarse (free / partial / full / blocked) —
 * resolving "partial" into real hours is what the day view is for, not a
 * second thing the month grid tries to also be.
 */
export class HotelVehicleAvailability extends Component {
    static template = "dotbd_hotel_management.HotelVehicleAvailability";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);

        const today = toIso(new Date());
        this.state = proxy({
            loading: true,
            mode: "month", // "month" | "day"
            data: null,
            gridFrom: today,
            day: today,
        });

        onWillStart(async () => {
            await this.load();
        });
    }

    async load() {
        this.state.loading = true;
        try {
            if (this.state.mode === "month") {
                this.state.data = await this.orm.call(
                    "hotel.vehicle.availability", "get_vehicle_grid",
                    [this.state.gridFrom, 30]
                );
            } else {
                this.state.data = await this.orm.call(
                    "hotel.vehicle.availability", "get_day_schedule",
                    [this.state.day]
                );
            }
        } finally {
            this.state.loading = false;
        }
    }

    shiftGrid(days) {
        this.state.gridFrom = addDays(this.state.gridFrom, days);
        this.load();
    }

    resetGrid() {
        this.state.gridFrom = toIso(new Date());
        this.load();
    }

    openDay(dateIso) {
        this.state.day = dateIso;
        this.state.mode = "day";
        this.load();
    }

    backToMonth() {
        this.state.mode = "month";
        this.load();
    }

    shiftDay(delta) {
        this.state.day = addDays(this.state.day, delta);
        this.load();
    }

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

    cellClass(date) {
        const classes = ["o_hotel_vav_cell"];
        if (date.is_weekend) classes.push("o_hotel_vav_cell--weekend");
        if (date.is_today) classes.push("o_hotel_vav_cell--today");
        return classes.join(" ");
    }

    // ------------------------------------------------------------------
    // Day view: absolute-positioned slots over a 24-hour track
    // ------------------------------------------------------------------
    slotStyle(slot) {
        const left = (slot.from_hour / 24) * 100;
        const width = Math.max(((slot.to_hour - slot.from_hour) / 24) * 100, 0.5);
        return `left:${left}%;width:${width}%;`;
    }

    slotTitle(slot) {
        return `${slot.label}${slot.guest ? " — " + slot.guest : ""} (${slot.from}–${slot.to})`;
    }

    onSlotClick(slot) {
        if (slot.kind === "request" && slot.id) {
            this.openRequest(slot.id);
        }
    }

    async openRequest(id) {
        const action = await this.orm.call(
            "hotel.vehicle.availability", "action_open_request", [id]
        );
        this.action.doAction(action, { onClose: () => this.load() });
    }

    /** A click on empty track books that hour onward, for one hour by default. */
    onTrackClick(vehicle, ev) {
        // A click on a slot bubbles here too even though the slot's own
        // handler stops propagation — defence in depth rather than trusting
        // that alone, since a click landing on an existing slot must never
        // also silently kick off a "book this hour" navigation racing the
        // "open this request" one.
        if (ev.target.closest(".o_hotel_vav_slot")) {
            return;
        }
        const rect = ev.currentTarget.getBoundingClientRect();
        const fraction = (ev.clientX - rect.left) / rect.width;
        const hour = Math.max(0, Math.min(23, Math.floor(fraction * 24)));
        this.book(vehicle.id, hour, hour + 1);
    }

    async book(vehicleId, fromHour, toHour) {
        const action = await this.orm.call(
            "hotel.vehicle.availability", "action_book_vehicle",
            [vehicleId, this.state.day, fromHour, toHour]
        );
        this.action.doAction(action, { onClose: () => this.load() });
    }

    get hourMarks() {
        const marks = [];
        for (let h = 0; h <= 24; h += 3) {
            marks.push({ hour: h, left: (h / 24) * 100 });
        }
        return marks;
    }
}

registry.category("actions").add("hotel_vehicle_availability", HotelVehicleAvailability);
