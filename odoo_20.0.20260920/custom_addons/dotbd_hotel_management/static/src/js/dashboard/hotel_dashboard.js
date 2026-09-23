/** @odoo-module **/

import { Component, onWillStart, proxy, usePlugin } from "@odoo/owl";
import { ActionPlugin, standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

/**
 * The duty manager's screen.
 *
 * Everything comes from one server call. Tiles are clickable because a number
 * on its own is only half useful: "four cancellation requests" is a prompt to
 * go and deal with them, so the tile opens the list already filtered.
 */
export class HotelDashboard extends Component {
    static template = "dotbd_hotel_management.HotelDashboard";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = usePlugin(ActionPlugin);
        this.state = proxy({
            loading: true,
            data: null,
            propertyId: null,
            guestQuery: "",
        });

        onWillStart(async () => {
            await this.load();
        });
    }

    async load(propertyId = null) {
        this.state.loading = true;
        this.state.data = await this.orm.call(
            "hotel.dashboard",
            "get_dashboard_data",
            [propertyId ?? this.state.propertyId]
        );
        this.state.propertyId = this.state.data.property_id ?? null;
        this.state.loading = false;
    }

    onPropertyChange(ev) {
        const id = parseInt(ev.target.value, 10);
        this.load(Number.isNaN(id) ? null : id);
    }

    /** Format an amount with the property's currency, without a full monetary field. */
    money(value) {
        const data = this.state.data;
        if (!data) {
            return value;
        }
        const formatted = (value ?? 0).toLocaleString(undefined, {
            minimumFractionDigits: 0,
            maximumFractionDigits: 0,
        });
        return data.currency_position === "before"
            ? `${data.currency}${formatted}`
            : `${formatted} ${data.currency}`;
    }

    openList(model, domain, name, context) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: name,
            res_model: model,
            view_mode: "list,form",
            views: [
                [false, "list"],
                [false, "form"],
            ],
            domain: domain,
            context: context || {},
        });
    }

    get propertyDomain() {
        return ["property_id", "=", this.state.propertyId];
    }

    async openNewBooking() {
        const action = await this.orm.call(
            "hotel.dashboard",
            "action_new_booking",
            [this.state.propertyId]
        );
        this.action.doAction(action);
    }

    openRoomMap() {
        this.action.doAction("dotbd_hotel_management.action_hotel_room_map");
    }

    openAvailability() {
        this.action.doAction("dotbd_hotel_management.action_hotel_availability");
    }

    openVehicleAvailability() {
        this.action.doAction("dotbd_hotel_management.action_hotel_vehicle_availability");
    }

    openSpaAvailability() {
        this.action.doAction("dotbd_hotel_management.action_hotel_spa_availability");
    }

    openVehicles() {
        this.action.doAction("dotbd_hotel_management.action_hotel_fleet_vehicle");
    }

    openVehicleBlocks() {
        this.openList(
            "hotel.vehicle.block",
            [["state", "=", "active"]],
            "Out of Service"
        );
    }

    onGuestQueryInput(ev) {
        this.state.guestQuery = ev.target.value;
    }

    onGuestQueryKeydown(ev) {
        if (ev.key === "Enter") {
            this.searchGuest();
        }
    }

    async searchGuest() {
        if (!this.state.guestQuery.trim()) {
            return;
        }
        const action = await this.orm.call(
            "hotel.dashboard",
            "action_quick_guest_search",
            [this.state.guestQuery, this.state.propertyId]
        );
        if (action) {
            this.action.doAction(action);
        }
    }

    async quickCheckIn(bookingId) {
        await this.orm.call("hotel.dashboard", "action_quick_check_in", [bookingId]);
        await this.load();
    }

    quickCheckOut(bookingId) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: "Check Out",
            res_model: "hotel.check.out",
            view_mode: "form",
            views: [[false, "form"]],
            target: "new",
            context: { default_booking_id: bookingId },
        }, {
            onClose: () => this.load(),
        });
    }

    openInHouse() {
        this.openList(
            "hotel.booking",
            [this.propertyDomain, ["state", "=", "checked_in"]],
            "In House"
        );
    }

    openArrivals() {
        const today = this.state.data.today;
        this.openList(
            "hotel.booking",
            [
                this.propertyDomain,
                ["arrival_date", "=", today],
                ["state", "in", ["confirmed", "checked_in"]],
            ],
            "Arrivals Today"
        );
    }

    openDepartures() {
        const today = this.state.data.today;
        this.openList(
            "hotel.booking",
            [
                this.propertyDomain,
                ["departure_date", "=", today],
                ["state", "in", ["checked_in", "checked_out"]],
            ],
            "Departures Today"
        );
    }

    openPendingDeposit() {
        this.openList(
            "hotel.booking",
            [this.propertyDomain, ["state", "=", "pending_payment"]],
            "Awaiting Deposit"
        );
    }

    openCancelRequests() {
        this.openList(
            "hotel.booking",
            [this.propertyDomain, ["state", "=", "cancel_requested"]],
            "Cancellation Requests"
        );
    }

    openRooms(statuses, name) {
        this.openList(
            "hotel.room",
            [this.propertyDomain, ["status", "in", statuses]],
            name
        );
    }

    openReceivable() {
        this.openList(
            "hotel.folio",
            [this.propertyDomain, ["balance_due", ">", 0]],
            "Outstanding Balances"
        );
    }

    openHousekeeping() {
        this.openList(
            "hotel.housekeeping.task",
            [this.propertyDomain, ["state", "in", ["draft", "in_progress"]]],
            "Housekeeping"
        );
    }

    openLaundry() {
        this.openList(
            "hotel.laundry.order",
            [
                this.propertyDomain,
                ["state", "in", ["draft", "collected", "processing", "ready"]],
            ],
            "Laundry"
        );
    }

    openTransport() {
        this.openList(
            "hotel.transport.request",
            [
                this.propertyDomain,
                ["state", "in", ["draft", "confirmed", "dispatched"]],
            ],
            "Transport"
        );
    }

    openCheckedInToday() {
        const today = this.state.data.today;
        this.openList(
            "hotel.booking",
            [this.propertyDomain, ["actual_checkin", ">=", `${today} 00:00:00`],
             ["actual_checkin", "<=", `${today} 23:59:59`]],
            "Checked In Today"
        );
    }

    openCheckedOutToday() {
        const today = this.state.data.today;
        this.openList(
            "hotel.booking",
            [this.propertyDomain, ["actual_checkout", ">=", `${today} 00:00:00`],
             ["actual_checkout", "<=", `${today} 23:59:59`]],
            "Checked Out Today"
        );
    }

    openCancelledToday() {
        const today = this.state.data.today;
        this.openList(
            "hotel.booking",
            [this.propertyDomain, ["cancelled_on", ">=", `${today} 00:00:00`],
             ["cancelled_on", "<=", `${today} 23:59:59`]],
            "Cancelled Today"
        );
    }

    openCancelledTotal() {
        this.openList(
            "hotel.booking",
            [this.propertyDomain, ["state", "=", "cancelled"]],
            "All Cancellations"
        );
    }

    openExpiredHoldsToday() {
        const today = this.state.data.today;
        this.openList(
            "hotel.booking",
            [this.propertyDomain, ["hold_expired", "=", true],
             ["cancelled_on", ">=", `${today} 00:00:00`],
             ["cancelled_on", "<=", `${today} 23:59:59`]],
            "Expired Holds Today",
            { active_test: false }
        );
    }

    openRefundsToday() {
        const today = this.state.data.today;
        this.openList(
            "account.move",
            [
                ["move_type", "=", "out_refund"],
                ["state", "=", "posted"],
                ["invoice_date", "=", today],
                ["hotel_booking_ids.property_id", "=", this.state.propertyId],
            ],
            "Refunds Today"
        );
    }

    openArrivalsTomorrow() {
        const tomorrow = this.state.data.tomorrow;
        this.openList(
            "hotel.booking",
            [this.propertyDomain, ["arrival_date", "=", tomorrow], ["state", "=", "confirmed"]],
            "Arriving Tomorrow"
        );
    }

    openEntitlements() {
        this.openList(
            "hotel.entitlement",
            [
                this.propertyDomain,
                ["service_date", "=", this.state.data.today],
                ["state", "in", ["available", "partially_used"]],
            ],
            "Today's Entitlements"
        );
    }
}

registry.category("actions").add("hotel_dashboard", HotelDashboard);
